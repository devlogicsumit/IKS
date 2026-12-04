# Sutradhara-Bot (`devlogicsumit/IKS`)

Interactive Digital Twin, Parametric CAD, Audited Electronics, PlatformIO Firmware, and Multi-Robot *Vyūha* Simulation of **Sutradhara-Bot** — a mini autonomous RoboCupJunior Soccer robot inspired by King Bhoja's *Samarāṅgaṇasūtradhāra* Chapter 31 (*Yantravidhāna*).

> **Interactive Simulation Website:** Open [`index.html`](./index.html) via a local HTTP server or GitHub Pages (`https://devlogicsumit.github.io/IKS/` once Pages is enabled on `main` / root).

---

## Verified Highlights

| Metric | Rule / Target | Achieved Result | Source |
| :--- | :--- | :--- | :--- |
| **Outer Envelope** | `<= 175.0 mm` dia, `< 175.0 mm` H | `170.88 mm` dia &times; `151.00 mm` H | `cad/verify_cad.py` |
| **Ball Capture Zone** | `<= 15.0 mm` (`42 mm` golf ball) | `13.00 mm` pocket depth | `cad/verify_cad.py` |
| **Handle & Top Disc** | Handle `>= 50 mm`, Disc `>= 40 mm` | `54.99 mm` handle, `50.02 mm` white disc | `cad/verify_cad.py` |
| **Part Interference** | `0` unintended overlaps | `0.000 mm³` across 18 pairs (`16` parts `<= 220×220 mm`) | `cad/verify_cad.py` |
| **Kicker Yantra** | `~0.23 J`, `>= 2.0 m/s`, `>= 2.0×` torque | `0.2304 J`, `2.48 m/s` est., `60.97 N·mm` peak (`2.09×–3.86×` margin) | `sim/kicker_kinematics.py` |
| **Firmware Build** | Zero errors | Clean `pio run` (`RAM 13.7%`, `Flash 59.5%`) | `firmware/` |
| **BOM Cost (1 Bot)** | Low cost in INR | `₹13,149` (`₹6,349` excl. OpenMV) | `docs/bom_inr.csv` |

---

## Repository Structure

- [`index.html`](./index.html), [`web/`](./web/) — Client-side interactive simulation showcase (Kicker Digital Twin, 3-wheel 60°/180°/300° omni kinematics, *Vyūha* 2D match simulator, and Three.js STL assembly explorer)
- [`cad/`](./cad/) — Parametric CadQuery scripts (`cad/params.py`, `cad/parts/`), `.step` & `.stl` models, orthographic/isometric/exploded renders, and `kicker_animation.gif`
- [`electronics/`](./electronics/) — Audited pin-labelled wiring schematic (`schematic.svg`, `schematic.pdf`), `netlist.csv`, and `current_budget.csv`
- [`firmware/`](./firmware/) — PlatformIO ESP32-WROOM-32 project (`pins.h`, `kinematics.cpp`, PID motors, kicker state machine, battery monitor, ESP-NOW *Vyūha*) + OpenMV H7 tracker
- [`sim/`](./sim/) — Python verification & simulation scripts (`kicker_kinematics.py`, `vyuha_sim.py`, `layout_check.py`, `wiring_audit.py`) and plots/GIFs in `sim/outputs/`
- [`docs/`](./docs/) — [Design Report](./docs/design_report.md), [IKS Chapter](./docs/iks_chapter.md), [Assembly & Test Guide](./docs/assembly_and_test_guide.md), and [BOM (INR)](./docs/bom_inr.csv)

---

## Run Locally

Because the Three.js 3D STL viewer fetches `./cad/stl/*.stl` over HTTP, launch any static server from the repository root:

```bash
python -m http.server 8000
```

Then open `http://localhost:8000/` in your browser.
