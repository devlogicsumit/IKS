"""
Single Source of Truth: Parametric Mechanical Dimensions for Sutradhara-Bot (mm, degrees)
All coordinates follow:
  Origin (0, 0, 0): Robot geometric center on floor plane Z = 0
  +Y : Forward (ball pocket & striker direction, 0 deg)
  +X : Right (90 deg CW from +Y)
  +Z : Upward
"""

import math
import numpy as np

# --- Competition & Envelope Limits ---
RULE_MAX_DIAMETER = 175.0
RULE_MAX_HEIGHT = 175.0
RULE_BALL_DIAM = 42.0
RULE_MAX_CAPTURE_DEPTH = 15.0
RULE_MIN_HANDLE_CLEARANCE = 50.0
RULE_MIN_TOP_DISC_DIAM = 40.0
PRINT_BED_MAX = 220.0

# --- Robot Outer Envelope ---
SHELL_OUTER_R = 85.0          # 170.0 mm outer diameter (5.0 mm under 175 mm rule)
SHELL_WALL = 2.2
SHELL_INNER_R = SHELL_OUTER_R - SHELL_WALL  # 82.8 mm
BODY_TOP_Z = 148.0            # Shell roof top (white disc sits 148..151 mm << 175 mm)

# --- Front Ball Capture Zone ---
POCKET_HORN_X = 28.0          # 56 mm front opening width (> 42 mm golf ball)
POCKET_Y_TIP = 79.0           # Front bumper chord Y
POCKET_Y_BACK = 66.0          # Cocked striker face Y -> capture depth = 13.0 mm <= 15.0 mm
POCKET_INNER_HALF_W = 22.0
BALL_RADIUS = RULE_BALL_DIAM / 2.0  # 21.0 mm

# --- Drive System (3x N20 + 48 mm Omni Wheels at 60 / 180 / 300 deg) ---
WHEEL_ANGLES_DEG = [60.0, 180.0, 300.0]
WHEEL_DIAM = 48.0
WHEEL_R = WHEEL_DIAM / 2.0    # 24.0 mm -> axis Z = 24.0 mm
WHEEL_WIDTH = 26.0
WHEEL_RADIAL_R = 69.0         # Outer wheel edge at 82.0 mm (< 82.8 mm shell inner)
WHEEL_CUTOUT_TANGENTIAL_W = 54.0
WHEEL_CUTOUT_RADIAL_START = 52.0

N20_W = 12.0
N20_H = 10.0
N20_BODY_LEN = 25.0           # Gearbox + motor body
N20_ENC_LEN = 8.0             # Rear encoder PCB tail
N20_TOTAL_LEN = N20_BODY_LEN + N20_ENC_LEN  # 33.0 mm
N20_SHAFT_D = 3.0
N20_MOUNT_INNER_R = 20.0      # Tail ends at r=20 mm; gearbox face at r=53 mm

# --- Structural Stack Z Heights ---
BASE_Z_BOT = 15.0             # 15 mm ground clearance
BASE_THICK = 3.0
BASE_Z_TOP = BASE_Z_BOT + BASE_THICK  # 18.0 mm
BASE_OUTER_R = 82.6           # Fits neatly inside outer shell wall

# Pillar positions between wheel cutouts (clear of 33..87, 153..207, 273..327)
PILLAR_SPECS_DEG_R = [
    (24.0, 56.0),
    (120.0, 62.0),
    (240.0, 62.0),
    (336.0, 56.0),
]
PILLAR_OD = 8.0
PILLAR_ID = 3.2               # M3 pass-through

BATTERY_Z_BOT = 55.0
BATTERY_THICK = 3.0
BATTERY_Z_TOP = BATTERY_Z_BOT + BATTERY_THICK  # 58.0 mm
BATTERY_BAY_W = 74.0
BATTERY_BAY_D = 38.0
BATTERY_BAY_H = 19.0

ELEC_Z_BOT = 80.0
ELEC_THICK = 3.0
ELEC_Z_TOP = ELEC_Z_BOT + ELEC_THICK  # 83.0 mm

SHELL_Z_BOT = 15.0
TOP_DECK_Z_BOT = 113.0        # Camera deck base
TOP_DECK_THICK = 3.0

# --- Top Disc & Carry Handle ---
TOP_DISC_DIAM = 50.0          # >= 40 mm required
TOP_DISC_THICK = 3.0
TOP_DISC_CENTER = (0.0, -32.0, BODY_TOP_Z)  # Z = 148..151 mm, fully clear of handle

HANDLE_PILLAR_X = 50.0        # Twin uprights at X = +/-50 mm (clear of 50 mm top disc)
HANDLE_PILLAR_Y = 8.0         # Forward of top disc -> unobstructed top marker view
HANDLE_PILLAR_W = 10.0
HANDLE_PILLAR_D = 16.0
HANDLE_CLEARANCE = 55.0       # >= 50 mm above BODY_TOP_Z + TOP_DISC_THICK -> underside at 206 mm
HANDLE_GRIP_Z_BOT = BODY_TOP_Z + TOP_DISC_THICK + HANDLE_CLEARANCE  # 206.0 mm
HANDLE_GRIP_THICK = 10.0      # Top at 216.0 mm

