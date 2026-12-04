# Sutradhara-Bot — Engineering Design Report

## 1. Executive Summary

**Sutradhara-Bot** is an open, 3D-printable (`220 × 220 mm` bed), beginner-friendly autonomous mini soccer robot built around an `ESP32-WROOM-32` controller, 3-wheel holonomic omni drive (`60° / 180° / 300°`), a constant-torque snail-cam *yantra* spring kicker, `OpenMV` optical tracking, `MPU6050` yaw stabilization, and `ESP-NOW` *Vyūha* multi-robot coordination.

| Metric | Rule / Target | Achieved Design Value | Verification Basis |
| :--- | :--- | :--- | :--- |
| **Outer Diameter** | `<= 175.0 mm` (`<= 180 mm` RCJ Vision) | **`170.88 mm`** (shell `170.0 mm`) | CAD B-Rep bounding cylinder (`verify_cad.py`) |
| **Body Height (excl. handle)** | `< 175.0 mm` | **`151.00 mm`** | CAD Z-bounds (`verify_cad.py`) |
| **Ball Capture Zone Depth** | `<= 15.0 mm` (`42 mm` golf ball) | **`13.00 mm`** | Pocket geometry (`Y = 66..79 mm`) |
| **Handle Hand Clearance** | `>= 50.0 mm` | **`54.99 mm`** | CAD roof-to-grip gap (`Z = 151..206 mm`) |
| **White Top Disc Diameter** | `>= 40.0 mm` | **`50.02 mm`** | Unobstructed horizontal disc at `(0, -32, 148)` |
| **Estimated Total Mass** | Light / agile | **`470.6 g`** (`202.6 g` PETG + `268.0 g` HW) | CAD solid volumes + catalog weights |
| **Kicker Spring Energy** | `~0.23 J` (`3.2 N/mm`, `12 mm`) | **`0.2304 J`** (`38.4 N` peak) | Analytical kinematics (`kicker_kinematics.py`) |
| **Estimated Ball Launch Speed** | `>= 2.0 m/s` | **`2.48 m/s`** | Elastic collision model (`e = 0.72`, `12%` loss) |
| **Cam Torque Safety Margin** | `>= 2.0×` vs `150:1` N20 stall | **`2.09×`–`3.86×`** (`61.0 N·mm` peak) | Constant-torque cam synthesis (`kicker_kinematics.py`) |
| **Part Interference** | `0` unintended overlaps | **`0.000 mm³`** across 18 checked pairs | CadQuery B-Rep boolean intersection |
| **BOM Cost (1 Robot)** | Low cost in INR | **`₹13,149`** (`₹6,349` excl. OpenMV) | Indian vendor pricing (`bom_inr.csv`) |

---

## 2. Mechanical & CAD Architecture (`/cad`)

- **Coordinate System**: Origin `(0, 0, 0)` on field floor; `+Y` forward (`0°` kicker/ball axis); `+X` right; `+Z` upward.
- **3-Wheel Omni Geometry**: Three `48 mm` double-row omni wheels driven by `N20 6V 300 rpm` encoder motors are positioned radially at `60°`, `180°`, and `300°` at `R_wheel = 69.0 mm` (outer edge `82.0 mm`, safely inside `85.0 mm` shell). This leaves a wide `120°` open front bay (`300°` to `60°`) for the linear kicker and `13 mm` concave front ball pocket.
- **Vertical Stack**:
  1. `Z = 15–18 mm`: `base_plate` (`15 mm` ground clearance, 3 wheel cutouts, front pocket notch)
  2. `Z = 18–53 mm`: `3× drive_motor_mount`, `kicker_motor_mount`, `kicker_bulkhead`, `snail_cam`, `rocker_arm`, `coupler_link`, `striker`
  3. `Z = 55–77 mm`: `battery_bay` (central `2S LiPo` tray + rear-right `SW1` emergency toggle switch & `5 A` fuse tab)
  4. `Z = 80–109 mm`: `electronics_deck` (`MPU6050` centered at `(0, 0)`, `ESP32`, `2× TB6612FNG`, `5 V 3 A` buck)
  5. `Z = 113–151 mm`: `shell` (`Ø170 mm` matte charcoal/black PETG, filleted edges, no visible orange/yellow/blue), `camera_mount` (`25°` downward tilt), and `top_disc` (`Ø50 mm` matte white)
  6. `Z = 148–216 mm`: `handle` (`X = ±50 mm, Y = +8 mm`, `54.99 mm` clear grip height)
