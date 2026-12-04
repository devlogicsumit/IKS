"""
2D Multi-Robot Vyuha Simulation for Sutradhara-Bot
Demonstrates:
  - 3 Roles: Rakshaka (keeper), Yoddha (striker), Sutradhara (coordinator/wing)
  - 3 Formations: Garuda (wide attack), Kurma (compact defense), Chakra (rotating roles)
  - Hysteresis (spatial + temporal) preventing rapid role/formation oscillation
  - 2-Robot Fallback (when 1 peer drops offline)
  - Lost-Comm Failsafe (when all ESP-NOW peers time out)
"""

from pathlib import Path
import math
import numpy as np
from PIL import Image
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches

OUT_DIR = Path(__file__).resolve().parent / "outputs"
OUT_DIR.mkdir(parents=True, exist_ok=True)

FIELD_W = 182.0   # cm (-91 .. +91)
FIELD_L = 243.0   # cm (-121.5 .. +121.5)
ROBOT_R = 8.5     # cm (170 mm diameter)
BALL_R = 2.1      # cm (42 mm ball)

ROLE_NAMES = {0: "Rakshaka", 1: "Yoddha", 2: "Sutradhara"}
ROLE_COLORS = {0: "#1d4ed8", 1: "#dc2626", 2: "#15803d"}
FORM_NAMES = {0: "GARUDA (Attack)", 1: "KURMA (Defense)", 2: "CHAKRA (Rotating)"}

# Hysteresis constants matching firmware/src/vyuha.cpp
FORM_HYST_S = 1.2
FORM_ZONE_HYST_CM = 25.0
ROLE_HYST_S = 0.8
ROLE_DIST_HYST_CM = 20.0
CHAKRA_PERIOD_S = 3.5


class SimRobot:
    def __init__(self, rid: int, x: float, y: float):
        self.id = rid
        self.x = x
        self.y = y
        self.vx = 0.0
        self.vy = 0.0
        self.role = {1: 1, 2: 0, 3: 2}[rid]
        self.alive = True
        self.comms_ok = True
        self.trail = [(x, y)]


def arbitrate_formation(prev_form: int, ball_y: float, dt_since_switch: float) -> tuple[int, bool]:
    if dt_since_switch < FORM_HYST_S:
        return prev_form, False
    nxt = prev_form
    if prev_form == 1:  # KURMA
        if ball_y > -10.0 + FORM_ZONE_HYST_CM:
            nxt = 2
    elif prev_form == 0:  # GARUDA
        if ball_y < 25.0 - FORM_ZONE_HYST_CM:
            nxt = 2
    else:  # CHAKRA
        if ball_y > 25.0 + FORM_ZONE_HYST_CM:
            nxt = 0
        elif ball_y < -20.0 - FORM_ZONE_HYST_CM:
            nxt = 1
    return nxt, (nxt != prev_form)


def arbitrate_roles(robots: list[SimRobot], ball_xy: np.ndarray, formation: int, t: float, last_role_t: float) -> tuple[dict[int, int], bool]:
    active = [r for r in robots if r.alive]
    if not active:
        return {}, False

    # Lost comms failsafe: independent conservative decision
    if not active[0].comms_ok:
        out = {}
        for r in active:
            d = math.hypot(ball_xy[0] - r.x, ball_xy[1] - r.y)
            out[r.id] = 1 if (r.id == 1 or d < 60.0) else 0
        return out, False

    if t - last_role_t < ROLE_HYST_S:
        return {r.id: r.role for r in active}, False

    # Keeper = lowest Y
    keeper = min(active, key=lambda r: r.y)
    rem = [r for r in active if r.id != keeper.id]
    if not rem:
        return {keeper.id: 0}, False

    # Striker = closest remaining to ball with hysteresis + Chakra rotation bias
    def score(r: SimRobot) -> float:
        d = math.hypot(ball_xy[0] - r.x, ball_xy[1] - r.y)
        if r.role == 1:
            d -= ROLE_DIST_HYST_CM
        if formation == 2:
            phase_id = (int(t / CHAKRA_PERIOD_S) % 3) + 1
            if r.id == phase_id:
                d -= 26.0  # encourages smooth Chakra rotation
        return d

    striker = min(rem, key=score)
    new_roles = {keeper.id: 0, striker.id: 1}
    for r in rem:
        if r.id != striker.id:
            new_roles[r.id] = 2  # Sutradhara only assigned if >= 3 robots alive

    changed = any(new_roles[r.id] != r.role for r in active)
    return new_roles, changed


