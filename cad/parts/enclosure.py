"""
Outer Protective Shell, Carry Handle, and White Top Marker Disc:
  - build_shell()    : Ø170 mm rounded protective shell (no sharp edges), wheel & ball cutouts, roof
  - build_handle()   : Twin uprights + crossbar giving 55 mm hand clearance (>= 50 mm)
  - build_top_disc() : Ø50 mm x 3 mm horizontal white top disc (>= 40 mm)
"""

import cadquery as cq
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import params as P


def build_shell() -> cq.Workplane:
    """
    Cylindrical outer protective skirt + top cover (Z = 15..148 mm).
    Matte charcoal/black PETG/PLA (zero orange/yellow/blue visible).
    """
    # Outer skirt cylinder Z = 15..148 mm
    outer = (
        cq.Workplane("XY")
        .workplane(offset=P.SHELL_Z_BOT)
        .circle(P.SHELL_OUTER_R)
        .extrude(P.BODY_TOP_Z - P.SHELL_Z_BOT)
    )
    # Hollow interior up to Z = 145 mm (3 mm top roof)
    inner = (
        cq.Workplane("XY")
        .workplane(offset=P.SHELL_Z_BOT - 1.0)
        .circle(P.SHELL_INNER_R)
        .extrude((P.BODY_TOP_Z - 3.0) - P.SHELL_Z_BOT + 1.0)
    )
    shell = outer.cut(inner)

    # Round top outer edge (no sharp edges)
    shell = shell.edges(">Z").fillet(2.0)

    # 3 wheel arch cutouts (Z = 15..52 mm)
    for ang in P.WHEEL_ANGLES_DEG:
        cx, cy = P.polar_xy(ang, P.SHELL_OUTER_R - 2.0)
        w_cut = (
            cq.Workplane("XY")
            .workplane(offset=P.SHELL_Z_BOT - 1.0)
            .rect(52.0, 20.0)
            .extrude(38.0)
            .rotate((0, 0, 0), (0, 0, 1), -ang)
            .translate((cx, cy, 0))
        )
        shell = shell.cut(w_cut)

    # Front ball pocket cutout & flared guide walls (13 mm capture depth <= 15 mm)
    pocket_cut = (
        cq.Workplane("XY")
        .workplane(offset=P.SHELL_Z_BOT - 1.0)
        .polyline([
            (-P.POCKET_INNER_HALF_W, P.POCKET_Y_BACK),
            (P.POCKET_INNER_HALF_W, P.POCKET_Y_BACK),
            (P.POCKET_HORN_X, P.SHELL_OUTER_R + 3.0),
            (-P.POCKET_HORN_X, P.SHELL_OUTER_R + 3.0),
        ])
        .close()
        .extrude(40.0)
    )
    shell = shell.cut(pocket_cut)

    # Add solid flared pocket side walls & back bumper shield (Z = 15..53 mm)
    left_cheek = (
        cq.Workplane("XY")
        .workplane(offset=P.SHELL_Z_BOT)
        .polyline([
            (-P.POCKET_INNER_HALF_W - 2.5, P.POCKET_Y_BACK - 2.0),
            (-P.POCKET_INNER_HALF_W, P.POCKET_Y_BACK),
            (-P.POCKET_HORN_X, P.POCKET_Y_TIP),
            (-P.POCKET_HORN_X - 2.5, P.POCKET_Y_TIP),
        ])
        .close()
        .extrude(36.0)
    )
    right_cheek = (
        cq.Workplane("XY")
        .workplane(offset=P.SHELL_Z_BOT)
        .polyline([
            (P.POCKET_INNER_HALF_W, P.POCKET_Y_BACK),
            (P.POCKET_INNER_HALF_W + 2.5, P.POCKET_Y_BACK - 2.0),
            (P.POCKET_HORN_X + 2.5, P.POCKET_Y_TIP),
            (P.POCKET_HORN_X, P.POCKET_Y_TIP),
        ])
        .close()
        .extrude(36.0)
    )
    shell = shell.union(left_cheek).union(right_cheek)

    # Front OpenMV camera viewport window (X = -18..+18, Y > 65, Z = 114..142)
    cam_win = (
        cq.Workplane("XY")
        .workplane(offset=114.0)
        .center(0.0, 80.0)
        .rect(36.0, 22.0)
        .extrude(28.0)
    )
    shell = shell.cut(cam_win)

    # Rear-right emergency power switch access slot (145 deg, Z = 58..72 mm)
    sw_x, sw_y = P.polar_xy(145.0, P.SHELL_OUTER_R)
    sw_cut = (
        cq.Workplane("XY")
        .workplane(offset=58.0)
        .rect(16.0, 14.0)
        .extrude(14.0)
        .rotate((0, 0, 0), (0, 0, 1), -145.0)
        .translate((sw_x, sw_y, 0))
    )
    shell = shell.cut(sw_cut)

    # Rear-left USB flashing access slot (-135 deg, Z = 84..96 mm)
    usb_x, usb_y = P.polar_xy(-135.0, P.SHELL_OUTER_R)
    usb_cut = (
        cq.Workplane("XY")
        .workplane(offset=84.0)
        .rect(18.0, 14.0)
        .extrude(12.0)
        .rotate((0, 0, 0), (0, 0, 1), 135.0)
        .translate((usb_x, usb_y, 0))
    )
    shell = shell.cut(usb_cut)

    # Top roof access hole for BOOT start button (-32, -32, Z=144..149)
    boot_hole = (
        cq.Workplane("XY")
        .workplane(offset=P.BODY_TOP_Z - 4.0)
        .center(-32.0, -32.0)
        .circle(6.0)
        .extrude(6.0)
    )
    shell = shell.cut(boot_hole)

    # Internal camera shelf bridge at Z = 110..113 mm spanning Y = 18..56 mm
    cam_shelf = (
        cq.Workplane("XY")
        .workplane(offset=P.TOP_DECK_Z_BOT - 3.0)
        .center(0.0, 36.0)
        .rect(60.0, 34.0)
        .extrude(3.0)
    )
    # Intersect shelf with inner shell cylinder so it stays cleanly inside
    inner_cyl = (
        cq.Workplane("XY")
        .workplane(offset=P.TOP_DECK_Z_BOT - 3.5)
        .circle(P.SHELL_INNER_R + 0.5)
        .extrude(4.0)
    )
    shell = shell.union(cam_shelf.intersect(inner_cyl))

    return shell


