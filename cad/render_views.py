"""
3D CAD Render & Kicker Animation Generator for Sutradhara-Bot
Produces:
  - /cad/renders/top.png
  - /cad/renders/front.png
  - /cad/renders/side.png
  - /cad/renders/isometric.png
  - /cad/renders/exploded.png
  - /cad/renders/kicker_animation.gif
"""

from pathlib import Path
import sys
import math
import numpy as np
import cadquery as cq
import trimesh
from PIL import Image
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
from scipy.optimize import brentq

CAD_DIR = Path(__file__).resolve().parent
RENDERS_DIR = CAD_DIR / "renders"
RENDERS_DIR.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(CAD_DIR))

import params as P
from assembly import build_all_parts
from parts.kicker import build_snail_cam, build_rocker_arm, build_coupler_link, build_striker, build_kicker_bulkhead
from parts.hardware_ref import build_omni_wheels_and_motors, build_pillars, build_lipo_and_pcbs, build_golf_ball


PART_COLORS = {
    "base_plate": (0.25, 0.28, 0.31, 1.0),
    "drive_motor_mount_m1": (0.38, 0.40, 0.44, 1.0),
    "drive_motor_mount_m2": (0.38, 0.40, 0.44, 1.0),
    "drive_motor_mount_m3": (0.38, 0.40, 0.44, 1.0),
    "kicker_motor_mount": (0.38, 0.40, 0.44, 1.0),
    "snail_cam": (0.82, 0.65, 0.25, 1.0),
    "rocker_arm": (0.70, 0.72, 0.76, 1.0),
    "coupler_link": (0.55, 0.68, 0.80, 1.0),
    "striker": (0.88, 0.88, 0.90, 1.0),
    "kicker_bulkhead": (0.34, 0.36, 0.40, 1.0),
    "battery_bay": (0.28, 0.30, 0.33, 1.0),
    "electronics_deck": (0.30, 0.33, 0.36, 1.0),
    "camera_mount": (0.32, 0.35, 0.38, 1.0),
    "shell": (0.18, 0.20, 0.22, 0.55),  # semi-translucent in isometric/exploded to see internals
    "handle": (0.22, 0.24, 0.26, 1.0),
    "top_disc": (0.95, 0.95, 0.95, 1.0),
    "hw_omni_wheels": (0.12, 0.12, 0.12, 1.0),
    "hw_n20_motors": (0.72, 0.74, 0.78, 1.0),
    "hw_m3_pillars": (0.82, 0.72, 0.38, 1.0),
    "hw_pcbs_battery": (0.16, 0.45, 0.26, 1.0),
    "golf_ball": (0.96, 0.46, 0.08, 1.0),
}


def cq_to_trimesh(wp: cq.Workplane, tol: float = 0.25) -> trimesh.Trimesh:
    verts, faces = wp.val().tessellate(tol)
    v_arr = np.array([[v.x, v.y, v.z] for v in verts], dtype=float)
    f_arr = np.array(faces, dtype=int)
    return trimesh.Trimesh(vertices=v_arr, faces=f_arr, process=False)


def render_meshes(
    mesh_items: list[tuple[str, trimesh.Trimesh, tuple[float, float, float, float]]],
    out_path: Path,
    title: str,
    elev: float,
    azim: float,
    ortho: bool = True,
    xlim=(-105, 105),
    ylim=(-105, 105),
    zlim=(-5, 225),
):
    fig = plt.figure(figsize=(8, 8), dpi=160)
    ax = fig.add_subplot(111, projection="3d")
    ax.set_proj_type("ortho" if ortho else "persp")

    light_dir = np.array([0.45, 0.55, 0.70])
    light_dir /= np.linalg.norm(light_dir)

    if ortho:
        # Global triangle collection sorted back-to-front by view depth for proper occlusion
        el = math.radians(elev)
        az = math.radians(azim)
        view_vec = np.array([math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)])
        all_tris = []
        all_cols = []
        for name, mesh, rgba in mesh_items:
            if len(mesh.faces) == 0:
                continue
            tris = mesh.vertices[mesh.faces]
            normals = mesh.face_normals
            intensity = np.clip(0.42 + 0.58 * np.clip(np.dot(normals, light_dir), -0.3, 1.0), 0.25, 1.0)
            base_rgb = np.array(rgba[:3])
            fc = np.zeros((len(tris), 4))
            fc[:, :3] = base_rgb[None, :] * intensity[:, None]
            fc[:, 3] = rgba[3]
            all_tris.append(tris)
            all_cols.append(fc)
        tris_cat = np.concatenate(all_tris, axis=0)
        cols_cat = np.concatenate(all_cols, axis=0)
        centroids = tris_cat.mean(axis=1)
        order = np.argsort(centroids @ view_vec)
        poly = Poly3DCollection(tris_cat, facecolors=cols_cat, edgecolors="none", linewidths=0.0, zsort="average")
        ax.add_collection3d(poly)
    else:
        for name, mesh, rgba in mesh_items:
            if len(mesh.faces) == 0:
                continue
            tris = mesh.vertices[mesh.faces]
            normals = mesh.face_normals
            intensity = np.clip(0.42 + 0.58 * np.clip(np.dot(normals, light_dir), -0.3, 1.0), 0.25, 1.0)
            base_rgb = np.array(rgba[:3])
            face_colors = np.zeros((len(tris), 4))
            face_colors[:, :3] = base_rgb[None, :] * intensity[:, None]
            face_colors[:, 3] = rgba[3]

            poly = Poly3DCollection(tris, facecolors=face_colors, edgecolors="none", linewidths=0.0)
            ax.add_collection3d(poly)

    ax.set_xlim(*xlim)
    ax.set_ylim(*ylim)
    ax.set_zlim(*zlim)
    # Equal aspect ratio in matplotlib 3D
    ax.set_box_aspect((xlim[1] - xlim[0], ylim[1] - ylim[0], zlim[1] - zlim[0]))
    ax.view_init(elev=elev, azim=azim)
    ax.set_xlabel("X (mm)")
    ax.set_ylabel("Y Forward (mm)")
    ax.set_zlabel("Z (mm)")
    ax.set_title(title, fontsize=13, fontweight="bold", pad=12)
    ax.set_facecolor("#f7f8fa")
    fig.patch.set_facecolor("#ffffff")
    plt.tight_layout()
    plt.savefig(out_path, dpi=160)
    plt.close(fig)
    print(f"Rendered {out_path.name}")