def compute_target(role: int, formation: int, bx: float, by: float) -> tuple[float, float]:
    if role == 0:  # Rakshaka
        tx = max(-28.0, min(28.0, bx * 0.55))
        ty = -82.0 if formation == 1 else -74.0
        return tx, ty
    if role == 1:  # Yoddha
        return bx, max(-95.0, by - 9.0)
    # Sutradhara
    if formation == 0:  # Garuda wide wing opposite ball
        wx = -46.0 if bx >= 0 else 46.0
        return wx, min(70.0, by + 12.0)
    if formation == 1:  # Kurma tight shield flank
        wx = -24.0 if bx >= 0 else 24.0
        return wx, -48.0
    # Chakra midfield orbit
    return -bx * 0.65, max(-38.0, by - 30.0)


def run_simulation():
    dt = 0.05
    T_total = 20.0
    steps = int(T_total / dt)

    robots = [
        SimRobot(1, 20.0, -30.0),
        SimRobot(2, -10.0, -78.0),
        SimRobot(3, -35.0, 15.0),
    ]
    ball = np.array([15.0, 0.0])
    ball_v = np.array([-8.0, 14.0])  # initially moving into attack half

    formation = 2  # Start Chakra
    last_form_t = 0.0
    last_role_t = 0.0

    # Logs for timeline & formation snapshots
    t_log = []
    form_log = []
    ball_y_log = []
    role_logs = {1: [], 2: [], 3: []}
    alive_log = []
    comms_log = []
    snapshots = {}
    anim_frames = []

    kick_cooldown = 0.0
    for step in range(steps):
        t = step * dt
        kick_cooldown = max(0.0, kick_cooldown - dt)

        # Scripted field events to exercise all transitions, fallback & failsafe:
        # 0-4s: Ball pushed forward into attack -> triggers GARUDA
        # 4-8s: Opponent clears ball cleanly back to midfield -> CHAKRA rotating roles
        # 8-12s: Ball pushed deep into own defense -> KURMA compact defense
        # 12-16s: Robot 3 battery/fault drops out -> 2-robot fallback (Rakshaka + Yoddha)
        # 16-20s: All ESP-NOW comms lost -> Safe independent fallback
        if abs(t - 4.0) < dt / 2:
            ball = np.array([-25.0, 5.0])
            ball_v = np.array([-12.0, -18.0])
            kick_cooldown = 0.8
        elif abs(t - 8.2) < dt / 2:
            ball = np.array([22.0, -60.0])
            ball_v = np.array([-10.0, -24.0])
            kick_cooldown = 0.8
        elif abs(t - 12.2) < dt / 2:
            robots[2].alive = False
            ball = np.array([-15.0, 15.0])
            ball_v = np.array([10.0, 32.0])
            kick_cooldown = 0.6
        elif abs(t - 16.0) < dt / 2:
            for r in robots:
                r.comms_ok = False

        # Ball physics with rolling friction + wall bounce
        ball += ball_v * dt
        ball_v *= 0.982
        if abs(ball[0]) > FIELD_W / 2 - BALL_R:
            ball[0] = np.sign(ball[0]) * (FIELD_W / 2 - BALL_R)
            ball_v[0] *= -0.75
        if abs(ball[1]) > FIELD_L / 2 - BALL_R:
            ball[1] = np.sign(ball[1]) * (FIELD_L / 2 - BALL_R)
            ball_v[1] *= -0.75

        # Update formation & roles
        if all(r.comms_ok for r in robots if r.alive):
            new_f, f_changed = arbitrate_formation(formation, float(ball[1]), t - last_form_t)
            if f_changed:
                formation = new_f
                last_form_t = t
        else:
            formation = 1  # Failsafe Kurma

        new_roles, r_changed = arbitrate_roles(robots, ball, formation, t, last_role_t)
        if r_changed:
            last_role_t = t
        for r in robots:
            if r.alive and r.id in new_roles:
                r.role = new_roles[r.id]

        # Move active robots toward their targets with simple collision avoidance
        for r in robots:
            if not r.alive:
                continue
            tx, ty = compute_target(r.role, formation, float(ball[0]), float(ball[1]))
            dx, dy = tx - r.x, ty - r.y
            dist = math.hypot(dx, dy)
            max_spd = 52.0  # cm/s (~0.52 m/s)
            if dist > 1.0:
                spd = min(max_spd, dist * 2.2)
                r.vx = spd * dx / dist
                r.vy = spd * dy / dist
            else:
                r.vx = r.vy = 0.0

            # Soft repulsion from teammates to prevent robot-robot collision
            for other in robots:
                if other.id == r.id or not other.alive:
                    continue
                ox, oy = r.x - other.x, r.y - other.y
                od = math.hypot(ox, oy)
                if 0.1 < od < 22.0:
                    push = (22.0 - od) * 3.0
                    r.vx += push * ox / od
                    r.vy += push * oy / od

            r.x = max(-FIELD_W / 2 + ROBOT_R, min(FIELD_W / 2 - ROBOT_R, r.x + r.vx * dt))
            r.y = max(-FIELD_L / 2 + ROBOT_R, min(FIELD_L / 2 - ROBOT_R, r.y + r.vy * dt))
            r.trail.append((r.x, r.y))

            # Kick ball if Yoddha reaches ball pocket
            if kick_cooldown <= 0.0 and r.role == 1 and math.hypot(ball[0] - r.x, ball[1] - r.y) < (ROBOT_R + BALL_R + 1.5):
                # Kick toward opponent goal (+Y) with 2.4 m/s (240 cm/s) damped in sim
                ang_goal = math.atan2(0.0 - ball[0], (FIELD_L / 2) - ball[1])
                ball_v = np.array([120.0 * math.sin(ang_goal), 120.0 * math.cos(ang_goal)])
                kick_cooldown = 0.65

        # Log
        t_log.append(t)
        form_log.append(formation)
        ball_y_log.append(float(ball[1]))
        alive_log.append(sum(1 for r in robots if r.alive))
        comms_log.append(1 if robots[0].comms_ok else 0)
        for r in robots:
            role_logs[r.id].append(r.role if r.alive else -1)

        # Capture key formation snapshots
        for key, target_t in [("garuda", 2.8), ("chakra", 6.5), ("kurma", 10.8), ("fallback_2bot", 14.2)]:
            if abs(t - target_t) < dt / 2 and key not in snapshots:
                snapshots[key] = (
                    formation,
                    ball.copy(),
                    [(r.id, r.x, r.y, r.role, r.alive, list(r.trail[-45:])) for r in robots],
                )

        # Save every 5th frame for GIF (~4 fps -> 80 frames)
        if step % 5 == 0:
            fig, ax = plt.subplots(figsize=(4.5, 5.8), dpi=100)
            draw_field(ax)
            status = "COMMS LOST FAILSAFE" if not robots[0].comms_ok else (
                "2-BOT FALLBACK" if alive_log[-1] == 2 else FORM_NAMES[formation]
            )
            ax.set_title(f"t={t:4.1f}s | {status}", fontsize=10, fontweight="bold")
            for r in robots:
                if not r.alive:
                    ax.plot(r.x, r.y, "kx", ms=8, mew=2)
                    continue
                col = ROLE_COLORS[r.role]
                ax.add_patch(patches.Circle((r.x, r.y), ROBOT_R, fc=col, alpha=0.85, ec="black"))
                ax.text(r.x, r.y, f"R{r.id}\n{ROLE_NAMES[r.role][:3]}", ha="center", va="center", color="white", fontsize=7, fontweight="bold")
            ax.add_patch(patches.Circle((ball[0], ball[1]), BALL_R * 1.6, fc="#ff7f0e", ec="black", zorder=5))
            plt.tight_layout()
            fp = OUT_DIR / f"_vyuha_f_{step:03d}.png"
            plt.savefig(fp, dpi=100)
            plt.close(fig)
            anim_frames.append(Image.open(fp).convert("RGB"))
            fp.unlink(missing_ok=True)

    # Save GIF
    anim_frames[0].save(OUT_DIR / "vyuha_match_sim.gif", save_all=True, append_images=anim_frames[1:], duration=120, loop=0)

    # Plot 1: Formation Snapshots (Garuda, Chakra, Kurma, 2-Bot Fallback)
    fig, axes = plt.subplots(1, 4, figsize=(15, 5.2))
    fig.suptitle("Sutradhara-Bot Vyuha Formations & 2-Robot Fallback (Field cm)", fontsize=13, fontweight="bold")
    titles = {
        "garuda": "Garuda (Attack, Wide Wings)",
        "chakra": "Chakra (Rotating Roles)",
        "kurma": "Kurma (Compact Defense)",
        "fallback_2bot": "2-Robot Fallback (R3 Offline)",
    }
    for ax, key in zip(axes, ["garuda", "chakra", "kurma", "fallback_2bot"]):
        draw_field(ax)
        _, b_pt, r_list = snapshots[key]
        for rid, rx, ry, rrole, ralive, trail in r_list:
            if not ralive:
                ax.plot(rx, ry, "kx", ms=9, mew=2, label=f"R{rid} Offline")
                continue
            tr = np.array(trail)
            col = ROLE_COLORS[rrole]
            ax.plot(tr[:, 0], tr[:, 1], color=col, lw=1.4, alpha=0.6)
            ax.add_patch(patches.Circle((rx, ry), ROBOT_R, fc=col, alpha=0.85, ec="black"))
            ax.text(rx, ry, f"R{rid}\n{ROLE_NAMES[rrole][:3]}", ha="center", va="center", color="white", fontsize=7, fontweight="bold")
        ax.add_patch(patches.Circle((b_pt[0], b_pt[1]), BALL_R * 1.8, fc="#ff7f0e", ec="black", zorder=5))
        ax.set_title(titles[key], fontsize=10, fontweight="bold")
    plt.tight_layout()
    plt.savefig(OUT_DIR / "vyuha_formations_trajectories.png", dpi=170)
    plt.close(fig)

    # Plot 2: State Machine Timeline (Formation, Roles, Ball Y, Hysteresis)
    fig, (ax1, ax2, ax3) = plt.subplots(3, 1, figsize=(11, 7.5), sharex=True)
    fig.suptitle("Vyuha State Machine, Hysteresis & Failsafe Timeline", fontsize=13, fontweight="bold")

    ax1.plot(t_log, ball_y_log, color="#ff7f0e", lw=2.0, label="Ball Y (cm)")
    ax1.axhline(25 + FORM_ZONE_HYST_CM, color="#dc2626", ls=":", label="Garuda entry (+50 cm)")
    ax1.axhline(-20 - FORM_ZONE_HYST_CM, color="#1d4ed8", ls=":", label="Kurma entry (-45 cm)")
    ax1.axvline(12.0, color="purple", ls="--", lw=1.3, label="R3 drops (2-Bot Fallback)")
    ax1.axvline(16.0, color="black", ls="--", lw=1.3, label="ESP-NOW Lost (Failsafe)")
    ax1.set_ylabel("Ball Y (cm)")
    ax1.legend(loc="upper right", fontsize=8, ncol=2)
    ax1.grid(True, alpha=0.3)

    ax2.step(t_log, form_log, where="post", lw=2.2, color="#0f172a")
    ax2.set_yticks([0, 1, 2])
    ax2.set_yticklabels(["Garuda", "Kurma", "Chakra"])
    ax2.set_ylabel("Formation")
    ax2.axvline(12.0, color="purple", ls="--", lw=1.3)
    ax2.axvline(16.0, color="black", ls="--", lw=1.3)
    ax2.grid(True, alpha=0.3)

    for rid, col in [(1, "#dc2626"), (2, "#1d4ed8"), (3, "#15803d")]:
        ax3.step(t_log, role_logs[rid], where="post", lw=1.8, color=col, label=f"Robot {rid}")
    ax3.set_yticks([-1, 0, 1, 2])
    ax3.set_yticklabels(["Offline", "Rakshaka", "Yoddha", "Sutradhara"])
    ax3.set_xlabel("Time (s)")
    ax3.set_ylabel("Assigned Role")
    ax3.axvline(12.0, color="purple", ls="--", lw=1.3)
    ax3.axvline(16.0, color="black", ls="--", lw=1.3)
    ax3.legend(loc="lower left", fontsize=8)
    ax3.grid(True, alpha=0.3)

    plt.tight_layout()
    plt.savefig(OUT_DIR / "vyuha_state_timeline.png", dpi=170)
    plt.close(fig)
    print("Saved vyuha_formations_trajectories.png, vyuha_state_timeline.png, vyuha_match_sim.gif")


def draw_field(ax):
    ax.add_patch(patches.Rectangle((-FIELD_W / 2, -FIELD_L / 2), FIELD_W, FIELD_L, fc="#1b5e20", ec="white", lw=2))
    ax.axhline(0, color="white", lw=1.0, alpha=0.7)
    ax.add_patch(patches.Circle((0, 0), 25.0, fill=False, ec="white", lw=1.0, alpha=0.7))
    # Own goal (bottom, yellow/blue excluded in hardware only; neutral white markings)
    ax.add_patch(patches.Rectangle((-30, -FIELD_L / 2 - 5), 60, 5, fc="#cccccc", ec="white"))
    ax.add_patch(patches.Rectangle((-30, FIELD_L / 2), 60, 5, fc="#cccccc", ec="white"))
    ax.set_xlim(-FIELD_W / 2 - 6, FIELD_W / 2 + 6)
    ax.set_ylim(-FIELD_L / 2 - 10, FIELD_L / 2 + 10)
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])


if __name__ == "__main__":
    run_simulation()
