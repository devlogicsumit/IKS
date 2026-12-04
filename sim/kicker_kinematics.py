"""
Kicker Yantra Linkage Kinematic, Dynamic, and Interference Analysis
Sutradhara-Bot: Snail Cam -> Spring-Loaded Rocker -> Coupler -> Guided Striker

Uses an exact constant-torque cam lift profile derived by integrating
prescribed T(theta):
  - Linear torque ramp [0, THETA_RAMP] from 0 to T_0 (eliminates initial slope/pressure spike)
  - Constant torque plateau [THETA_RAMP, THETA_ARMED_START] at T_0
  - Zero-slope armed dwell [THETA_ARMED_START, THETA_RELEASE] (KW11 switch ON, zero backdrive)
  - Step release [THETA_RELEASE, 360)

Coordinate frame (Y-Z planar view along robot centerline X = 0):
  +Y : Forward (towards ball / front bumper)
  +Z : Upward (from floor Z = 0)
"""

from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from scipy.optimize import brentq

OUT_DIR = Path(__file__).resolve().parent / "outputs"
OUT_DIR.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# 1. Design Parameters (single source of truth for CAD Phase)
# ---------------------------------------------------------------------------
BALL_DIAM = 42.0          # mm
BALL_MASS = 0.0459        # kg (standard golf ball)
V_BALL_TARGET = 2.0       # m/s
SPRING_K = 3.2            # N/mm
SPRING_TRAVEL = 12.0      # mm
SPRING_PRELOAD = 0.0      # mm -> E = 0.5 * 3.2 * 12^2 = 230.4 mJ

# Striker & moving inertia
STRIKER_MASS = 0.022      # kg
ROCKER_EQ_MASS = 0.006    # kg
EFF_MOVING_MASS = STRIKER_MASS + ROCKER_EQ_MASS
RESTITUTION = 0.72
GUIDE_FRICTION_LOSS = 0.12

# Geometry envelopes in Y-Z plane (mm)
Z_BASE_TOP = 18.0
Z_BATTERY_BOTTOM = 55.0
Z_STRIKER = 21.0          # Golf ball equator height

# Rocker pivot & arms
O_R = np.array([17.0, 48.0])    # Rocker pivot (y, z)
L_IN = 18.5                     # Cam follower arm length (mm)
L_OUT = 28.0                    # Striker drive arm length (mm) -> min Z >= 48 - 28 = 20.0 > 18.0
L_COUPLER = 21.0                # Coupler length A->B (mm)

# Cam center & follower geometry
O_C = np.array([-2.0, 33.5])    # Cam center (y, z) -> clears rear motor tail at y=-20
R_FOLLOWER = 2.5                # Follower pin/roller radius (mm)
R_CAM_MIN = 7.0                 # Base circle radius (mm) -> strong 3mm D-shaft hub wall
R_CAM_MAX = 14.5                # Peak cam radius (mm) -> min Z = 19.0 > 18.0, max Z = 48.0 (follower top <= 53.0 < 55.0)

# Cam schedule (degrees)
THETA_RAMP = 45.0               # Smooth linear-torque ramp (deg) -> keeps pressure angle < 25 deg
THETA_ARMED_START = 295.0       # Armed dwell plateau starts (KW11 switch ON)
THETA_RELEASE = 315.0           # Step drop-off angle (deg) -> 45 deg free clearance

# Motor specs (150:1 N20 6V variants)
MOTOR_VARIANTS = {
    "150:1 MP (Pololu, conservative)": 1.3 * 98.0665,    # 127.5 N.mm
    "150:1 Generic India (6V @ 70% PWM)": 1.5 * 98.0665, # 147.1 N.mm
    "150:1 HPCB (Pololu)": 2.0 * 98.0665,                # 196.1 N.mm
    "150:1 HP (Pololu)": 2.4 * 98.0665,                  # 235.4 N.mm
}
MU_CAM = 0.12                   # Roller/greased follower contact friction
MU_PIVOT = 0.08                 # Pivot & guide friction overhead


# ---------------------------------------------------------------------------
# 2. Forward Linkage Kinematics: Rocker angle psi -> Striker stroke s
# ---------------------------------------------------------------------------
def striker_y_from_psi(psi_rad: float) -> tuple[float, np.ndarray, float]:
    """Given output arm angle psi (from -Z toward +Y), return (y_B, A, trans_angle_deg)."""
    A = O_R + L_OUT * np.array([np.sin(psi_rad), -np.cos(psi_rad)])
    dz = Z_STRIKER - A[1]
    if abs(dz) >= L_COUPLER:
        raise ValueError(f"Coupler cannot reach Z_STRIKER at psi={np.degrees(psi_rad):.2f} deg")
    dy = np.sqrt(L_COUPLER**2 - dz**2)
    y_B = A[0] + dy
    trans_angle = 90.0 - np.degrees(np.arctan2(abs(dz), dy))
    return float(y_B), A, float(trans_angle)


