"""
Non-printed Off-the-Shelf Hardware Reference Models (for assembly renders & clearance checks):
  - 3x N20 encoder drive motors + 48 mm omni wheels
  - 1x 150:1 N20 kicker motor
  - 4x M3 structural standoffs / pillars
  - 2S LiPo pack, ESP32 DevKit, 2x TB6612FNG, 5V Buck, MPU6050, OpenMV Cam H7
  - 42 mm Golf Ball reference
"""

import cadquery as cq
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import params as P


def build_omni_wheels_and_motors() -> tuple[cq.Workplane, cq.Workplane]:
    wheels = None
    motors = None
    for ang in P.WHEEL_ANGLES_DEG:
        wx, wy = P.polar_xy(ang, P.WHEEL_RADIAL_R)
        w = (
            cq.Workplane("XZ")
            .workplane(offset=-P.WHEEL_WIDTH / 2.0)
            .circle(P.WHEEL_R)
            .extrude(P.WHEEL_WIDTH)
            .translate((0, 0, P.WHEEL_R))
            .rotate((0, 0, 0), (0, 0, 1), -ang)
            .translate((wx, wy, 0))
        )
        wheels = w if wheels is None else wheels.union(w)

        mr = P.WHEEL_RADIAL_R - P.WHEEL_WIDTH / 2.0 - 3.0 - P.N20_TOTAL_LEN / 2.0
        mx, my = P.polar_xy(ang, mr)
        m = (
            cq.Workplane("XY")
            .workplane(offset=P.WHEEL_R - P.N20_H / 2.0)
            .rect(P.N20_W, P.N20_TOTAL_LEN)
            .extrude(P.N20_H)
            .rotate((0, 0, 0), (0, 0, 1), -ang)
            .translate((mx, my, 0))
        )
        motors = m if motors is None else motors.union(m)

    # Add 150:1 Kicker N20 motor along +X
    km = (
        cq.Workplane("XY")
        .workplane(offset=P.KICKER_MOTOR_Z - P.N20_W / 2.0)
        .center(P.KICKER_MOTOR_X_START + P.N20_BODY_LEN / 2.0, P.KICKER_MOTOR_Y)
        .rect(P.N20_BODY_LEN, P.N20_H)
        .extrude(P.N20_W)
    )
    # 3 mm shaft into cam
    kshaft = (
        cq.Workplane("YZ")
        .workplane(offset=0.0)
        .center(P.KICKER_MOTOR_Y, P.KICKER_MOTOR_Z)
        .circle(1.5)
        .extrude(P.KICKER_MOTOR_X_START)
    )
    motors = motors.union(km).union(kshaft)
    return wheels, motors


def build_pillars() -> cq.Workplane:
    pillars = None
    for ang, rad in P.PILLAR_SPECS_DEG_R:
        px, py = P.polar_xy(ang, rad)
        rod = (
            cq.Workplane("XY")
            .workplane(offset=P.BASE_Z_TOP)
            .center(px, py)
            .circle(P.PILLAR_OD / 2.0 - 0.5)
            .extrude(P.BODY_TOP_Z - 3.0 - P.BASE_Z_TOP)
        )
        pillars = rod if pillars is None else pillars.union(rod)
    return pillars


def build_lipo_and_pcbs() -> cq.Workplane:
    lipo = (
        cq.Workplane("XY")
        .workplane(offset=P.BATTERY_Z_TOP + 0.5)
        .rect(P.LIPO_SIZE[0], P.LIPO_SIZE[1])
        .extrude(P.LIPO_SIZE[2])
    )
    z_pcb = P.ELEC_Z_TOP + 1.5
    esp = cq.Workplane("XY").workplane(offset=z_pcb).center(-32.0, -8.0).rect(28.0, 54.0).extrude(10.0)
    tb1 = cq.Workplane("XY").workplane(offset=z_pcb).center(32.0, 12.0).rect(21.0, 21.0).extrude(8.0)
    tb2 = cq.Workplane("XY").workplane(offset=z_pcb).center(32.0, -16.0).rect(21.0, 21.0).extrude(8.0)
    buck = cq.Workplane("XY").workplane(offset=z_pcb).center(0.0, -36.0).rect(24.0, 18.0).extrude(8.0)
    mpu = cq.Workplane("XY").workplane(offset=z_pcb).center(0.0, 0.0).rect(21.0, 16.0).extrude(4.0)
    openmv = (
        cq.Workplane("XY")
        .rect(36.0, 12.0)
        .extrude(34.0)
        .translate((0, 6.0, -17.0))
        .rotate((0, 0, 0), (1, 0, 0), P.OPENMV_TILT_DEG)
        .translate((0.0, 39.0, 128.0))
    )
    return lipo.union(esp).union(tb1).union(tb2).union(buck).union(mpu).union(openmv)


def build_golf_ball() -> cq.Workplane:
    return (
        cq.Workplane("XY")
        .workplane(offset=P.BALL_RADIUS)
        .center(0.0, P.POCKET_Y_BACK + P.BALL_RADIUS)
        .sphere(P.BALL_RADIUS)
    )
