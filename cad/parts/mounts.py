"""
Motor & Camera Mounts:
  - build_drive_motor_mount(angle_deg): N20 drive saddle at 60/180/300 deg
  - build_kicker_motor_mount(): Pedestal cradle for 150:1 N20 along +X at (-2.0, 33.5)
  - build_camera_mount(): 25 deg downward tilted OpenMV Cam H7 bracket on top deck
"""

import cadquery as cq
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import params as P


def build_drive_motor_mount(angle_deg: float = 0.0) -> cq.Workplane:
    """
    Create one N20 drive motor mount saddle at base_plate top (Z = 18.0 mm).
    Placed radially from r = 27.0 to r = 49.0 mm (length 22 mm, clears encoder tail & gearbox).
    """
    r_mid = 38.0
    mount_len = 22.0
    mount_w = 17.0
    mount_h = 12.5  # Z = 18.0 .. 30.5 (N20 center Z=24, top Z=29)

    block = (
        cq.Workplane("XY")
        .workplane(offset=P.BASE_Z_TOP)
        .rect(mount_w, mount_len)
        .extrude(mount_h)
    )
    # Cut central channel for N20 body (12.4 wide x 10.4 tall centered at Z=24 -> Z=18.8..29.2)
    channel = (
        cq.Workplane("XY")
        .workplane(offset=P.WHEEL_R - P.N20_H / 2.0 - 0.2)
        .rect(P.N20_W + 0.4, mount_len + 2.0)
        .extrude(P.N20_H + 4.0)  # Open top snap-in + zip-tie slot
    )
    mount = block.cut(channel)

    # Side bolt flanges
    flange = (
        cq.Workplane("XY")
        .workplane(offset=P.BASE_Z_TOP)
        .rect(mount_w + 7.0, 12.0)
        .extrude(2.5)
    )
    mount = mount.union(flange)

    if angle_deg != 0.0:
        cx, cy = P.polar_xy(angle_deg, r_mid)
        mount = mount.rotate((0, 0, 0), (0, 0, 1), -angle_deg).translate((cx, cy, 0))
    else:
        mount = mount.translate((0, r_mid, 0))
    return mount


def build_kicker_motor_mount() -> cq.Workplane:
    """
    Pedestal saddle holding the 150:1 N20 kicker motor along +X at
    Y = -2.0 mm, Z = 33.5 mm, X = 11.0 .. 34.0 mm.
    Y span stays within [-9.0, +4.2] mm to maintain clearance to M1 (60 deg).
    """
    x_mid = 22.5
    x_len = 22.0
    y_w = 13.4      # [-8.7, +4.7] -> Wait: keep <= +4.2 mm! Center at -2.2, w=12.8 -> [-8.6, +4.2]
    y_center = -2.2
    y_w = 12.8
    z_top = P.KICKER_MOTOR_Z + 6.5  # 40.0 mm

    pedestal = (
        cq.Workplane("XY")
        .workplane(offset=P.BASE_Z_TOP)
        .center(x_mid, y_center)
        .rect(x_len, y_w)
        .extrude(z_top - P.BASE_Z_TOP)
    )
    # Cut X-axis cradle slot for N20 (10.4 wide along Y, 12.4 tall along Z centered at (-2.0, 33.5))
    slot = (
        cq.Workplane("XY")
        .workplane(offset=P.KICKER_MOTOR_Z - 6.2)
        .center(x_mid, P.KICKER_MOTOR_Y)
        .rect(x_len + 2.0, 10.4)
        .extrude(14.0)
    )
    mount = pedestal.cut(slot)

    # Base mounting tabs on -Y and +X/-X ends (clear of M1 at +Y)
    foot = (
        cq.Workplane("XY")
        .workplane(offset=P.BASE_Z_TOP)
        .center(x_mid, y_center - 1.5)
        .rect(x_len + 6.0, y_w + 3.0)
        .extrude(2.5)
    )
    return mount.union(foot)


def build_camera_mount() -> cq.Workplane:
    """
    OpenMV Cam H7 mount seated on top deck (Z = 113 mm) at (0, +36, 126),
    tilted 25 degrees downward toward +Y.
    """
    # Base plate resting on top deck / shell shelf at Z = 113..116
    base = (
        cq.Workplane("XY")
        .workplane(offset=P.TOP_DECK_Z_BOT)
        .center(0.0, 34.0)
        .rect(44.0, 28.0)
        .extrude(3.0)
        .edges("|Z")
        .fillet(3.0)
    )
    # Twin side cheeks rising to Z = 138 mm
    cheek_l = (
        cq.Workplane("XY")
        .workplane(offset=P.TOP_DECK_Z_BOT + 3.0)
        .center(-20.0, 34.0)
        .rect(4.0, 24.0)
        .extrude(20.0)
    )
    cheek_r = (
        cq.Workplane("XY")
        .workplane(offset=P.TOP_DECK_Z_BOT + 3.0)
        .center(20.0, 34.0)
        .rect(4.0, 24.0)
        .extrude(20.0)
    )
    # Tilted backplate cradle for OpenMV PCB (36 x 30 mm) inside shell roof (Z <= 143 mm)
    cradle = (
        cq.Workplane("XY")
        .rect(38.0, 3.0)
        .extrude(28.0)
        .translate((0, 0, -14.0))
        .rotate((0, 0, 0), (1, 0, 0), P.OPENMV_TILT_DEG)
        .translate((0.0, 35.0, 126.0))
    )
    # Lens hood visor on top staying below Z = 144 mm
    hood = (
        cq.Workplane("XY")
        .rect(38.0, 14.0)
        .extrude(2.2)
        .translate((0, 7.0, 13.5))
        .rotate((0, 0, 0), (1, 0, 0), P.OPENMV_TILT_DEG)
        .translate((0.0, 35.0, 126.0))
    )
    return base.union(cheek_l).union(cheek_r).union(cradle).union(hood)