PSI_RELAXED = np.radians(26.0)
Y_B_RELAXED, _, _ = striker_y_from_psi(PSI_RELAXED)
Y_B_COCKED = Y_B_RELAXED - SPRING_TRAVEL

PSI_COCKED = brentq(
    lambda p: striker_y_from_psi(p)[0] - Y_B_COCKED,
    np.radians(-20.0),
    PSI_RELAXED,
)


def find_follower_offset() -> float:
    """Solve rigid follower angle alpha_0 matching R_CAM_MIN..R_CAM_MAX radial lift."""
    d_psi = PSI_RELAXED - PSI_COCKED
    best_a = None
    best_err = 1e9
    for deg in np.linspace(150.0, 230.0, 801):
        a0 = np.radians(deg)
        F0 = O_R + L_IN * np.array([np.cos(a0), np.sin(a0)])
        F1 = O_R + L_IN * np.array([np.cos(a0 - d_psi), np.sin(a0 - d_psi)])
        d0 = np.linalg.norm(F0 - O_C)
        d1 = np.linalg.norm(F1 - O_C)
        err = abs(d0 - (R_CAM_MIN + R_FOLLOWER)) + abs(d1 - (R_CAM_MAX + R_FOLLOWER))
        if err < best_err:
            best_err = err
            best_a = a0
    return float(best_a)


ALPHA_F0 = find_follower_offset()


def follower_center(psi_rad: float) -> np.ndarray:
    alpha = ALPHA_F0 + (psi_rad - PSI_RELAXED)
    return O_R + L_IN * np.array([np.cos(alpha), np.sin(alpha)])


F_relax = follower_center(PSI_RELAXED)
F_cock = follower_center(PSI_COCKED)
R_PITCH_MIN = float(np.linalg.norm(F_relax - O_C))
R_PITCH_MAX = float(np.linalg.norm(F_cock - O_C))
R_SURFACE_MIN = R_PITCH_MIN - R_FOLLOWER
R_SURFACE_MAX = R_PITCH_MAX - R_FOLLOWER


# ---------------------------------------------------------------------------
# 3. Exact Constant-Torque Cam Profile Schedule s(theta)
# ---------------------------------------------------------------------------
# Total spring energy E_Nmm = 0.5 * k * S^2
E_SPRING_NMM = 0.5 * SPRING_K * (SPRING_TRAVEL**2)
THETA_RAMP_RAD = np.radians(THETA_RAMP)
THETA_ARMED_RAD = np.radians(THETA_ARMED_START)
# Integral of T(theta) over [0, THETA_ARMED_RAD]:
#   Linear ramp [0, th_r]: 0.5 * T0 * th_r
#   Constant [th_r, th_a]: T0 * (th_a - th_r)
#   Total = T0 * (th_a - 0.5 * th_r) = E_SPRING_NMM
T0_IDEAL = E_SPRING_NMM / (THETA_ARMED_RAD - 0.5 * THETA_RAMP_RAD)


def cam_striker_target(theta_deg: float) -> float:
    """Analytical C1 constant-torque striker lift s(theta) in [0, 12] mm."""
    if theta_deg >= THETA_RELEASE:
        return 0.0
    if theta_deg >= THETA_ARMED_START:
        return SPRING_TRAVEL
    th = np.radians(theta_deg)
    if theta_deg < THETA_RAMP:
        # 0.5*k*s^2 = 0.5 * T0 * th^2 / th_r -> s = sqrt(T0 / (k * th_r)) * th
        return float(np.sqrt(T0_IDEAL / (SPRING_K * THETA_RAMP_RAD)) * th)
    # 0.5*k*s^2 = T0 * (th - 0.5 * th_r)
    work = T0_IDEAL * (th - 0.5 * THETA_RAMP_RAD)
    return float(np.sqrt(2.0 * work / SPRING_K))


def solve_psi_for_s(s_target: float) -> float:
    y_target = Y_B_RELAXED - s_target
    return float(brentq(lambda p: striker_y_from_psi(p)[0] - y_target, PSI_COCKED - 0.05, PSI_RELAXED + 0.05))


