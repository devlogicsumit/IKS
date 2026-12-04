"""
Chassis structural plates:
  - base_plate (Z = 15..18 mm)
  - battery_bay (Z = 55..58 mm + containment rails + switch/fuse tab)
  - electronics_deck (Z = 80..83 mm + PCB mounting pads & wire slots)
"""

import math
import cadquery as cq
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import params as P


def _cut_pillar_holes(wp: cq.Workplane) -> cq.Workplane:
    for ang, rad in P.PILLAR_SPECS_DEG_R:
        px, py = P.polar_xy(ang, rad)
        wp = wp.pushPoints([(px, py)]).circle(P.PILLAR_ID / 2.0).cutThruAll()
    return wp


def build_base_plate() -> cq.Workplane:
    # Start with main circular disc at Z = BASE_Z_BOT .. BASE_Z_TOP
    plate = (
        cq.Workplane("XY")
        .workplane(offset=P.BASE_Z_BOT)
        .circle(P.BASE_OUTER_R)
        .extrude(P.BASE_THICK)
    )

    # Subtract 3 omni wheel bays at 60 / 180 / 300 deg
    for ang in P.WHEEL_ANGLES_DEG:
        cx, cy = P.polar_xy(ang, (P.WHEEL_CUTOUT_RADIAL_START + P.SHELL_OUTER_R + 4.0) / 2.0)
        radial_len = (P.SHELL_OUTER_R + 4.0) - P.WHEEL_CUTOUT_RADIAL_START
        # In polar_xy, wheel angle CW from +Y has tangential width along local X, radial along local Y
        cut = (
            cq.Workplane("XY")
            .workplane(offset=P.BASE_Z_BOT - 1.0)
            .rect(P.WHEEL_CUTOUT_TANGENTIAL_W, radial_len)
            .extrude(P.BASE_THICK + 2.0)
            .rotate((0, 0, 0), (0, 0, 1), -ang)
            .translate((cx, cy, 0))
        )
        plate = plate.cut(cut)

    # Subtract front ball capture pocket notch (clear from Y = 65.5 outward)
    pocket_pts = [
        (-P.POCKET_INNER_HALF_W, P.POCKET_Y_BACK - 0.5),
        (P.POCKET_INNER_HALF_W, P.POCKET_Y_BACK - 0.5),
        (P.POCKET_HORN_X + 2.0, P.SHELL_OUTER_R + 2.0),
        (-P.POCKET_HORN_X - 2.0, P.SHELL_OUTER_R + 2.0),
    ]
    pocket_cut = (
        cq.Workplane("XY")
        .workplane(offset=P.BASE_Z_BOT - 1.0)
        .polyline(pocket_pts)
        .close()
        .extrude(P.BASE_THICK + 2.0)
    )
    plate = plate.cut(pocket_cut)

    # Wire pass-through slot near rear-left and pillar M3 mounting holes
    for ang, rad in P.PILLAR_SPECS_DEG_R:
        px, py = P.polar_xy(ang, rad)
        hole = (
            cq.Workplane("XY")
            .workplane(offset=P.BASE_Z_BOT - 1.0)
            .center(px, py)
            .circle(P.PILLAR_ID / 2.0)
            .extrude(P.BASE_THICK + 2.0)
        )
        plate = plate.cut(hole)

    return plate


