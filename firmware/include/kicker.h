#pragma once
#include <Arduino.h>

enum class KickerState : uint8_t {
    DISARMED = 0,
    CHARGING,
    ARMED,
    FIRING,
    COOLDOWN,
    FAULT
};

void initKicker();
void kickerArm();
void kickerDisarm();
bool kickerRequestFire();
void updateKicker(uint32_t now_ms);
KickerState getKickerState();
bool isBallDetected();