- **Deliverables**: Parametric CadQuery source in `cad/params.py` and `cad/parts/`, STEP & STL files for all 16 printable parts + `full_assembly` in `cad/step/` and `cad/stl/`, orthographic/isometric/exploded PNGs + `kicker_animation.gif` in `cad/renders/`.

---

## 3. Yantra Kicker Mechanism (`/sim/kicker_kinematics.py`)

- **Kinematics**: Constant-torque snail cam (`O_C = (-2.0, 33.5)`, `r = 6.45..14.51 mm`) drives a central `Ø5 mm` follower on the spring-loaded rocker (`O_R = (17.0, 48.0)`), whose lower fork drives twin coupler links (`21.0 mm`) pulling back the linear guided striker (`Z = 21.0 mm`, `12.0 mm` stroke) against a coaxial `3.2 N/mm` compression spring.
- **Constant-Torque Synthesis**: By shaping cam lift over `[0°, 45°]` (smooth linear-torque ramp) and `[45°, 295°]` (`s ∝ √θ` constant-torque plateau), peak charging torque is capped at **`60.97 N·mm` (`0.622 kg·cm`)** — nearly half that of an Archimedes spiral — ensuring `2.09×` margin even against conservative `150:1 MP` (`127.5 N·mm`) N20 motors and `3.22×–3.86×` on `HPCB/HP` variants.
- **Dead-Point & Pressure-Angle Verification**: Max cam pressure angle is `22.03°` (`< 30°` ceiling); minimum coupler transmission angle is `84.99°` (zero dead points). A `20°` zero-slope armed dwell (`295°–315°`) engages `KW11` (`GPIO17`) with zero backdrive torque (`0 mA` holding current) and fires within `~15–20 ms` across the `315°` drop-off step.
- **Trade-Off Comparison**: Selected over **Slider-Crank** (limited by `150:1` crank tip speed `~0.09 m/s`, impact shock into gears, TDC/BDC dead points) and **Servo Flick** (insufficient tip speed `< 0.8 m/s`, off-axis sweep, `5 V` buck surge risk).

---

## 4. Electronics & Wiring Audit (`/electronics`)

- **Power Tree**: `2S LiPo (6.4–8.4 V)` $\rightarrow$ `5 A fuse` $\rightarrow$ `Main Switch` $\rightarrow$ `VM` (`470 µF` bulk cap, `2× TB6612FNG`, `5 V 3 A` buck, `100k/47k` divider to `GPIO33`). `5 V` rail feeds `ESP32 VIN`, `OpenMV`, and `IR Break-Beam` (nominal draw `~352 mA` on `5 V`, peak `< 500 mA` vs `3000 mA` buck limit). `ESP32 3V3` powers encoders, `MPU6050`, and `TB6612FNG` logic/PWM ties.
- **Audited Wiring Safeguards (Exact Pins Preserved)**:
  1. `GPIO23` (`DRV_STBY`) has a `10 kΩ` pull-down holding both drivers disabled through `GPIO14`/`GPIO5` boot pulses.
  2. `GPIO5` (`KICK_PWM`) strapping check: verify `TB6612FNG` breakout does not add `< 47 kΩ` external pull-down on `PWMB`.
  3. `GPIO33` (`100k/47k` divider) peaks at `2.69 V` (`< 3.3 V`, `ADC1` safe with Wi-Fi); linear across `6.2–7.6 V` cutoff range; `esp_adc_cal` + `100 nF` smoothing cap applied.
  4. `GPIO32` (`IR_BREAKBEAM`) requires verified `3.3 V`-safe open-collector output; `GPIO16/17` require `ESP32-WROOM-32` (no PSRAM); `GPIO0` (`BOOT`) pressed only `> 1 s` after power-on; Main Switch must stay **OFF** during USB connection (or fit optional `1N5819` on `VIN`).
  5. Drive/kicker PWM fixed at `20 kHz`, capped at **`70%` duty** (`5.88 V` avg at `8.4 V` max).