# --- Kicker Yantra Linkage (Y-Z plane, matched to sim/kicker_kinematics.py) ---
SPRING_K = 3.2                # N/mm
SPRING_TRAVEL = 12.0          # mm
STRIKER_Z = 21.0              # Golf ball equator
CAM_CENTER_YZ = (-2.0, 33.5)
ROCKER_PIVOT_YZ = (17.0, 48.0)
ROCKER_L_IN = 18.5
ROCKER_L_OUT = 28.0
COUPLER_LEN = 21.0
FOLLOWER_R = 2.5
CAM_THICK = 6.0               # X in [-3.0, +3.0]
THETA_RAMP = 45.0
THETA_ARMED_START = 295.0
THETA_RELEASE = 315.0

# Kicker 150:1 motor sits along +X at (y=-2.0, z=33.5), X in [7.0, 40.0]
KICKER_MOTOR_X_START = 7.0
KICKER_MOTOR_Y = -2.0
KICKER_MOTOR_Z = 33.5

# --- Electronics Footprint Reference (mm) ---
ESP32_SIZE = (28.0, 54.0, 12.0)
TB6612_SIZE = (21.0, 21.0, 8.0)
BUCK_SIZE = (24.0, 18.0, 8.0)
MPU6050_SIZE = (21.0, 16.0, 4.0)
OPENMV_SIZE = (36.0, 45.0, 22.0)
OPENMV_TILT_DEG = 25.0
LIPO_SIZE = (70.0, 35.0, 18.0)

# --- Densities (g/cm^3) for Mass Estimation ---
PLA_INFILL_DENSITY = 0.45     # ~35% infill + perimeters effective density (~0.45 g/cm^3)
PETG_INFILL_DENSITY = 0.50


def polar_xy(angle_deg_cw_from_y: float, radius: float) -> tuple[float, float]:
    """Convert robot polar angle (deg CW from +Y) and radius to (x, y)."""
    rad = math.radians(angle_deg_cw_from_y)
    return radius * math.sin(rad), radius * math.cos(rad)


def cam_profile_points(n_pts: int = 180) -> list[tuple[float, float]]:
    """
    Generate exact 2D constant-torque snail-cam contour (y_local, z_local) in mm
    matching sim/kicker_kinematics.py.
    """
    from scipy.optimize import brentq

    O_R = np.array(ROCKER_PIVOT_YZ)
    O_C = np.array(CAM_CENTER_YZ)
    E_Nmm = 0.5 * SPRING_K * (SPRING_TRAVEL ** 2)
    th_r = math.radians(THETA_RAMP)
    th_a = math.radians(THETA_ARMED_START)
    T0 = E_Nmm / (th_a - 0.5 * th_r)

    def striker_y(psi):
        A = O_R + ROCKER_L_OUT * np.array([math.sin(psi), -math.cos(psi)])
        dz = STRIKER_Z - A[1]
        dy = math.sqrt(COUPLER_LEN ** 2 - dz ** 2)
        return float(A[0] + dy)

    psi_relax = math.radians(26.0)
    yb_relax = striker_y(psi_relax)
    yb_cock = yb_relax - SPRING_TRAVEL
    psi_cock = brentq(lambda p: striker_y(p) - yb_cock, math.radians(-20.0), psi_relax)
    d_psi = psi_relax - psi_cock

    # Solve follower offset matching R_min=6.5, R_max=14.5
    best_a, best_err = 0.0, 1e9
    for deg in np.linspace(150.0, 230.0, 801):
        a0 = math.radians(deg)
        F0 = O_R + ROCKER_L_IN * np.array([math.cos(a0), math.sin(a0)])
        F1 = O_R + ROCKER_L_IN * np.array([math.cos(a0 - d_psi), math.sin(a0 - d_psi)])
        err = abs(np.linalg.norm(F0 - O_C) - (7.0 + FOLLOWER_R)) + abs(np.linalg.norm(F1 - O_C) - (14.5 + FOLLOWER_R))
        if err < best_err:
            best_err, best_a = err, a0

    def lift_s(th_deg):
        if th_deg >= THETA_RELEASE:
            return 0.0
        if th_deg >= THETA_ARMED_START:
            return SPRING_TRAVEL
        th = math.radians(th_deg)
        if th_deg < THETA_RAMP:
            return math.sqrt(T0 / (SPRING_K * th_r)) * th
        return math.sqrt(2.0 * T0 * (th - 0.5 * th_r) / SPRING_K)

    pts = []
    for th_deg in np.linspace(0.0, 314.5, n_pts):
        s_val = lift_s(float(th_deg))
        yb_t = yb_relax - s_val
        psi_v = brentq(lambda p: striker_y(p) - yb_t, psi_cock - 0.05, psi_relax + 0.05)
        alpha = best_a + (psi_v - psi_relax)
        F_pt = O_R + ROCKER_L_IN * np.array([math.cos(alpha), math.sin(alpha)])
        vec = F_pt - O_C
        rc = max(6.4, float(np.linalg.norm(vec)) - FOLLOWER_R)
        phi = math.atan2(vec[1], vec[0]) - math.radians(th_deg)
        pts.append((rc * math.cos(phi), rc * math.sin(phi)))
    return pts