def build_scene_meshes(exploded: bool = False, opaque_shell: bool = True) -> list[tuple[str, trimesh.Trimesh, tuple]]:
    parts = build_all_parts()
    wheels, motors = build_omni_wheels_and_motors()
    pillars = build_pillars()
    pcbs = build_lipo_and_pcbs()
    ball = build_golf_ball()

    all_objs = dict(parts)
    all_objs["hw_omni_wheels"] = wheels
    all_objs["hw_n20_motors"] = motors
    all_objs["hw_m3_pillars"] = pillars
    all_objs["hw_pcbs_battery"] = pcbs
    all_objs["golf_ball"] = ball

    z_shifts = {
        "hw_omni_wheels": -25.0,
        "base_plate": 0.0,
        "drive_motor_mount_m1": 15.0,
        "drive_motor_mount_m2": 15.0,
        "drive_motor_mount_m3": 15.0,
        "kicker_motor_mount": 15.0,
        "hw_n20_motors": 15.0,
        "kicker_bulkhead": 35.0,
        "snail_cam": 42.0,
        "rocker_arm": 48.0,
        "coupler_link": 48.0,
        "striker": 42.0,
        "battery_bay": 85.0,
        "electronics_deck": 135.0,
        "hw_pcbs_battery": 115.0,
        "hw_m3_pillars": 0.0,
        "shell": 185.0,
        "camera_mount": 205.0,
        "top_disc": 250.0,
        "handle": 275.0,
        "golf_ball": 0.0,
    }

    items = []
    for name, wp in all_objs.items():
        if exploded and name == "hw_m3_pillars":
            # Keep pillars as subtle reference
            pass
        m = cq_to_trimesh(wp, tol=0.30)
        if exploded:
            m.apply_translation([0.0, 0.0, z_shifts.get(name, 0.0)])
        col = PART_COLORS[name]
        if name == "shell" and opaque_shell:
            col = (0.18, 0.20, 0.22, 1.0)
        items.append((name, m, col))
    return items


