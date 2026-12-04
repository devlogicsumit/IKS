#include "pid_motor.h"
#include "pins.h"
#include "kinematics.h"
#include <math.h>

// N20 typical magnetic encoder: 7 PPR x 4 edges x ~100:1/75:1 -> ~840 counts/rev
// Note: Verify exact CPR for your purchased 300 RPM gearbox ratio during bench test.
constexpr float ENCODER_COUNTS_PER_REV = 840.0f;
constexpr float TWO_PI_F = 6.2831853f;

// LEDC channels (0..5 for 3 motors x 2 IN pins; channel 6 reserved for kicker)
constexpr uint8_t CH_M1_IN1 = 0;
constexpr uint8_t CH_M1_IN2 = 1;
constexpr uint8_t CH_M2_IN1 = 2;
constexpr uint8_t CH_M2_IN2 = 3;
constexpr uint8_t CH_M3_IN1 = 4;
constexpr uint8_t CH_M3_IN2 = 5;

struct MotorChannel {
    uint8_t ch1;
    uint8_t ch2;
    uint8_t enc_a;
    uint8_t enc_b;
    volatile int32_t ticks;
    volatile uint8_t prev_ab;
    int32_t last_ticks;
    float meas_rad_s;
    float integral;
    float prev_err;
};

static MotorChannel g_motors[3] = {
    {CH_M1_IN1, CH_M1_IN2, PIN_ENC1_A, PIN_ENC1_B, 0, 0, 0, 0.0f, 0.0f, 0.0f},
    {CH_M2_IN1, CH_M2_IN2, PIN_ENC2_A, PIN_ENC2_B, 0, 0, 0, 0.0f, 0.0f, 0.0f},
    {CH_M3_IN1, CH_M3_IN2, PIN_ENC3_A, PIN_ENC3_B, 0, 0, 0, 0.0f, 0.0f, 0.0f},
};

static PidGains g_pid = {4.2f, 18.0f, 0.05f, 120.0f};
static portMUX_TYPE g_enc_mux = portMUX_INITIALIZER_UNLOCKED;

static const int8_t QEM_LUT[16] = {
     0, -1,  1,  0,
     1,  0,  0, -1,
    -1,  0,  0,  1,
     0,  1, -1,  0
};

static void IRAM_ATTR isrEnc(int idx) {
    uint8_t a = static_cast<uint8_t>(digitalRead(g_motors[idx].enc_a));
    uint8_t b = static_cast<uint8_t>(digitalRead(g_motors[idx].enc_b));
    uint8_t ab = static_cast<uint8_t>((a << 1) | b);
    uint8_t key = static_cast<uint8_t>((g_motors[idx].prev_ab << 2) | ab);
    g_motors[idx].ticks += QEM_LUT[key & 0x0F];
    g_motors[idx].prev_ab = ab;
}

static void IRAM_ATTR isrEnc0() { isrEnc(0); }
static void IRAM_ATTR isrEnc1() { isrEnc(1); }
static void IRAM_ATTR isrEnc2() { isrEnc(2); }

static void writeMotorPwm(int idx, float signed_duty_norm) {
    // Enforce strict 70% maximum duty limit (6V motors on 8.4V max 2S LiPo)
    if (signed_duty_norm > PWM_DUTY_CAP) signed_duty_norm = PWM_DUTY_CAP;
    if (signed_duty_norm < -PWM_DUTY_CAP) signed_duty_norm = -PWM_DUTY_CAP;

    uint8_t pwm_val = static_cast<uint8_t>(fabsf(signed_duty_norm) * PWM_MAX_RAW);
    if (pwm_val > PWM_CAP_RAW) pwm_val = PWM_CAP_RAW;

    // TB6612FNG PWMA/PWMB tied to 3V3:
    // Slow-decay PWM (short brake off-phase): hold active pin HIGH, pulse other pin at (255 - pwm_val)
    if (pwm_val < 3) {
        ledcWrite(g_motors[idx].ch1, 0);
        ledcWrite(g_motors[idx].ch2, 0);
    } else if (signed_duty_norm > 0.0f) {
        ledcWrite(g_motors[idx].ch1, PWM_MAX_RAW);
        ledcWrite(g_motors[idx].ch2, PWM_MAX_RAW - pwm_val);
    } else {
        ledcWrite(g_motors[idx].ch1, PWM_MAX_RAW - pwm_val);
        ledcWrite(g_motors[idx].ch2, PWM_MAX_RAW);
    }
}

