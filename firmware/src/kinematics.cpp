#include "kinematics.h"
#include <math.h>

// Wheel radial angles (deg CW from +Y front): 60, 180, 300.
// Rolling tangent unit vector t_i = (cos(theta_i), -sin(theta_i)):
//   M1 (60 deg):  ( +0.5, -0.8660254 )
//   M2 (180 deg): ( -1.0,  0.0       )
//   M3 (300 deg): ( +0.5, +0.8660254 )
static constexpr float COS60 = 0.5f;
static constexpr float SIN60 = 0.8660254f;

OmniWheelCmd computeOmniKinematics(float vx_mps, float vy_mps, float omega_rads) {
    OmniWheelCmd cmd;
    float v_wheel[3];
    v_wheel[0] = (COS60 * vx_mps - SIN60 * vy_mps + ROBOT_WHEEL_R_M * omega_rads);
    v_wheel[1] = (-1.0f * vx_mps + 0.0f  * vy_mps + ROBOT_WHEEL_R_M * omega_rads);
    v_wheel[2] = (COS60 * vx_mps + SIN60 * vy_mps + ROBOT_WHEEL_R_M * omega_rads);

    float max_abs = 0.0f;
    for (int i = 0; i < 3; ++i) {
        cmd.rad_s[i] = v_wheel[i] / WHEEL_RADIUS_M;
        float a = fabsf(cmd.rad_s[i]);
        if (a > max_abs) max_abs = a;
    }

    // Proportional scaling preserves heading vector if saturated
    if (max_abs > MAX_WHEEL_RAD_S && max_abs > 1e-4f) {
        float scale = MAX_WHEEL_RAD_S / max_abs;
        for (int i = 0; i < 3; ++i) {
            cmd.rad_s[i] *= scale;
        }
    }
    return cmd;
}