def build_battery_bay() -> cq.Workplane:
    # Compact central tray with 4 pillar ears
    tray = (
        cq.Workplane("XY")
        .workplane(offset=P.BATTERY_Z_BOT)
        .rect(86.0, 56.0)
        .extrude(P.BATTERY_THICK)
        .edges("|Z")
        .fillet(6.0)
    )
    # Add 4 mounting ears out to pillar locations
    for ang, rad in P.PILLAR_SPECS_DEG_R:
        px, py = P.polar_xy(ang, rad)
        arm = (
            cq.Workplane("XY")
            .workplane(offset=P.BATTERY_Z_BOT)
            .polyline([(0, 0), (px, py)])
            .close()
        )
        # Bridge cylinder + strut to center
        strut_len = math.hypot(px, py)
        strut_ang = math.degrees(math.atan2(px, py))
        strut = (
            cq.Workplane("XY")
            .workplane(offset=P.BATTERY_Z_BOT)
            .rect(10.0, strut_len)
            .extrude(P.BATTERY_THICK)
            .translate((0, strut_len / 2.0, 0))
            .rotate((0, 0, 0), (0, 0, 1), -strut_ang)
        )
        ear = (
            cq.Workplane("XY")
            .workplane(offset=P.BATTERY_Z_BOT)
            .center(px, py)
            .circle(P.PILLAR_OD / 2.0 + 1.5)
            .extrude(P.BATTERY_THICK)
        )
        tray = tray.union(strut).union(ear)

    # Containment walls around 2S LiPo (74 x 38 mm interior)
    wall_h = 9.0
    wall_t = 2.5
    outer_box = (
        cq.Workplane("XY")
        .workplane(offset=P.BATTERY_Z_TOP)
        .rect(P.BATTERY_BAY_W + 2 * wall_t, P.BATTERY_BAY_D + 2 * wall_t)
        .extrude(wall_h)
    )
    inner_cut = (
        cq.Workplane("XY")
        .workplane(offset=P.BATTERY_Z_TOP - 0.5)
        .rect(P.BATTERY_BAY_W, P.BATTERY_BAY_D)
        .extrude(wall_h + 1.0)
    )
    # Strap slots on front/back walls
    strap_cut = (
        cq.Workplane("XY")
        .workplane(offset=P.BATTERY_Z_TOP + 2.0)
        .rect(20.0, P.BATTERY_BAY_D + 2 * wall_t + 2.0)
        .extrude(4.0)
    )
    walls = outer_box.cut(inner_cut).cut(strap_cut)
    tray = tray.union(walls)

    # Rear-right main switch & 5A fuse mounting tab (at 145 deg, r = 68 mm)
    sw_x, sw_y = P.polar_xy(145.0, 66.0)
    sw_tab = (
        cq.Workplane("XY")
        .workplane(offset=P.BATTERY_Z_BOT)
        .rect(18.0, 24.0)
        .extrude(P.BATTERY_THICK)
        .rotate((0, 0, 0), (0, 0, 1), -145.0)
        .translate((sw_x, sw_y, 0))
    )
    tray = tray.union(sw_tab)

    # Cut pillar M3 holes
    for ang, rad in P.PILLAR_SPECS_DEG_R:
        px, py = P.polar_xy(ang, rad)
        hole = (
            cq.Workplane("XY")
            .workplane(offset=P.BATTERY_Z_BOT - 1.0)
            .center(px, py)
            .circle(P.PILLAR_ID / 2.0)
            .extrude(P.BATTERY_THICK + 2.0)
        )
        tray = tray.cut(hole)

    return tray


def build_electronics_deck() -> cq.Workplane:
    deck = (
        cq.Workplane("XY")
        .workplane(offset=P.ELEC_Z_BOT)
        .circle(72.0)
        .extrude(P.ELEC_THICK)
    )
    # Trim front edge slightly to leave room for camera wiring drop & front clearance
    front_trim = (
        cq.Workplane("XY")
        .workplane(offset=P.ELEC_Z_BOT - 1.0)
        .center(0, 68.0)
        .rect(150.0, 20.0)
        .extrude(P.ELEC_THICK + 2.0)
    )
    deck = deck.cut(front_trim)

    # Wire routing slots (left, right, center-front)
    for sx, sy, sw, sd in [(-36.0, 28.0, 10.0, 18.0), (36.0, 28.0, 10.0, 18.0), (0.0, 48.0, 24.0, 8.0)]:
        slot = (
            cq.Workplane("XY")
            .workplane(offset=P.ELEC_Z_BOT - 1.0)
            .center(sx, sy)
            .rect(sw, sd)
            .extrude(P.ELEC_THICK + 2.0)
        )
        deck = deck.cut(slot)

    # PCB standoff pads (2.0 mm tall) for MPU6050 at center (0,0), ESP32 (-30, -10), TB6612s (+32, +6/-22)
    pads = [
        (0.0, 0.0, 22.0, 17.0),       # MPU6050 center yaw reference
        (-32.0, -8.0, 29.0, 55.0),    # ESP32 DevKit
        (32.0, 12.0, 22.0, 22.0),     # TB6612 #1
        (32.0, -16.0, 22.0, 22.0),    # TB6612 #2
        (0.0, -36.0, 25.0, 19.0),     # 5V 3A Buck
    ]
    for px, py, pw, pd in pads:
        pad = (
            cq.Workplane("XY")
            .workplane(offset=P.ELEC_Z_TOP)
            .center(px, py)
            .rect(pw, pd)
            .extrude(1.5)
        )
        deck = deck.union(pad)

    # Pillar holes
    for ang, rad in P.PILLAR_SPECS_DEG_R:
        px, py = P.polar_xy(ang, rad)
        hole = (
            cq.Workplane("XY")
            .workplane(offset=P.ELEC_Z_BOT - 1.0)
            .center(px, py)
            .circle(P.PILLAR_ID / 2.0)
            .extrude(P.ELEC_THICK + 2.0)
        )
        deck = deck.cut(hole)

    return deck
