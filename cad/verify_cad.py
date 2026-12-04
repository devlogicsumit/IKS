"""
Automated CAD Verification Script for Sutradhara-Bot:
  1. Envelope diameter (<= 175 mm) and body height (< 175 mm excluding handle)
  2. Ball capture zone depth (<= 15 mm for 42 mm golf ball)
  3. Handle vertical clearance (>= 50 mm) and white top disc diameter (>= 40 mm)
  4. 220 x 220 mm print-bed bounding box fit per printable part
  5. Exact B-Rep boolean interference check across non-contacting pairs
  6. Mass breakdown from CAD volumes + hardware catalog masses
"""

from pathlib import Path
import sys
import math
import cadquery as cq
import trimesh

CAD_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(CAD_DIR))

import params as P
from assembly import build_all_parts
from parts.hardware_ref import build_omni_wheels_and_motors, build_pillars, build_lipo_and_pcbs, build_golf_ball


def max_cylindrical_radius(wp: cq.Workplane) -> float:
    """Compute max XY radial distance of tessellated vertices."""
    verts, _ = wp.val().tessellate(0.1)
    return max(math.hypot(v.x, v.y) for v in verts)


def main():
    parts = build_all_parts()
    wheels, motors = build_omni_wheels_and_motors()
    pillars = build_pillars()
    pcbs = build_lipo_and_pcbs()
    ball = build_golf_ball()

    print("=== 1. ENVELOPE & RULE CHECKS ===")
    # Check non-handle parts for diameter <= 175 mm and height < 175 mm
    max_r = 0.0
    max_body_z = 0.0
    for name, wp in parts.items():
        bb = wp.val().BoundingBox()
        r_part = max_cylindrical_radius(wp)
        max_r = max(max_r, r_part)
        if name != "handle":
            max_body_z = max(max_body_z, bb.zmax)

    wheel_r = max_cylindrical_radius(wheels)
    max_r = max(max_r, wheel_r)

    handle_bb = parts["handle"].val().BoundingBox()
    disc_bb = parts["top_disc"].val().BoundingBox()
    shell_bb = parts["shell"].val().BoundingBox()
    # Handle clearance above top_disc top surface:
    handle_clear = P.HANDLE_GRIP_Z_BOT - disc_bb.zmax
    disc_diam = max(disc_bb.xmax - disc_bb.xmin, disc_bb.ymax - disc_bb.ymin)
    capture_depth = P.POCKET_Y_TIP - P.POCKET_Y_BACK

    print(f"Max envelope diameter  : {2*max_r:.2f} mm  (Limit <= {P.RULE_MAX_DIAMETER:.1f} mm) -> {'PASS' if 2*max_r <= P.RULE_MAX_DIAMETER else 'FAIL'}")
    print(f"Max body height (no hdl): {max_body_z:.2f} mm  (Limit <  {P.RULE_MAX_HEIGHT:.1f} mm) -> {'PASS' if max_body_z < P.RULE_MAX_HEIGHT else 'FAIL'}")
    print(f"Ball capture depth     : {capture_depth:.2f} mm  (Limit <= {P.RULE_MAX_CAPTURE_DEPTH:.1f} mm) -> {'PASS' if capture_depth <= P.RULE_MAX_CAPTURE_DEPTH else 'FAIL'}")
    print(f"Handle hand clearance  : {handle_clear:.2f} mm  (Limit >= {P.RULE_MIN_HANDLE_CLEARANCE:.1f} mm) -> {'PASS' if handle_clear >= P.RULE_MIN_HANDLE_CLEARANCE else 'FAIL'}")
    print(f"White top disc diam    : {disc_diam:.2f} mm  (Limit >= {P.RULE_MIN_TOP_DISC_DIAM:.1f} mm) -> {'PASS' if disc_diam >= P.RULE_MIN_TOP_DISC_DIAM else 'FAIL'}")

    print("\n=== 2. 3D PRINT BED FIT (<= 220 x 220 mm) ===")
    all_bed_ok = True
    for name, wp in parts.items():
        bb = wp.val().BoundingBox()
        dx, dy, dz = bb.xmax - bb.xmin, bb.ymax - bb.ymin, bb.zmax - bb.zmin
        ok = (dx <= P.PRINT_BED_MAX) and (dy <= P.PRINT_BED_MAX)
        all_bed_ok &= ok
        print(f"  {name:22s}: {dx:5.1f} x {dy:5.1f} x {dz:5.1f} mm -> {'PASS' if ok else 'FAIL'}")

    print("\n=== 3. B-REP INTERFERENCE CHECKS ===")
    # Check key pairs that must NOT collide (> 0.5 mm^3 threshold for tangent contact tolerance)
    check_pairs = [
        ("snail_cam", parts["snail_cam"], "base_plate", parts["base_plate"]),
        ("snail_cam", parts["snail_cam"], "battery_bay", parts["battery_bay"]),
        ("snail_cam", parts["snail_cam"], "kicker_bulkhead", parts["kicker_bulkhead"]),
        ("snail_cam", parts["snail_cam"], "kicker_motor_mount", parts["kicker_motor_mount"]),
        ("rocker_arm", parts["rocker_arm"], "base_plate", parts["base_plate"]),
        ("coupler_link", parts["coupler_link"], "base_plate", parts["base_plate"]),
        ("rocker_arm", parts["rocker_arm"], "battery_bay", parts["battery_bay"]),
        ("rocker_arm", parts["rocker_arm"], "snail_cam", parts["snail_cam"]),
        ("striker", parts["striker"], "base_plate", parts["base_plate"]),
        ("striker", parts["striker"], "kicker_bulkhead", parts["kicker_bulkhead"]),
        ("kicker_motor_mount", parts["kicker_motor_mount"], "drive_motor_mount_m1", parts["drive_motor_mount_m1"]),
        ("kicker_motor_mount", parts["kicker_motor_mount"], "hw_n20_motors", motors),
        ("base_plate", parts["base_plate"], "hw_omni_wheels", wheels),
        ("shell", parts["shell"], "hw_omni_wheels", wheels),
        ("camera_mount", parts["camera_mount"], "top_disc", parts["top_disc"]),
        ("handle", parts["handle"], "top_disc", parts["top_disc"]),
        ("battery_bay", parts["battery_bay"], "electronics_deck", parts["electronics_deck"]),
        ("striker", parts["striker"], "golf_ball", ball),
    ]
    interference_failures = 0
    for n1, w1, n2, w2 in check_pairs:
        inter = w1.intersect(w2)
        vol = sum(s.Volume() for s in inter.solids().vals()) if inter.solids().vals() else 0.0
        status = "PASS" if vol < 0.5 else f"INTERFERENCE ({vol:.2f} mm^3)"
        if vol >= 0.5:
            interference_failures += 1
        print(f"  {n1:20s} vs {n2:22s}: {vol:6.3f} mm^3 -> {status}")

    print("\n=== 4. MASS BREAKDOWN (ESTIMATED FROM CAD VOLUMES + HARDWARE) ===")
    printed_vol_cm3 = 0.0
    for name, wp in parts.items():
        vol_cm3 = sum(s.Volume() for s in wp.solids().vals()) / 1000.0
        printed_vol_cm3 += vol_cm3
        mass_g = vol_cm3 * P.PETG_INFILL_DENSITY
        print(f"  Printed {name:22s}: {vol_cm3:6.2f} cm^3 -> {mass_g:5.1f} g")
    printed_mass_g = printed_vol_cm3 * P.PETG_INFILL_DENSITY

    hw_masses_g = {
        "3x N20 drive encoder motors": 3 * 12.0,
        "1x 150:1 N20 kicker motor": 10.0,
        "3x 48mm omni wheels": 3 * 22.0,
        "2S 7.4V 1000mAh LiPo": 58.0,
        "ESP32 DevKit + 2x TB6612 + Buck + IMU": 32.0,
        "OpenMV Cam H7": 18.0,
        "Fasteners, M3 rods, switch, fuse, wiring, spring": 48.0,
    }
    hw_total_g = sum(hw_masses_g.values())
    total_mass_g = printed_mass_g + hw_total_g
    print(f"  --- Total Printed (PETG @ 0.50 g/cm^3 eq.) : {printed_mass_g:6.1f} g")
    for k, v in hw_masses_g.items():
        print(f"  HW {k:40s}: {v:5.1f} g")
    print(f"  === ESTIMATED TOTAL ROBOT MASS           : {total_mass_g:6.1f} g ({total_mass_g/1000:.3f} kg) ===")

    if interference_failures > 0 or not all_bed_ok:
        sys.exit(1)


if __name__ == "__main__":
    main()