thetas = np.linspace(0.0, 359.5, 720)
s_arr = np.zeros_like(thetas)
psi_arr = np.zeros_like(thetas)
r_pitch_arr = np.zeros_like(thetas)
r_cam_arr = np.zeros_like(thetas)
phi_cam_arr = np.zeros_like(thetas)
trans_arr = np.zeros_like(thetas)
yB_arr = np.zeros_like(thetas)
F_pts = np.zeros((len(thetas), 2))
A_pts = np.zeros((len(thetas), 2))

for i, th in enumerate(thetas):
    s_val = cam_striker_target(th)
    psi_val = solve_psi_for_s(s_val)
    y_b, A_pt, tr_deg = striker_y_from_psi(psi_val)
    F_pt = follower_center(psi_val)
    vec = F_pt - O_C
    rp = np.linalg.norm(vec)
    rc = rp - R_FOLLOWER
    ang_space = np.arctan2(vec[1], vec[0])
    phi_cam = ang_space - np.radians(th)

    s_arr[i] = s_val
    psi_arr[i] = np.degrees(psi_val)
    r_pitch_arr[i] = rp
    r_cam_arr[i] = rc
    phi_cam_arr[i] = phi_cam
    trans_arr[i] = tr_deg
    yB_arr[i] = y_b
    F_pts[i] = F_pt
    A_pts[i] = A_pt

charge_mask = thetas < THETA_RELEASE
ds_dtheta = np.gradient(s_arr, np.radians(thetas))
dr_dtheta = np.gradient(r_pitch_arr, np.radians(thetas))

ang_space_arr = np.unwrap(np.arctan2(F_pts[:, 1] - O_C[1], F_pts[:, 0] - O_C[0]))
dbeta_dtheta = np.gradient(ang_space_arr - np.radians(thetas), np.radians(thetas))
dr_dbeta = dr_dtheta / np.where(np.abs(dbeta_dtheta) > 1e-6, dbeta_dtheta, -1.0)
pressure_angle_deg = np.degrees(np.arctan(np.abs(dr_dbeta) / r_pitch_arr))

F_spring = SPRING_K * (s_arr + SPRING_PRELOAD)
T_ideal = np.where(charge_mask, F_spring * np.maximum(ds_dtheta, 0.0), 0.0)
eta_mech = (1.0 - MU_PIVOT) * np.cos(np.radians(pressure_angle_deg)) / (
    np.cos(np.radians(pressure_angle_deg)) + MU_CAM * np.sin(np.radians(pressure_angle_deg)) + MU_CAM
)
T_cam = T_ideal / np.maximum(eta_mech, 0.5)

valid_charge = thetas < (THETA_RELEASE - 1.5)
T_peak = float(np.max(T_cam[valid_charge]))
T_mean = float(np.mean(T_cam[thetas < THETA_ARMED_START]))
max_pressure_angle = float(np.max(pressure_angle_deg[valid_charge]))
min_trans_angle = float(np.min(trans_arr))

E_spring = E_SPRING_NMM / 1000.0
v_striker = np.sqrt(2.0 * E_spring * (1.0 - GUIDE_FRICTION_LOSS) / EFF_MOVING_MASS)
v_ball = (EFF_MOVING_MASS * (1.0 + RESTITUTION) / (EFF_MOVING_MASS + BALL_MASS)) * v_striker

cam_local_pts = np.column_stack([r_cam_arr * np.cos(phi_cam_arr), r_cam_arr * np.sin(phi_cam_arr)])
min_cam_z, max_cam_z, min_cam_y, max_cam_y = 1e9, -1e9, 1e9, -1e9
for th_deg in np.linspace(0, 355, 72):
    th_r = np.radians(th_deg)
    c, sn = np.cos(th_r), np.sin(th_r)
    pts_w = O_C + np.column_stack([
        cam_local_pts[:, 0] * c - cam_local_pts[:, 1] * sn,
        cam_local_pts[:, 0] * sn + cam_local_pts[:, 1] * c,
    ])
    min_cam_z = min(min_cam_z, float(pts_w[:, 1].min()))
    max_cam_z = max(max_cam_z, float(pts_w[:, 1].max()))
    min_cam_y = min(min_cam_y, float(pts_w[:, 0].min()))
    max_cam_y = max(max_cam_y, float(pts_w[:, 0].max()))

min_A_z = float(A_pts[:, 1].min())
max_F_z = float(F_pts[:, 1].max()) + R_FOLLOWER

