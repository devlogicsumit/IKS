"""
Full Assembly Builder & STEP/STL Exporter for Sutradhara-Bot
Exports STEP and STL per printable part plus full_assembly.step / .stl.
"""

from pathlib import Path
import sys
import cadquery as cq

CAD_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(CAD_DIR))

import params as P
from parts.chassis import build_base_plate, build_battery_bay, build_electronics_deck
from parts.mounts import build_drive_motor_mount, build_kicker_motor_mount, build_camera_mount
from parts.kicker import (
    build_snail_cam,
    build_rocker_arm,
    build_coupler_link,
    build_striker,
    build_kicker_bulkhead,
)
from parts.enclosure import build_shell, build_handle, build_top_disc
from parts.hardware_ref import (
    build_omni_wheels_and_motors,
    build_pillars,
    build_lipo_and_pcbs,
)

STEP_DIR = CAD_DIR / "step"
STL_DIR = CAD_DIR / "stl"
STEP_DIR.mkdir(parents=True, exist_ok=True)
STL_DIR.mkdir(parents=True, exist_ok=True)


def build_all_parts() -> dict[str, cq.Workplane]:
    parts = {
        "base_plate": build_base_plate(),
        "drive_motor_mount_m1": build_drive_motor_mount(P.WHEEL_ANGLES_DEG[0]),
        "drive_motor_mount_m2": build_drive_motor_mount(P.WHEEL_ANGLES_DEG[1]),
        "drive_motor_mount_m3": build_drive_motor_mount(P.WHEEL_ANGLES_DEG[2]),
        "kicker_motor_mount": build_kicker_motor_mount(),
        "snail_cam": build_snail_cam(),
        "rocker_arm": build_rocker_arm(psi_deg=0.45),
        "coupler_link": build_coupler_link(psi_deg=0.45),
        "striker": build_striker(stroke_s=12.0),
        "kicker_bulkhead": build_kicker_bulkhead(),
        "battery_bay": build_battery_bay(),
        "electronics_deck": build_electronics_deck(),
        "camera_mount": build_camera_mount(),
        "shell": build_shell(),
        "handle": build_handle(),
        "top_disc": build_top_disc(),
    }
    return parts


def build_assembly_object(include_hardware: bool = True) -> cq.Assembly:
    parts = build_all_parts()
    assy = cq.Assembly(name="Sutradhara_Bot")

    colors = {
        "base_plate": cq.Color(0.20, 0.22, 0.24, 1.0),
        "drive_motor_mount_m1": cq.Color(0.32, 0.34, 0.36, 1.0),
        "drive_motor_mount_m2": cq.Color(0.32, 0.34, 0.36, 1.0),
        "drive_motor_mount_m3": cq.Color(0.32, 0.34, 0.36, 1.0),
        "kicker_motor_mount": cq.Color(0.32, 0.34, 0.36, 1.0),
        "snail_cam": cq.Color(0.75, 0.75, 0.78, 1.0),
        "rocker_arm": cq.Color(0.60, 0.62, 0.65, 1.0),
        "coupler_link": cq.Color(0.68, 0.70, 0.72, 1.0),
        "striker": cq.Color(0.82, 0.82, 0.85, 1.0),
        "kicker_bulkhead": cq.Color(0.28, 0.30, 0.32, 1.0),
        "battery_bay": cq.Color(0.22, 0.24, 0.26, 1.0),
        "electronics_deck": cq.Color(0.22, 0.24, 0.26, 1.0),
        "camera_mount": cq.Color(0.25, 0.27, 0.30, 1.0),
        "shell": cq.Color(0.14, 0.15, 0.17, 1.0),
        "handle": cq.Color(0.18, 0.19, 0.21, 1.0),
        "top_disc": cq.Color(0.96, 0.96, 0.96, 1.0),
    }

    for name, wp in parts.items():
        assy.add(wp, name=name, color=colors[name])

    if include_hardware:
        wheels, motors = build_omni_wheels_and_motors()
        pillars = build_pillars()
        pcbs = build_lipo_and_pcbs()
        assy.add(wheels, name="hw_omni_wheels", color=cq.Color(0.10, 0.10, 0.10, 1.0))
        assy.add(motors, name="hw_n20_motors", color=cq.Color(0.70, 0.72, 0.74, 1.0))
        assy.add(pillars, name="hw_m3_pillars", color=cq.Color(0.80, 0.72, 0.40, 1.0))
        assy.add(pcbs, name="hw_pcbs_battery", color=cq.Color(0.15, 0.35, 0.20, 1.0))

    return assy


def export_all():
    parts = build_all_parts()
    # Export each printable part
    for name, wp in parts.items():
        step_path = STEP_DIR / f"{name}.step"
        stl_path = STL_DIR / f"{name}.stl"
        cq.exporters.export(wp, str(step_path))
        cq.exporters.export(wp, str(stl_path), angularTolerance=0.1, tolerance=0.05)
        print(f"Exported {name:22s} -> STEP & STL")

    # Export printable drive_motor_mount single prototype too
    cq.exporters.export(build_drive_motor_mount(0.0), str(STEP_DIR / "motor_mount.step"))
    cq.exporters.export(build_drive_motor_mount(0.0), str(STL_DIR / "motor_mount.stl"), angularTolerance=0.1, tolerance=0.05)

    # Export full assembly STEP & STL (compound of printable + hardware)
    assy = build_assembly_object(include_hardware=True)
    assy.save(str(STEP_DIR / "full_assembly.step"))
    comp = assy.toCompound()
    cq.exporters.export(comp, str(STL_DIR / "full_assembly.stl"), angularTolerance=0.15, tolerance=0.08)
    print("Exported full_assembly -> STEP & STL")


if __name__ == "__main__":
    export_all()
