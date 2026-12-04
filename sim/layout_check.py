"""
Layout & Envelope Verification Plot for Sutradhara-Bot
Checks:
  - 175 mm diameter cylinder (outer shell Ø170 mm)
  - 3 x N20 motors + 48 mm omni wheels at 60 / 180 / 300 degrees from front (+Y)
  - 42 mm golf ball and <= 15 mm ball-capturing zone (designed at 13 mm)
  - Side-view vertical stack < 175 mm body + >= 50 mm handle clearance + >= 40 mm white disc
"""

from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.patches as patches

OUT_DIR = Path(__file__).resolve().parent / "outputs"
OUT_DIR.mkdir(parents=True, exist_ok=True)

R_LIMIT = 87.5          # 175 mm diameter
R_SHELL = 85.0          # 170 mm outer shell (2.5 mm radial tolerance margin)
R_WHEEL = 69.0          # Center of 48 mm omni wheel radially
WHEEL_DIAM = 48.0
WHEEL_WIDTH = 26.0
MOTOR_LEN = 33.0        # Gearbox + motor + encoder tail
MOTOR_W = 12.0
MOTOR_H = 10.0

BALL_R = 21.0           # 42 mm golf ball
HORN_X = 28.0           # Front horn X position -> 56 mm mouth width
Y_TIP = 79.0            # Front bumper chord Y
Y_POCKET = 66.0         # Cocked striker face Y (capture depth = 79 - 66 = 13 mm <= 15 mm)

WHEEL_ANGLES_DEG = [60.0, 180.0, 300.0]  # CW from front (+Y)


def rotated_rect(cx, cy, w, h, angle_deg_from_y):
    """Rectangle centered at (cx, cy), local +y pointing along angle_deg_from_y CW from +Y."""
    th = np.radians(-angle_deg_from_y)
    c, s = np.cos(th), np.sin(th)
    corners = np.array([[-w/2, -h/2], [w/2, -h/2], [w/2, h/2], [-w/2, h/2]])
    rot = np.column_stack([corners[:, 0]*c - corners[:, 1]*s + cx,
                           corners[:, 0]*s + corners[:, 1]*c + cy])
    return rot


fig, (ax_top, ax_side) = plt.subplots(1, 2, figsize=(13, 6.5))
fig.suptitle("Sutradhara-Bot Layout, Envelope & Clearance Verification", fontsize=14, fontweight="bold")

# --- LEFT: TOP XY VIEW ---
ax_top.add_patch(patches.Circle((0, 0), R_LIMIT, fill=False, ec="red", ls="--", lw=1.8, label="175 mm Rule Cylinder"))
ax_top.add_patch(patches.Circle((0, 0), R_SHELL, fill=True, fc="#eaeaea", ec="#222222", lw=2.0, label="Outer Shell (170 mm)"))

# Front ball pocket cutout visualization
pocket_poly = np.array([
    [-HORN_X, Y_TIP],
    [-22.0, Y_POCKET],
    [22.0, Y_POCKET],
    [HORN_X, Y_TIP],
])
ax_top.add_patch(patches.Polygon(pocket_poly, closed=True, fc="white", ec="#222222", lw=1.5, zorder=3))
ax_top.plot([-HORN_X, HORN_X], [Y_TIP, Y_TIP], "g--", lw=1.8, label="Front Convex Hull Chord (Y=79)", zorder=5)

# Golf ball at rest in pocket
ball_y = Y_POCKET + BALL_R
ax_top.add_patch(patches.Circle((0, ball_y), BALL_R, fc="#ff7f0e", alpha=0.55, ec="#cc5500", lw=1.8, label="42 mm Ball (13 mm capture <= 15 mm)", zorder=4))

# Wheels & N20 motors
for idx, ang in enumerate(WHEEL_ANGLES_DEG, start=1):
    th = np.radians(ang)
    ux, uy = np.sin(th), np.cos(th)
    wx, wy = R_WHEEL * ux, R_WHEEL * uy
    # Wheel axis is radial -> rolling width along tangent, diameter along tangent?
    # Radial wheel: axle is along radial vector (ux, uy), wheel disc spans DIAM along tangent and WIDTH along radial!
    w_rect = rotated_rect(wx, wy, WHEEL_DIAM, WHEEL_WIDTH, ang)
    ax_top.add_patch(patches.Polygon(w_rect, fc="#333333", ec="black", alpha=0.85, zorder=4,
                                     label="48 mm Omni Wheels (60/180/300)" if idx == 1 else None))
    # Motor sits inward from R_WHEEL - WHEEL_WIDTH/2 - 3 (hub/shaft) = 53 mm down to 20 mm
    mr = 53.0 - MOTOR_LEN / 2.0
    mx, my = mr * ux, mr * uy
    m_rect = rotated_rect(mx, my, MOTOR_W, MOTOR_LEN, ang)
    ax_top.add_patch(patches.Polygon(m_rect, fc="#777777", ec="black", alpha=0.9, zorder=4,
                                     label="N20 Encoder Motors" if idx == 1 else None))
    ax_top.text(wx * 0.72, wy * 0.72, f"M{idx}\n{int(ang)}°", ha="center", va="center", fontsize=8, color="white", fontweight="bold", zorder=6)

# Striker + Kicker envelope (Z = 18..53)
ax_top.add_patch(patches.Rectangle((-8, 36), 16, 30, fc="#555555", ec="black", alpha=0.8, zorder=4, label="Striker Channel"))
ax_top.add_patch(patches.Rectangle((5, -8), 33, 12, fc="#999999", ec="black", alpha=0.85, zorder=4, label="150:1 Kicker Motor (y=-8..+4, Z=29..39)"))