def build_top_disc() -> cq.Workplane:
    """Horizontal white marker disc >= 40 mm diameter (50 mm x 3 mm) at Z = 148..151 mm."""
    cx, cy, cz = P.TOP_DISC_CENTER
    return (
        cq.Workplane("XY")
        .workplane(offset=cz)
        .center(cx, cy)
        .circle(P.TOP_DISC_DIAM / 2.0)
        .extrude(P.TOP_DISC_THICK)
        .edges(">Z")
        .fillet(0.6)
    )


def build_handle() -> cq.Workplane:
    """
    Carry handle mounted on top shell at X = +/-50 mm, Y = -12 mm.
    Provides 55.0 mm vertical hand clearance above top_disc (Z = 151 -> 206 mm).
    No sharp edges; rounded grip bar.
    """
    z_base = P.BODY_TOP_Z
    z_top = P.HANDLE_GRIP_Z_BOT + P.HANDLE_GRIP_THICK
    pillar_h = z_top - z_base

    left_leg = (
        cq.Workplane("XY")
        .workplane(offset=z_base)
        .center(-P.HANDLE_PILLAR_X, P.HANDLE_PILLAR_Y)
        .rect(P.HANDLE_PILLAR_W, P.HANDLE_PILLAR_D)
        .extrude(pillar_h)
    )
    right_leg = (
        cq.Workplane("XY")
        .workplane(offset=z_base)
        .center(P.HANDLE_PILLAR_X, P.HANDLE_PILLAR_Y)
        .rect(P.HANDLE_PILLAR_W, P.HANDLE_PILLAR_D)
        .extrude(pillar_h)
    )
    crossbar = (
        cq.Workplane("XY")
        .workplane(offset=P.HANDLE_GRIP_Z_BOT)
        .center(0.0, P.HANDLE_PILLAR_Y)
        .rect(2 * P.HANDLE_PILLAR_X + P.HANDLE_PILLAR_W, P.HANDLE_PILLAR_D)
        .extrude(P.HANDLE_GRIP_THICK)
    )
    handle = left_leg.union(right_leg).union(crossbar)
    # Soften external edges
    handle = handle.edges(">Z or <Z").fillet(2.0)
    return handle