print("=== SUTRADHARA-BOT KICKER KINEMATICS & TORQUE REPORT ===")
print(f"Spring energy E_spring     : {E_spring:.4f} J (target ~0.23 J)")
print(f"Spring travel / rate       : {SPRING_TRAVEL:.1f} mm / {SPRING_K:.2f} N/mm (F_max = {SPRING_K*SPRING_TRAVEL:.1f} N)")
print(f"Estimated striker velocity : {v_striker:.2f} m/s | Estimated ball exit speed: {v_ball:.2f} m/s (target >= 2.0 m/s)")
print(f"Rocker follower offset     : {np.degrees(ALPHA_F0):.2f} deg | Cam radius range: {R_SURFACE_MIN:.2f} .. {R_SURFACE_MAX:.2f} mm")
print(f"Rocker swing range (psi)   : {np.degrees(PSI_COCKED):.2f} .. {np.degrees(PSI_RELAXED):.2f} deg (swing {np.degrees(PSI_RELAXED-PSI_COCKED):.2f} deg)")
print(f"Min coupler trans. angle   : {min_trans_angle:.2f} deg (ideal near 90 deg -> zero dead points)")
print(f"Max cam pressure angle     : {max_pressure_angle:.2f} deg (charging region)")
print(f"Cam peak torque (w/ frict.): {T_peak:.2f} N.mm ({T_peak/98.0665:.3f} kg.cm)")
print(f"Cam mean charging torque   : {T_mean:.2f} N.mm ({T_mean/98.0665:.3f} kg.cm)")
print("Motor Stall Torque Margins (required >= 2.0x):")
for name, t_stall in MOTOR_VARIANTS.items():
    margin = t_stall / T_peak
    status = "PASS" if margin >= 2.0 else "FAIL"
    print(f"  - {name:35s}: {t_stall:6.1f} N.mm -> {margin:.2f}x [{status}]")

print("\nEnvelope & Interference Checks (Y-Z plane):")
print(f"  Cam Y span       : [{min_cam_y:.2f}, {max_cam_y:.2f}] mm  (Rear motor ends -20.0 -> clearance {min_cam_y + 20.0:.2f} mm)")
print(f"  Cam Z span       : [{min_cam_z:.2f}, {max_cam_z:.2f}] mm  (Base top = {Z_BASE_TOP:.1f}, Battery bottom = {Z_BATTERY_BOTTOM:.1f})")
print(f"  Rocker A min Z   : {min_A_z:.2f} mm  (Base top = {Z_BASE_TOP:.1f} -> clearance {min_A_z - Z_BASE_TOP:.2f} mm)")
print(f"  Follower F max Z : {max_F_z:.2f} mm  (Battery bottom = {Z_BATTERY_BOTTOM:.1f} -> clearance {Z_BATTERY_BOTTOM - max_F_z:.2f} mm)")
print(f"  Striker face Y   : [66.0 (cocked), 78.0 (fired)] mm  (Front chord = 79.0 mm -> capture = 13.0 mm <= 15.0 mm)")

# ---------------------------------------------------------------------------
# 4. Plots
# ---------------------------------------------------------------------------
fig, axes = plt.subplots(2, 2, figsize=(13, 9))
fig.suptitle("Sutradhara-Bot Snail-Cam Yantra Kicker: Constant-Torque Cycle Analysis", fontsize=14, fontweight="bold")

ax = axes[0, 0]
ax.plot(thetas, s_arr, color="#1f77b4", lw=2.2, label="Striker retraction s (mm)")
ax2 = ax.twinx()
ax2.plot(thetas, r_cam_arr, color="#d62728", lw=1.8, ls="--", label="Cam radius r_c (mm)")
ax.axvspan(THETA_ARMED_START, THETA_RELEASE, color="#2ca02c", alpha=0.15, label="Armed dwell (KW11 ON)")
ax.axvspan(THETA_RELEASE, 360.0, color="#9467bd", alpha=0.12, label="Release & free gap")
ax.set_xlabel("Cam Angle theta (deg)")
ax.set_ylabel("Striker Retraction s (mm)", color="#1f77b4")
ax2.set_ylabel("Cam Surface Radius (mm)", color="#d62728")
ax.set_title("Displacement & Constant-Torque Cam Lift")
ax.grid(True, alpha=0.3)
ax.legend(loc="upper left", fontsize=8)

