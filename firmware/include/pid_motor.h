#pragma once
#include <Arduino.h>

struct PidGains {
    float kp;
    float ki;
    float kd;
    float i_limit;
};

void initMotorsAndEncoders();
void enableDrivers(bool en);
void updateWheelPid(const float target_rad_s[3], float dt_s);
void stopAllDriveMotors();
void getMeasuredWheelSpeeds(float out_rad_s[3]);
void getEncoderTicks(int32_t out_ticks[3]);