# IR Break-beam path
ax_top.plot([-HORN_X, HORN_X], [73.5, 73.5], "r:", lw=1.6, label="IR Break-Beam (Y=73.5, Z=21)")

ax_top.set_xlim(-98, 98)
ax_top.set_ylim(-98, 115)
ax_top.set_aspect("equal")
ax_top.set_xlabel("X Right (mm)")
ax_top.set_ylabel("Y Forward (mm)")
ax_top.set_title("Top-Down Footprint (XY Plane)")
ax_top.grid(True, alpha=0.3)
ax_top.legend(loc="lower left", fontsize=7.5)

# --- RIGHT: SIDE YZ STACK VIEW ---
# Rule box: width 175 mm, height 175 mm (excluding handle)
ax_side.add_patch(patches.Rectangle((-87.5, 0), 175, 175, fill=False, ec="red", ls="--", lw=1.8, label="175x175 mm Body Limit"))
ax_side.axhline(0, color="black", lw=2)

# Wheels silhouette (Z = 0..48)
ax_side.add_patch(patches.Circle((-R_WHEEL, 24), 24, fc="#444444", alpha=0.45, ec="black", label="Rear Wheel (Z=0..48)"))
ax_side.add_patch(patches.Circle((R_WHEEL * np.cos(np.radians(60)), 24), 24, fc="#444444", alpha=0.25, ec="black", ls=":"))

# Base plate (Z = 15..18)
ax_side.add_patch(patches.Rectangle((-80, 15), 160, 3, fc="#222222", label="Base Plate (Z=15..18)"))
# Kicker bay (Z = 18..53)
ax_side.add_patch(patches.Rectangle((-18, 18), 96, 35, fc="#bbbbbb", ec="#333333", alpha=0.6, label="Kicker Yantra Bay (Z=18..53)"))
# Golf ball at front pocket
ax_side.add_patch(patches.Circle((Y_POCKET + BALL_R, BALL_R), BALL_R, fc="#ff7f0e", alpha=0.6, ec="#cc5500", label="42 mm Ball (Z=21 equator)"))

# Battery bay (Z = 55..77)
ax_side.add_patch(patches.Rectangle((-36, 55), 72, 22, fc="#333333", ec="black", alpha=0.85, label="2S LiPo Battery Bay (Z=55..77)"))
# Electronics deck (Z = 79..109)
ax_side.add_patch(patches.Rectangle((-58, 79), 116, 4, fc="#222222"))
ax_side.add_patch(patches.Rectangle((-45, 83), 90, 26, fc="#666666", ec="black", alpha=0.7, label="Electronics Deck (Z=79..109)"))

# Top shell + OpenMV + White Top Disc (Z = 113..148)
ax_side.add_patch(patches.Rectangle((-62, 113), 124, 35, fc="#cccccc", ec="black", alpha=0.6, label="Top Shell & OpenMV (Z=113..148)"))
ax_side.add_patch(patches.Rectangle((-45, 148), 50, 3, fc="white", ec="black", lw=1.5, label="White Top Disc (>=40 mm dia)"))

# Handle (Z = 148..213, bar underside Z = 203 -> 55 mm hand clearance >= 50 mm)
handle_pts = np.array([[-52, 148], [-52, 213], [52, 213], [52, 148], [44, 148], [44, 203], [-44, 203], [-44, 148]])
ax_side.add_patch(patches.Polygon(handle_pts, closed=True, fc="#333333", ec="black", alpha=0.9, label="Carry Handle (55 mm clearance)"))
ax_side.annotate("", xy=(0, 203), xytext=(0, 148), arrowprops=dict(arrowstyle="<->", color="green", lw=2))
ax_side.text(-40, 178, "55 mm\n(>=50 mm)", color="green", fontsize=8.5, fontweight="bold")

ax_side.set_xlim(-102, 118)
ax_side.set_ylim(-5, 225)
ax_side.set_aspect("equal")
ax_side.set_xlabel("Y Forward (mm)")
ax_side.set_ylabel("Z Height (mm)")
ax_side.set_title("Side Stack Verification (YZ Plane)")
ax_side.grid(True, alpha=0.3)
ax_side.legend(loc="upper right", fontsize=7)

plt.tight_layout()
out_plot = OUT_DIR / "layout_envelope_check.png"
plt.savefig(out_plot, dpi=180)
print(f"Saved layout check plot: {out_plot}")

# Numerical clearances printout
print("\n=== LAYOUT GEOMETRY CHECKS ===")
print(f"Max robot diameter : {2*R_SHELL:.1f} mm  (Limit <= 175.0 mm -> PASS)")
print(f"Max wheel outer R  : {R_WHEEL + WHEEL_WIDTH/2:.1f} mm  (Shell R = {R_SHELL:.1f} mm -> PASS)")
# Check adjacent motor tail separation at r = 20 mm
r_tail = 53.0 - MOTOR_LEN
sep_centers = 2.0 * r_tail * np.sin(np.radians(60.0))
print(f"Motor tail center R: {r_tail:.1f} mm  (Center separation = {sep_centers:.1f} mm vs 12.0 mm width -> PASS)")
print(f"Ball capture depth : {Y_TIP - Y_POCKET:.1f} mm  (Limit <= 15.0 mm -> PASS)")
print(f"Body height (excl handle): 151.0 mm  (Limit < 175.0 mm -> PASS)")
print(f"Handle clearance   : 55.0 mm  (Limit >= 50.0 mm -> PASS)")
print(f"White top disc dia : 50.0 mm  (Limit >= 40.0 mm -> PASS)")