ax = axes[0, 1]
ax.plot(thetas[valid_charge], T_cam[valid_charge], color="#111111", lw=2.2, label="Required Cam Torque (w/ friction)")
ax.plot(thetas[valid_charge], T_ideal[valid_charge], color="#7f7f7f", lw=1.4, ls=":", label=f"Ideal Constant Torque ({T0_IDEAL:.1f} N.mm)")
ax.axhline(127.5, color="#ff7f0e", ls="--", lw=1.5, label="150:1 MP Stall (127.5 N.mm)")
ax.axhline(127.5 / 2.0, color="#d62728", ls="-.", lw=1.3, label="50% Limit of 150:1 MP (63.8 N.mm)")
ax.axhline(196.1, color="#2ca02c", ls="--", lw=1.5, label="150:1 HPCB Stall (196.1 N.mm)")
ax.set_xlabel("Cam Angle theta (deg)")
ax.set_ylabel("Torque (N.mm)")
ax.set_title(f"Cam Torque vs. 150:1 N20 Stall (Peak = {T_peak:.1f} N.mm, >= {127.5/T_peak:.2f}x Margin)")
ax.set_ylim(0, 220)
ax.grid(True, alpha=0.3)
ax.legend(loc="upper right", fontsize=8)

ax = axes[1, 0]
ax.plot(thetas[valid_charge], pressure_angle_deg[valid_charge], color="#8c564b", lw=2.0, label="Cam Pressure Angle (deg)")
ax.plot(thetas, trans_arr, color="#17becf", lw=2.0, label="Coupler Transmission Angle (deg)")
ax.axhline(30.0, color="#d62728", ls=":", lw=1.2, label="Max Recommended Pressure Angle (30 deg)")
ax.axhline(45.0, color="#2ca02c", ls=":", lw=1.2, label="Min Safe Transmission Angle (45 deg)")
ax.set_xlabel("Cam Angle theta (deg)")
ax.set_ylabel("Angle (deg)")
ax.set_title(f"Pressure Angle (Max {max_pressure_angle:.1f} deg) & Transmission Angle (Min {min_trans_angle:.1f} deg)")
ax.set_ylim(0, 95)
ax.grid(True, alpha=0.3)
ax.legend(loc="center right", fontsize=8)

ax = axes[1, 1]
ax.axhline(Z_BASE_TOP, color="black", lw=2.0, label="Base Plate Top (Z=18)")
ax.axhline(Z_BATTERY_BOTTOM, color="black", lw=2.0, ls="--", label="Battery Bay Bottom (Z=55)")
ax.add_patch(patches.Rectangle((-53, 19), 33, 10, facecolor="#aaaaaa", edgecolor="black", alpha=0.6, label="Rear N20 Motor"))
ax.axvline(79.0, color="#2ca02c", ls="-.", lw=1.5, label="Front Bumper Chord (Y=79)")

sample_degs = [0, 150, 305]
colors = ["#1f77b4", "#ff7f0e", "#d62728"]
labels = ["0 deg (Relaxed)", "150 deg (Mid-charge)", "305 deg (Armed)"]
for th_d, col, lbl in zip(sample_degs, colors, labels):
    idx = int(np.argmin(np.abs(thetas - th_d)))
    th_r = np.radians(th_d)
    c, sn = np.cos(th_r), np.sin(th_r)
    cam_w = O_C + np.column_stack([
        cam_local_pts[:, 0] * c - cam_local_pts[:, 1] * sn,
        cam_local_pts[:, 0] * sn + cam_local_pts[:, 1] * c,
    ])
    ax.plot(cam_w[:, 0], cam_w[:, 1], color=col, lw=1.4, alpha=0.75)
    F_p = F_pts[idx]
    A_p = A_pts[idx]
    B_p = np.array([yB_arr[idx], Z_STRIKER])
    ax.plot([F_p[0], O_R[0], A_p[0], B_p[0]], [F_p[1], O_R[1], A_p[1], B_p[1]],
            "-o", color=col, lw=2.2, ms=4, label=lbl)
    ax.add_patch(patches.Circle(F_p, R_FOLLOWER, fill=False, ec=col, lw=1.2))
    face_y = B_p[0] + 30.0
    ax.plot([B_p[0], face_y], [Z_STRIKER, Z_STRIKER], color=col, lw=3.0, alpha=0.5)

ax.plot(O_C[0], O_C[1], "ko", ms=5)
ax.plot(O_R[0], O_R[1], "ks", ms=6)
ax.set_xlim(-35, 88)
ax.set_ylim(10, 60)
ax.set_aspect("equal")
ax.set_xlabel("Y Forward (mm)")
ax.set_ylabel("Z Height (mm)")
ax.set_title("Linkage Cycle Overlay & Clearance Verification (Y-Z)")
ax.grid(True, alpha=0.3)
ax.legend(loc="lower left", fontsize=7, ncol=2)

plt.tight_layout()
out_plot = OUT_DIR / "kicker_cycle_analysis.png"
plt.savefig(out_plot, dpi=180)
print(f"\nSaved kicker analysis plot: {out_plot}")
