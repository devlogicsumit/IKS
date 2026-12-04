#pragma once
#include <Arduino.h>

struct VisionFrame {
    bool ball_seen;
    float ball_bearing_deg;  // 0 = straight ahead (+Y), + = right
    float ball_dist_cm;
    float goal_bearing_deg;
    uint32_t last_rx_ms;
    bool valid;
};

void initSensors();
void updateSensors(uint32_t now_ms);
float getYawDeg();
void resetYaw();
const VisionFrame& getVisionFrame();
