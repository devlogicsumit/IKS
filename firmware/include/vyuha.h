#pragma once
#include <Arduino.h>

enum class VyuhaRole : uint8_t {
    RAKSHAKA = 0,    // Goalkeeper / last-line defender
    YODDHA = 1,      // Primary ball-chasing striker
    SUTRADHARA = 2   // Support / flanking coordinator
};

enum class VyuhaFormation : uint8_t {
    GARUDA = 0,      // Wide offensive wings
    KURMA = 1,       // Compact defensive shell
    CHAKRA = 2       // Dynamic rotating pressure
};

struct VyuhaTarget {
    float target_x_cm;
    float target_y_cm;
    float target_yaw_deg;
    bool allow_kick;
};

void initVyuha(uint8_t my_id);
void updateVyuha(uint32_t now_ms, float my_x_cm, float my_y_cm,
                 bool ball_seen, float ball_x_cm, float ball_y_cm, bool has_ball);
VyuhaRole getMyRole();
VyuhaFormation getCurrentFormation();
uint8_t getAlivePeerCount();
bool isCommsLost();
VyuhaTarget computeRoleTarget(float ball_x_cm, float ball_y_cm, bool ball_seen);
