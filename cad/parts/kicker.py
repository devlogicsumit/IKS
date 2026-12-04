"""
Kicker Yantra Linkage Parts (Y-Z plane around X = 0):
  1. build_snail_cam()       : Constant-torque snail cam + D-shaft hub + KW11 trigger lobe
  2. build_rocker_arm()      : Spring-loaded rocker with central follower & twin lower forks
  3. build_coupler_link()    : Twin coupler link bars connecting rocker A to striker B
  4. build_striker()         : Guided linear striker carriage (cocked state Y_face=66 mm)
  5. build_kicker_bulkhead() : Rear spring wall, front linear guide, rocker pivot towers, KW11 shelf
"""

import math
import cadquery as cq
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import params as P


def build_snail_cam() -> cq.Workplane:
    """Constant-torque snail cam in Y-Z plane, extruded across X in [-3, +3] mm."""
    pts_2d = P.cam_profile_points(180)
    # Close step drop cleanly back to start point
    cy, cz = P.CAM_CENTER_YZ

    # Build in XY then rotate to YZ plane (X->extrusion, Y->cam_x, Z->cam_y)
    cam_body = (
        cq.Workplane("YZ")
        .workplane(offset=-P.CAM_THICK / 2.0)
        .polyline(pts_2d)
        .close()
        .extrude(P.CAM_THICK)
    )
    # Hub boss on +X side toward 150:1 N20 D-shaft
    hub = (
        cq.Workplane("YZ")
        .workplane(offset=P.CAM_THICK / 2.0)
        .circle(4.2)
        .extrude(4.5)
    )
    # KW11 actuation lobe on -X side covering armed dwell [295..315 deg]
    lobe_pts = [(0.0, 0.0)]
    for deg in range(290, 316, 5):
        r = 10.0
        lobe_pts.append((r * math.cos(math.radians(deg)), r * math.sin(math.radians(deg))))
    lobe = (
        cq.Workplane("YZ")
        .workplane(offset=-P.CAM_THICK / 2.0 - 2.2)
        .polyline(lobe_pts)
        .close()
        .extrude(2.2)
    )
    cam = cam_body.union(hub).union(lobe)

    # 3.0 mm D-shaft bore
    bore = (
        cq.Workplane("YZ")
        .workplane(offset=-P.CAM_THICK / 2.0 - 3.0)
        .circle(P.N20_SHAFT_D / 2.0 + 0.08)
        .extrude(P.CAM_THICK + 8.5)
    )
    cam = cam.cut(bore)
    return cam.translate((0.0, cy, cz))


def build_rocker_arm(psi_deg: float = 0.45) -> cq.Workplane:
    """
    Rocker pivoting at O_R = (17.0, 48.0).
    Defaults to cocked posture (psi = 0.45 deg) matching cocked striker at Y_face = 66 mm.
    """
    oy, oz = P.ROCKER_PIVOT_YZ
    psi = math.radians(psi_deg)

    # Pivot barrel X in [-7.5, +7.5]
    pivot = (
        cq.Workplane("YZ")
        .workplane(offset=-7.5)
        .center(oy, oz)
        .circle(4.0)
        .extrude(15.0)
    )

    # Upper follower arm (X in [-2.5, +2.5]) at angle alpha = 197.8 + (psi - 26 deg)
    alpha = math.radians(197.80 + (psi_deg - 26.0))
    fy = oy + P.ROCKER_L_IN * math.cos(alpha)
    fz = oz + P.ROCKER_L_IN * math.sin(alpha)
    arm_len = P.ROCKER_L_IN
    ang_up = math.degrees(alpha)
    upper_arm = (
        cq.Workplane("YZ")
        .workplane(offset=-2.5)
        .rect(arm_len, 4.5)
        .extrude(5.0)
        .translate((0, arm_len / 2.0, 0))
        .rotate((0, 0, 0), (1, 0, 0), ang_up)
        .translate((0, oy, oz))
    )
    follower = (
        cq.Workplane("YZ")
        .workplane(offset=-2.5)
        .center(fy, fz)
        .circle(P.FOLLOWER_R)
        .extrude(5.0)
    )

    # Twin lower forks at X in [-5.5, -3.2] and [+3.2, +5.5]
    ay = oy + P.ROCKER_L_OUT * math.sin(psi)
    az = oz - P.ROCKER_L_OUT * math.cos(psi)
    ang_down = math.degrees(math.atan2(az - oz, ay - oy))
    forks = None
    for x_off in (-5.5, 3.2):
        fork = (
            cq.Workplane("YZ")
            .workplane(offset=x_off)
            .rect(P.ROCKER_L_OUT, 3.8)
            .extrude(2.3)
            .translate((0, P.ROCKER_L_OUT / 2.0, 0))
            .rotate((0, 0, 0), (1, 0, 0), ang_down)
            .translate((0, oy, oz))
        )
        boss = (
            cq.Workplane("YZ")
            .workplane(offset=x_off)
            .center(ay, az)
            .circle(1.9)
            .extrude(2.3)
        )
        part = fork.union(boss)
        forks = part if forks is None else forks.union(part)

    rocker = pivot.union(upper_arm).union(follower).union(forks)

    # Pivot M3 bore
    bore = (
        cq.Workplane("YZ")
        .workplane(offset=-8.5)
        .center(oy, oz)
        .circle(1.6)
        .extrude(17.0)
    )
    return rocker.cut(bore)


