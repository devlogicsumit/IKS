#include <Arduino.h>
#include "pins.h"
#include "kinematics.h"
#include "pid_motor.h"
#include "kicker.h"
#include "battery.h"
#include "sensors.h"
#include "vyuha.h"

#ifndef ROBOT_ID
#define ROBOT_ID 1
#endif

constexpr uint32_t CONTROL_PERIOD_MS = 10; // 100 Hz control loop

static bool g_match_running = false;
static uint32_t g_boot_ms = 0;
static uint32_t g_last_ctrl_ms = 0;
static bool g_prev_btn_high = true;

// Dead-reckoned field position estimate (cm), zeroed at start
static float g_pos_x_cm = 0.0f;
static float g_pos_y_cm = -50.0f;

static float clampf(float v, float lo, float hi) {
    return (v < lo) ? lo : ((v > hi) ? hi : v);
}

void setup() {
    Serial.begin(115200);
    // Keep motor drivers disabled until PWM channels and sensors are ready
    initMotorsAndEncoders();
    initKicker();
    initBatteryMonitor();
    initSensors();
    initVyuha(ROBOT_ID);

    pinMode(PIN_START_BTN, INPUT_PULLUP);
    g_boot_ms = millis();
    g_last_ctrl_ms = g_boot_ms;

    // Enable TB6612FNG outputs only after PWM channels are at 0
    enableDrivers(true);
    Serial.printf("Sutradhara-Bot #%d booted. Wait 1s then press BOOT (GPIO0) to start.\n", ROBOT_ID);
}

void loop() {
    uint32_t now_ms = millis();

    updateBatteryMonitor(now_ms);
    updateSensors(now_ms);
    updateKicker(now_ms);

    // Safe start button handling: ignore during first 1000 ms after reset
    if (now_ms - g_boot_ms > 1000) {
        bool btn_high = (digitalRead(PIN_START_BTN) == HIGH);
        if (g_prev_btn_high && !btn_high) {
            g_match_running = !g_match_running;
            if (g_match_running) {
                resetYaw();
                kickerArm();
                Serial.println("Match STARTED: Kicker armed.");
            } else {
                kickerDisarm();
                stopAllDriveMotors();
                Serial.println("Match PAUSED.");
            }
        }
        g_prev_btn_high = btn_high;
    }

    // Hard low-battery LiPo cutoff safety
    if (isBatteryCutoffActive()) {
        enableDrivers(false);
        kickerDisarm();
        stopAllDriveMotors();
        return;
    } else {
        enableDrivers(true);
    }

    if (now_ms - g_last_ctrl_ms < CONTROL_PERIOD_MS) return;
    float dt_s = static_cast<float>(now_ms - g_last_ctrl_ms) * 1e-3f;
    g_last_ctrl_ms = now_ms;

    const VisionFrame& vis = getVisionFrame();
    float yaw_rad = getYawDeg() * (PI / 180.0f);

    float ball_x_cm = g_pos_x_cm;
    float ball_y_cm = g_pos_y_cm;
    if (vis.ball_seen) {
        float abs_ang = yaw_rad + vis.ball_bearing_deg * (PI / 180.0f);
        ball_x_cm = g_pos_x_cm + vis.ball_dist_cm * sinf(abs_ang);
        ball_y_cm = g_pos_y_cm + vis.ball_dist_cm * cosf(abs_ang);
    }

    updateVyuha(now_ms, g_pos_x_cm, g_pos_y_cm, vis.ball_seen, ball_x_cm, ball_y_cm, isBallDetected());

    if (!g_match_running) {
        stopAllDriveMotors();
        return;
    }

    // Compute role setpoint and drive velocity in robot frame
    VyuhaTarget tgt = computeRoleTarget(ball_x_cm, ball_y_cm, vis.ball_seen);
    float dx_cm = tgt.target_x_cm - g_pos_x_cm;
    float dy_cm = tgt.target_y_cm - g_pos_y_cm;

    // Transform field error into robot frame
    float vx_field = clampf(dx_cm * 0.015f, -0.55f, 0.55f);
    float vy_field = clampf(dy_cm * 0.015f, -0.55f, 0.55f);
    float vx_bot =  cosf(yaw_rad) * vx_field - sinf(yaw_rad) * vy_field;
    float vy_bot =  sinf(yaw_rad) * vx_field + cosf(yaw_rad) * vy_field;

    // IMU heading hold toward target_yaw_deg
    float yaw_err = tgt.target_yaw_deg - getYawDeg();
    while (yaw_err > 180.0f) yaw_err -= 360.0f;
    while (yaw_err < -180.0f) yaw_err += 360.0f;
    float omega = clampf(yaw_err * 0.06f, -3.0f, 3.0f);

    // If YODDHA sees ball closely aligned, sprint and trigger kicker on break-beam
    if (getMyRole() == VyuhaRole::YODDHA && vis.ball_seen) {
        float b_rad = vis.ball_bearing_deg * (PI / 180.0f);
        vx_bot = 0.50f * sinf(b_rad);
        vy_bot = 0.50f * cosf(b_rad);
        if (tgt.allow_kick && isBallDetected()) {
            kickerRequestFire();
        }
    }

    OmniWheelCmd wcmd = computeOmniKinematics(vx_bot, vy_bot, omega);
    updateWheelPid(wcmd.rad_s, dt_s);

    // Simple odometry update from desired/measured velocity
    g_pos_x_cm += vx_field * 100.0f * dt_s;
    g_pos_y_cm += vy_field * 100.0f * dt_s;
}