---

## 5. Firmware & Multi-Robot *Vyūha* Simulation (`/firmware`, `/sim`)

- **Firmware (`/firmware`)**: Modular PlatformIO C++ codebase (`pins.h`, `kinematics`, `pid_motor`, `kicker`, `battery`, `sensors`, `vyuha`, `main`) plus OpenMV vision script (`firmware/openmv_tracker/main.py`).
- **Vyūha Coordination**:
  - Roles: **Rakshaka** (lowest-Y keeper), **Yoddha** (closest ball striker with `20 cm / 800 ms` hysteresis), **Sutradhara** (wing/flank support).
  - Formations: **Garuda** (attack `ball_y > +50 cm`), **Kurma** (compact defense `ball_y < -45 cm`), **Chakra** (midfield + `3.5–4.0 s` rotating role bias), with `25 cm / 1200 ms` formation hysteresis.
  - Fallbacks: `2-robot` mode drops `Sutradhara` cleanly to `{Rakshaka, Yoddha}`; lost-comm failsafe (`> 600 ms` peer timeout) reverts to conservative `Kurma` defense without collision.
- **2D Simulation (`/sim/vyuha_sim.py`)**: Verified clean formation transitions, Chakra role rotation without chatter, 2-robot degradation at `t = 12.2 s`, and lost-comm failsafe at `t = 16.0 s`.

---

## 6. Verification & Testing Status Matrix

| Category | Item | Status | Evidence / Notes |
| :--- | :--- | :---: | :--- |
| **Verified (Computed/CAD/Compiled)** | Envelope (`170.88 mm` Ø, `151.0 mm` H), capture (`13.0 mm`), handle (`54.99 mm`), disc (`50.02 mm`) | **VERIFIED** | `cad/verify_cad.py` |
| **Verified** | 3D print bed fit (`<= 220 × 220 mm`) across all 16 parts | **VERIFIED** | `cad/verify_cad.py` |
| **Verified** | B-Rep interference (`0.000 mm³` across all 18 pairs) | **VERIFIED** | `cad/verify_cad.py` |
| **Verified** | Constant-torque cam (`60.97 N·mm`, `2.09×–3.86×` margin, `22.0°` pressure angle, `85.0°` trans.) | **VERIFIED** | `sim/kicker_kinematics.py` |
| **Verified** | Pin uniqueness (21 GPIOs), strapping/ADC/voltage audit | **VERIFIED** | `sim/wiring_audit.py` |
| **Verified** | Vyuha 3-bot, 2-bot fallback & lost-comm state machine | **VERIFIED** | `sim/vyuha_sim.py` |
| **Verified** | ESP32 firmware compilation (`pio run` on `espressif32@6.9.0`) | **VERIFIED** | `RAM 13.7% (45,036 B)`, `Flash 59.5% (779,893 B)`, 0 errors/warnings |
| **Estimated (Analytical/Catalog)** | Robot mass (`470.6 g`), ball exit speed (`2.48 m/s`), current budget (`~1.25 A` nom, `~48 min` on `1000 mAh`), BOM (`₹13,149`) | **ESTIMATED** | Based on `0.50 g/cm³` PETG eq., `e=0.72`, `12%` guide loss |
| **Needs Physical Testing** | Real golf-ball launch velocity, encoder CPR & PID gains on carpet, OpenMV venue LAB color thresholds, ESP-NOW field latency, `GPIO5`/`GPIO32` module board checks, battery cutoff calibration | **NEEDS BENCH/FIELD TEST** | Follow `docs/assembly_and_test_guide.md` |
