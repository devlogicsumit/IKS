#include "kicker.h"
#include "pins.h"

constexpr uint8_t CH_KICK_PWM = 6;
constexpr uint32_t KICK_CHARGE_TIMEOUT_MS = 1600; // Prevents motor stall burnout on jam
constexpr uint32_t KICK_FIRE_PULSE_MS     = 160;  // Clear 15 deg armed dwell -> drop step
constexpr uint32_t KICK_COOLDOWN_MS       = 350;  // Let ball clear front pocket
constexpr uint32_t BREAKBEAM_DEBOUNCE_MS  = 12;

static KickerState g_state = KickerState::DISARMED;
static uint32_t g_state_enter_ms = 0;
static uint32_t g_ball_low_since_ms = 0;
static bool g_ball_detected = false;
static bool g_fire_pending = false;

static void setKickerDrive(bool on) {
    // IN1=3V3, IN2=GND; PWM on GPIO5 capped at 70% (PWM_CAP_RAW)
    ledcWrite(CH_KICK_PWM, on ? PWM_CAP_RAW : 0);
}

static bool isCamSwitchPressed() {
    // KW11 active LOW when cam reaches armed dwell (295-315 deg)
    return digitalRead(PIN_CAM_HOME_SW) == LOW;
}

void initKicker() {
    pinMode(PIN_CAM_HOME_SW, INPUT_PULLUP);
    pinMode(PIN_IR_BREAKBEAM, INPUT_PULLUP); // Safe for open-collector 3.3V output

    ledcSetup(CH_KICK_PWM, PWM_FREQ_HZ, PWM_RES_BITS);
    ledcAttachPin(PIN_KICK_PWM, CH_KICK_PWM);
    setKickerDrive(false);

    g_state = KickerState::DISARMED;
    g_state_enter_ms = millis();
}

void kickerArm() {
    if (g_state == KickerState::DISARMED || g_state == KickerState::FAULT) {
        g_state = isCamSwitchPressed() ? KickerState::ARMED : KickerState::CHARGING;
        g_state_enter_ms = millis();
        g_fire_pending = false;
    }
}

void kickerDisarm() {
    setKickerDrive(false);
    g_fire_pending = false;
    g_state = KickerState::DISARMED;
    g_state_enter_ms = millis();
}

bool kickerRequestFire() {
    if (g_state == KickerState::ARMED && g_ball_detected) {
        g_fire_pending = true;
        return true;
    }
    return false;
}

void updateKicker(uint32_t now_ms) {
    // Debounce IR break-beam
    bool raw_ball = (digitalRead(PIN_IR_BREAKBEAM) == LOW);
    if (raw_ball) {
        if (g_ball_low_since_ms == 0) g_ball_low_since_ms = now_ms;
        if (now_ms - g_ball_low_since_ms >= BREAKBEAM_DEBOUNCE_MS) g_ball_detected = true;
    } else {
        g_ball_low_since_ms = 0;
        g_ball_detected = false;
    }

    switch (g_state) {
        case KickerState::DISARMED:
            setKickerDrive(false);
            break;

        case KickerState::CHARGING:
            setKickerDrive(true);
            if (isCamSwitchPressed() && (now_ms - g_state_enter_ms > 80)) {
                setKickerDrive(false);
                g_state = KickerState::ARMED;
                g_state_enter_ms = now_ms;
            } else if (now_ms - g_state_enter_ms > KICK_CHARGE_TIMEOUT_MS) {
                // Jam or microswitch failure protection
                setKickerDrive(false);
                g_state = KickerState::FAULT;
                g_state_enter_ms = now_ms;
            }
            break;

        case KickerState::ARMED:
            setKickerDrive(false);
            if (!isCamSwitchPressed()) {
                // Re-sync if bumped off dwell
                g_state = KickerState::CHARGING;
                g_state_enter_ms = now_ms;
            } else if (g_fire_pending) {
                g_fire_pending = false;
                setKickerDrive(true);
                g_state = KickerState::FIRING;
                g_state_enter_ms = now_ms;
            }
            break;

        case KickerState::FIRING:
            setKickerDrive(true);
            if (now_ms - g_state_enter_ms >= KICK_FIRE_PULSE_MS) {
                setKickerDrive(false);
                g_state = KickerState::COOLDOWN;
                g_state_enter_ms = now_ms;
            }
            break;

        case KickerState::COOLDOWN:
            setKickerDrive(false);
            if (now_ms - g_state_enter_ms >= KICK_COOLDOWN_MS) {
                g_state = KickerState::CHARGING;
                g_state_enter_ms = now_ms;
            }
            break;

        case KickerState::FAULT:
            setKickerDrive(false);
            break;
    }
}

KickerState getKickerState() { return g_state; }
bool isBallDetected() { return g_ball_detected; }
