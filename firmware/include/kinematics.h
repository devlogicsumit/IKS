#pragma once
#include <Arduino.h>

struct OmniWheelCmd {
    float rad_s[3];  // Wheel angular velocities (M1 @ 60, M2 @ 180, M3 @ 300 deg)
};

// Robot physical geometry
constexpr float WHEEL_RADIUS_M    = 0.024f; // 48 mm omni wheel
constexpr float ROBOT_WHEEL_R_M   = 0.069f; // 69 mm radial distance
constexpr float MAX_WHEEL_RAD_S   = 31.4f;  // ~300 RPM nominal

// Compute 3-wheel omni inverse kinematics:
//   vx_mps: +X right, vy_mps: +Y forward, omega_rads: +CW yaw
OmniWheelCmd computeOmniKinematics(float vx_mps, float vy_mps, float omega_rads);