def build_coupler_link(psi_deg: float = 0.45) -> cq.Workplane:
    """Twin parallel coupler bars connecting rocker A to striker B at X = +/-6.8 mm."""
    oy, oz = P.ROCKER_PIVOT_YZ
    psi = math.radians(psi_deg)
    ay = oy + P.ROCKER_L_OUT * math.sin(psi)
    az = oz - P.ROCKER_L_OUT * math.cos(psi)
    dz = P.STRIKER_Z - az
    dy = math.sqrt(P.COUPLER_LEN ** 2 - dz ** 2)
    by = ay + dy
    bz = P.STRIKER_Z

    ang = math.degrees(math.atan2(bz - az, by - ay))
    links = None
    for x_off in (-8.0, 5.7):
        bar = (
            cq.Workplane("YZ")
            .workplane(offset=x_off)
            .rect(P.COUPLER_LEN, 3.6)
            .extrude(2.3)
            .translate((0, P.COUPLER_LEN / 2.0, 0))
            .rotate((0, 0, 0), (1, 0, 0), ang)
            .translate((0, ay, az))
        )
        end_a = cq.Workplane("YZ").workplane(offset=x_off).center(ay, az).circle(1.9).extrude(2.3)
        end_b = cq.Workplane("YZ").workplane(offset=x_off).center(by, bz).circle(1.9).extrude(2.3)
        one = bar.union(end_a).union(end_b)
        links = one if links is None else links.union(one)

    # Pin bosses spanning across X in [-8, +8] at B? Striker clevis holds pin B.
    return links


def build_striker(stroke_s: float = 12.0) -> cq.Workplane:
    """
    Guided striker carriage.
    stroke_s = 12.0 mm -> cocked (face at Y = 66.0 mm, rear B at Y = 36.0 mm).
    stroke_s = 0.0 mm  -> fired/relaxed (face at Y = 78.0 mm, rear B at Y = 48.0 mm).
    """
    y_face = 78.0 - stroke_s
    y_flange = 44.0 - stroke_s
    y_clevis = 48.0 - stroke_s  # Wait: at cocked (12 mm), y_clevis = 36.0 mm!
    # Check exact y_B from rocker at psi=0.45 deg:
    # A_y = 17 + 28*sin(0.45) = 17.22, A_z = 20.00 -> dz = 1.00 -> dy = sqrt(21^2 - 1) = 20.98 -> B_y = 38.20!
    # Wait: let's match striker clevis B_y exactly to linkage B_y!
    # At psi_relaxed = 26 deg: A_y = 17 + 28*sin(26) = 29.27, A_z = 48 - 28*cos(26) = 22.83 -> dy = sqrt(21^2 - 1.83^2) = 20.92 -> B_y_relax = 50.19!
    # So at cocked (s = 12.0 mm), B_y_cock = 38.19 mm!
    y_clevis = 50.19 - stroke_s

    # Main guide bar (6x6 mm) from y_clevis - 3 to y_face - 3
    bar_len = (y_face - 3.0) - (y_clevis - 3.0)
    bar_mid_y = (y_face - 3.0 + y_clevis - 3.0) / 2.0
    bar = (
        cq.Workplane("XY")
        .workplane(offset=P.STRIKER_Z - 2.8)
        .center(0.0, bar_mid_y)
        .rect(6.0, bar_len)
        .extrude(5.6)
    )
    # Front impact paddle (24 wide x 10.5 tall x 3.5 thick)
    paddle = (
        cq.Workplane("XY")
        .workplane(offset=P.STRIKER_Z - 2.8)
        .center(0.0, y_face - 1.75)
        .rect(24.0, 3.5)
        .extrude(10.5)
        .edges("|Y")
        .fillet(1.0)
    )
    # Spring thrust collar flange at y_flange - 14.0 (wait: flange sits in front of spring at Y = 32..44 - s)
    # Note: spring occupies Y = 12.0 .. (44.0 - stroke_s). So collar sits at y_clevis - 6?
    # Wait: if y_clevis is at 38.19..50.19, spring flange at y_flange = 44 - s sits inside [32, 44]!
    # Move spring slightly rearward or place flange at y_clevis - 4 (34.2..46.2) with rear wall at Y = 12 -> spring 22..34 mm!
    flange_y = y_clevis - 4.0
    flange = (
        cq.Workplane("XY")
        .workplane(offset=P.BASE_Z_TOP + 0.4)
        .center(0.0, flange_y)
        .rect(14.0, 3.0)
        .extrude(9.0)
    )
    # Clevis pin at y_clevis spanning X in [-8.2, +8.2]
    pin = (
        cq.Workplane("YZ")
        .workplane(offset=-8.2)
        .center(y_clevis, P.STRIKER_Z)
        .circle(1.8)
        .extrude(16.4)
    )
    return bar.union(paddle).union(flange).union(pin)