def render_kicker_animation():
    """Render 24-frame animated GIF of the full snail-cam kicker cycle & ball launch."""
    # Precompute fixed kicker bulkhead + base snippet + ball physics
    bulkhead_m = cq_to_trimesh(build_kicker_bulkhead(), tol=0.25)
    base_m = cq_to_trimesh(build_all_parts()["base_plate"], tol=0.35)

    O_R = np.array(P.ROCKER_PIVOT_YZ)
    E_Nmm = 0.5 * P.SPRING_K * (P.SPRING_TRAVEL ** 2)
    th_r = math.radians(P.THETA_RAMP)
    th_a = math.radians(P.THETA_ARMED_START)
    T0 = E_Nmm / (th_a - 0.5 * th_r)

    def striker_y(psi):
        A = O_R + P.ROCKER_L_OUT * np.array([math.sin(psi), -math.cos(psi)])
        dz = P.STRIKER_Z - A[1]
        dy = math.sqrt(P.COUPLER_LEN ** 2 - dz ** 2)
        return float(A[0] + dy)

    psi_relax = math.radians(26.0)
    yb_relax = striker_y(psi_relax)
    yb_cock = yb_relax - P.SPRING_TRAVEL
    psi_cock = brentq(lambda p: striker_y(p) - yb_cock, math.radians(-20.0), psi_relax)

    def lift_s(th_deg):
        if th_deg >= P.THETA_RELEASE:
            return 0.0
        if th_deg >= P.THETA_ARMED_START:
            return P.SPRING_TRAVEL
        th = math.radians(th_deg)
        if th_deg < P.THETA_RAMP:
            return math.sqrt(T0 / (P.SPRING_K * th_r)) * th
        return math.sqrt(2.0 * T0 * (th - 0.5 * th_r) / P.SPRING_K)

    # Sequence: 0..310 charging, then 315..355 release & ball launch
    frame_thetas = list(np.linspace(0, 305, 16)) + [315, 322, 330, 340, 350, 358]
    cam_base = build_snail_cam()
    cy, cz = P.CAM_CENTER_YZ

    frames = []
    for idx, th_deg in enumerate(frame_thetas):
        s_val = lift_s(float(th_deg))
        yb_t = yb_relax - s_val
        psi_v = brentq(lambda p: striker_y(p) - yb_t, psi_cock - 0.05, psi_relax + 0.05)
        psi_deg = math.degrees(psi_v)

        # Rotate snail cam around (0, cy, cz) about +X axis (CCW in Y-Z)
        cam_rot = cam_base.rotate((0.0, cy, cz), (1.0, cy, cz), float(th_deg))
        cam_m = cq_to_trimesh(cam_rot, tol=0.25)
        rocker_m = cq_to_trimesh(build_rocker_arm(psi_deg=psi_deg), tol=0.25)
        coupler_m = cq_to_trimesh(build_coupler_link(psi_deg=psi_deg), tol=0.25)
        striker_m = cq_to_trimesh(build_striker(stroke_s=s_val), tol=0.25)

        # Ball position: sits at pocket Y=66+21=87 until release (th_deg >= 315), then flies +Y
        if th_deg < 315.0:
            ball_y = P.POCKET_Y_BACK + P.BALL_RADIUS
        else:
            dt_rel = (th_deg - 315.0) / 45.0
            ball_y = P.POCKET_Y_BACK + P.BALL_RADIUS + 48.0 * dt_rel
        ball_wp = cq.Workplane("XY").workplane(offset=P.BALL_RADIUS).center(0.0, ball_y).sphere(P.BALL_RADIUS)
        ball_m = cq_to_trimesh(ball_wp, tol=0.35)

        items = [
            ("base_plate", base_m, (0.25, 0.28, 0.31, 0.25)),
            ("kicker_bulkhead", bulkhead_m, (0.35, 0.37, 0.40, 0.35)),
            ("snail_cam", cam_m, PART_COLORS["snail_cam"]),
            ("rocker_arm", rocker_m, PART_COLORS["rocker_arm"]),
            ("coupler_link", coupler_m, PART_COLORS["coupler_link"]),
            ("striker", striker_m, PART_COLORS["striker"]),
            ("golf_ball", ball_m, PART_COLORS["golf_ball"]),
        ]
        frame_path = RENDERS_DIR / f"_anim_frame_{idx:02d}.png"
        phase_txt = "CHARGING" if th_deg < 295 else ("ARMED (KW11 ON)" if th_deg < 315 else "FIRED!")
        render_meshes(
            items,
            frame_path,
            f"Yantra Kicker Cycle: theta={th_deg:.0f} deg | s={s_val:.1f} mm | {phase_txt}",
            elev=10,
            azim=-5,
            ortho=True,
            xlim=(-40, 40),
            ylim=(-35, 130),
            zlim=(8, 65),
        )
        frames.append(Image.open(frame_path).convert("RGB"))
        frame_path.unlink(missing_ok=True)

    gif_path = RENDERS_DIR / "kicker_animation.gif"
    frames[0].save(
        gif_path,
        save_all=True,
        append_images=frames[1:],
        duration=160,
        loop=0,
    )
    print(f"Saved {gif_path.name} ({len(frames)} frames)")


def main():
    # 1. Orthographic & Isometric Assembly Renders
    opaque_items = build_scene_meshes(exploded=False, opaque_shell=True)
    render_meshes(opaque_items, RENDERS_DIR / "top.png", "Sutradhara-Bot - Top View", elev=90, azim=-90, ortho=True)
    render_meshes(opaque_items, RENDERS_DIR / "front.png", "Sutradhara-Bot - Front View", elev=0, azim=90, ortho=True)
    render_meshes(opaque_items, RENDERS_DIR / "side.png", "Sutradhara-Bot - Side View", elev=0, azim=0, ortho=True)

    translucent_items = build_scene_meshes(exploded=False, opaque_shell=False)
    render_meshes(translucent_items, RENDERS_DIR / "isometric.png", "Sutradhara-Bot - Isometric View (Shell Translucent)", elev=25, azim=42, ortho=False)

    exploded_items = build_scene_meshes(exploded=True, opaque_shell=False)
    render_meshes(
        exploded_items,
        RENDERS_DIR / "exploded.png",
        "Sutradhara-Bot - Exploded Assembly View",
        elev=20,
        azim=45,
        ortho=False,
        xlim=(-115, 115),
        ylim=(-115, 115),
        zlim=(-35, 510),
    )

    # 2. Kicker cycle animation
    render_kicker_animation()


if __name__ == "__main__":
    main()