void initMotorsAndEncoders() {
    // Keep STBY LOW via external 10k pull-down until PWM channels are initialized to 0
    pinMode(PIN_DRV_STBY, OUTPUT);
    digitalWrite(PIN_DRV_STBY, LOW);

    const uint8_t in_pins[3][2] = {
        {PIN_M1_IN1, PIN_M1_IN2},
        {PIN_M2_IN1, PIN_M2_IN2},
        {PIN_M3_IN1, PIN_M3_IN2},
    };
    for (int i = 0; i < 3; ++i) {
        ledcSetup(g_motors[i].ch1, PWM_FREQ_HZ, PWM_RES_BITS);
        ledcSetup(g_motors[i].ch2, PWM_FREQ_HZ, PWM_RES_BITS);
        ledcAttachPin(in_pins[i][0], g_motors[i].ch1);
        ledcAttachPin(in_pins[i][1], g_motors[i].ch2);
        ledcWrite(g_motors[i].ch1, 0);
        ledcWrite(g_motors[i].ch2, 0);
    }

    // Input-only GPIOs 34, 35, 36, 39 have external 10k pull-ups; 18, 19 use INPUT_PULLUP
    pinMode(PIN_ENC1_A, INPUT);
    pinMode(PIN_ENC1_B, INPUT);
    pinMode(PIN_ENC2_A, INPUT);
    pinMode(PIN_ENC2_B, INPUT);
    pinMode(PIN_ENC3_A, INPUT_PULLUP);
    pinMode(PIN_ENC3_B, INPUT_PULLUP);

    for (int i = 0; i < 3; ++i) {
        g_motors[i].prev_ab = static_cast<uint8_t>((digitalRead(g_motors[i].enc_a) << 1) | digitalRead(g_motors[i].enc_b));
    }
    attachInterrupt(digitalPinToInterrupt(PIN_ENC1_A), isrEnc0, CHANGE);
    attachInterrupt(digitalPinToInterrupt(PIN_ENC1_B), isrEnc0, CHANGE);
    attachInterrupt(digitalPinToInterrupt(PIN_ENC2_A), isrEnc1, CHANGE);
    attachInterrupt(digitalPinToInterrupt(PIN_ENC2_B), isrEnc1, CHANGE);
    attachInterrupt(digitalPinToInterrupt(PIN_ENC3_A), isrEnc2, CHANGE);
    attachInterrupt(digitalPinToInterrupt(PIN_ENC3_B), isrEnc2, CHANGE);
}

void enableDrivers(bool en) {
    digitalWrite(PIN_DRV_STBY, en ? HIGH : LOW);
}

void stopAllDriveMotors() {
    for (int i = 0; i < 3; ++i) {
        g_motors[i].integral = 0.0f;
        g_motors[i].prev_err = 0.0f;
        writeMotorPwm(i, 0.0f);
    }
}

void updateWheelPid(const float target_rad_s[3], float dt_s) {
    if (dt_s <= 1e-4f) return;

    int32_t snap[3];
    portENTER_CRITICAL(&g_enc_mux);
    for (int i = 0; i < 3; ++i) snap[i] = g_motors[i].ticks;
    portEXIT_CRITICAL(&g_enc_mux);

    for (int i = 0; i < 3; ++i) {
        int32_t d_ticks = snap[i] - g_motors[i].last_ticks;
        g_motors[i].last_ticks = snap[i];
        float omega = (static_cast<float>(d_ticks) / ENCODER_COUNTS_PER_REV) * (TWO_PI_F / dt_s);
        g_motors[i].meas_rad_s = omega;

        if (fabsf(target_rad_s[i]) < 0.1f && fabsf(omega) < 0.5f) {
            g_motors[i].integral = 0.0f;
            writeMotorPwm(i, 0.0f);
            continue;
        }

        float err = target_rad_s[i] - omega;
        g_motors[i].integral += err * dt_s;
        if (g_motors[i].integral > g_pid.i_limit) g_motors[i].integral = g_pid.i_limit;
        if (g_motors[i].integral < -g_pid.i_limit) g_motors[i].integral = -g_pid.i_limit;

        float deriv = (err - g_motors[i].prev_err) / dt_s;
        g_motors[i].prev_err = err;

        // Normalized feedforward + PID output
        float ff = target_rad_s[i] / MAX_WHEEL_RAD_S * PWM_DUTY_CAP;
        float u = ff + (g_pid.kp * err + g_pid.ki * g_motors[i].integral + g_pid.kd * deriv) / 100.0f;
        writeMotorPwm(i, u);
    }
}

void getMeasuredWheelSpeeds(float out_rad_s[3]) {
    for (int i = 0; i < 3; ++i) out_rad_s[i] = g_motors[i].meas_rad_s;
}

void getEncoderTicks(int32_t out_ticks[3]) {
    portENTER_CRITICAL(&g_enc_mux);
    for (int i = 0; i < 3; ++i) out_ticks[i] = g_motors[i].ticks;
    portEXIT_CRITICAL(&g_enc_mux);
}