def build_kicker_bulkhead() -> cq.Workplane:
    """
    Fixed printed frame bolted to base_plate (Z = 18.0 mm):
      - Rear spring wall at Y = 11.0..14.0 mm
      - Front linear guide tunnel at Y = 52.0..61.0 mm
      - Side rocker towers at X = +/-10.0 mm up to Z = 53.0 mm
      - KW11 microswitch bracket on -X side near cam (-2.0, 33.5)
    """
    # Rear spring wall
    rear_wall = (
        cq.Workplane("XY")
        .workplane(offset=P.BASE_Z_TOP)
        .center(0.0, 12.0)
        .rect(22.0, 4.0)
        .extrude(12.0)
    )
    # Front linear guide block with 6.6 x 6.2 mm tunnel centered at Z = 21.0
    guide_outer = (
        cq.Workplane("XY")
        .workplane(offset=P.BASE_Z_TOP)
        .center(0.0, 56.5)
        .rect(22.0, 9.0)
        .extrude(12.0)
    )
    guide_hole = (
        cq.Workplane("XY")
        .workplane(offset=P.STRIKER_Z - 3.1)
        .center(0.0, 56.5)
        .rect(6.6, 11.0)
        .extrude(6.2)
    )
    front_guide = guide_outer.cut(guide_hole)

    # Twin side rail plates (X = +/-10.0 mm, thickness 3.0 mm)
    oy, oz = P.ROCKER_PIVOT_YZ
    rails = None
    for sx in (-10.0, 10.0):
        rail = (
            cq.Workplane("XY")
            .workplane(offset=P.BASE_Z_TOP)
            .center(sx, 34.0)
            .rect(2.6, 48.0)
            .extrude(12.0)
        )
        # Tower rising up to rocker pivot O_R = (17.0, 48.0)
        tower = (
            cq.Workplane("XY")
            .workplane(offset=P.BASE_Z_TOP)
            .center(sx, oy)
            .rect(2.6, 12.0)
            .extrude(oz + 4.5 - P.BASE_Z_TOP)
        )
        side = rail.union(tower)
        rails = side if rails is None else rails.union(side)

    # KW11 microswitch bracket on -X side near (-2.0, 33.5)
    sw_shelf = (
        cq.Workplane("XY")
        .workplane(offset=P.BASE_Z_TOP)
        .center(-9.5, -2.0)
        .rect(7.0, 16.0)
        .extrude(15.0)
    )

    bulkhead = rear_wall.union(front_guide).union(rails).union(sw_shelf)

    # Rocker pivot M3 bore through both towers
    pivot_hole = (
        cq.Workplane("YZ")
        .workplane(offset=-13.0)
        .center(oy, oz)
        .circle(1.6)
        .extrude(26.0)
    )
    return bulkhead.cut(pivot_hole)
