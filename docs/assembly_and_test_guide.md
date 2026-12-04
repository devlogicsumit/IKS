# Sutradhara-Bot Assembly, Wiring & Test Guide

## 1. 3D Printing Guide (220 × 220 mm Bed)

- **Filament Colors (Rule Compliance)**: Print `shell`, `base_plate`, `battery_bay`, `electronics_deck`, `camera_mount`, `motor_mounts`, `kicker_bulkhead`, and `handle` in **matte black / charcoal / dark grey PETG or PLA**. Print `top_disc` in **matte white PLA/PETG**. **Never** use orange, yellow, or blue filament anywhere visible.
- **Recommended Print Settings (`0.4 mm` nozzle)**:
  - Structural plates (`base_plate`, `battery_bay`, `electronics_deck`, `shell`, `handle`): `0.20 mm` layer height, `3` perimeters, `30%` gyroid/grid infill.
  - High-stress kicker parts (`snail_cam`, `rocker_arm`, `coupler_link`, `striker`, `kicker_bulkhead`, `motor_mounts`): **PETG** (or PLA+), `0.16 mm` layer height, `4–5` perimeters, `60–100%` infill for `snail_cam` and `rocker_arm`.
  - Print `shell` upside-down (roof `Z = 148` flat on the bed) with minimal tree supports only for wheel arch bridges.

---

## 2. Mechanical Assembly Order

1. **Lower Deck & Drive System**:
   - Insert `4× M3` rods/standoffs (`24°, 120°, 240°, 336°`) through `base_plate`.
   - Mount `3× drive_motor_mount` saddles at `60°`, `180°`, `300°`; snap in the `3× N20 300 rpm` encoder motors with `100 nF` ceramic capacitors soldered across motor tabs.
   - Press `3× 48 mm` omni wheels onto the `3 mm` D-shafts (verify outer wheel radius `<= 82 mm`, spinning freely without rubbing `base_plate`).
2. **Yantra Kicker Sub-Assembly**:
   - Bolt `kicker_bulkhead` and `kicker_motor_mount` onto `base_plate`.
   - Slide `striker` through the front linear guide tunnel (`Z = 21 mm`), place the `Ø10–12 mm`, `3.2 N/mm` compression spring coaxially between the rear spring wall (`Y = 12 mm`) and the striker flange, and insert a `2 mm` TPU/neoprene damper pad on the front stop.
   - Install `rocker_arm` on the `M3` pivot pin (`O_R`), attach twin `coupler_link` bars between rocker lower pin `A` and striker clevis pin `B`, and verify smooth manual `12 mm` stroke with zero binding.
   - Press `snail_cam` onto the `150:1` N20 D-shaft (orienting step drop away from follower at `0°`), mount the `KW11` microswitch on the `-X` bulkhead shelf so the `-X` cam lobe clicks it cleanly across `295°–315°`, and apply light silicone/PTFE grease to the cam contact face.
3. **Battery Bay & Power Switch**:
   - Slide `battery_bay` down the `4× M3` pillars (`Z = 55 mm`), secure `SW1` (main toggle switch) and `F1` (`5 A` fuse holder) on the rear-right tab (`145°`), and strap the `2S LiPo` pack securely.
4. **Electronics Deck**:
   - Install `electronics_deck` (`Z = 80 mm`), mount `MPU6050` dead-center at `(0, 0)` flat, `ESP32-WROOM-32` (`-32, -8` USB facing rear-left), `2× TB6612FNG`, and `5 V 3 A` buck converter.
   - **CRITICAL**: Power the `5 V` buck from a bench PSU and adjust/verify its output is **`5.00 V ± 0.05 V`** *before* connecting `ESP32 VIN`, `OpenMV`, or `IR Break-Beam`.
5. **Shell, Camera, Top Disc & Handle**:
   - Route IR break-beam emitter/receiver (`Y = 73.5 mm, Z = 21 mm`) into the front pocket pockets.
   - Mount `OpenMV Cam H7` in `camera_mount` (`25°` tilt), slide `shell` over the stack, bolt `handle` (`55 mm` clear height), and glue/screw `Ø50 mm` white `top_disc` at `(0, -32, 148)`.

---

## 3. Wiring Verification Checklist (Before Power-On)

- [ ] **Main Switch OFF** whenever USB is plugged into ESP32 (or verify/install `1N5819` Schottky on `VIN` to prevent backfeed).
- [ ] Continuity check: **Zero short** between `VM` and `GND`, and between `5V`/`3V3` and `GND`.
- [ ] `TB6612FNG` check: Measure resistance from `GPIO5` (`PWMB` on `#2`) to `GND` with ESP32 unplugged — must be `>= 100 kΩ` (do not use breakouts with `10 kΩ` board pull-downs on `PWMB`).
- [ ] `GPIO23` (`STBY`) has `10 kΩ` external pull-down to `GND`.
- [ ] `GPIO34, 35, 36, 39` each have `10 kΩ` external pull-ups to `3V3`; encoders powered from `3V3` (never `5V`).
- [ ] `GPIO32` (`IR_BREAKBEAM`) output verified `<= 3.3 V` when unblocked and `~0 V` when blocked.
- [ ] `GPIO33` (`VBAT_SENSE`) divider verified (`100 kΩ` to `VM`, `47 kΩ` to `GND`, `100 nF` filter cap).

---

## 4. Bench & Field Test Protocol

1. **Dry Firmware Boot (USB Only, Battery Unplugged)**:
   - Flash with `pio run -t upload` (`ROBOT_ID=1, 2, 3` per bot). Open serial monitor (`115200`), confirm `GPIO23` stays LOW during reset and `V_bat` reads safe idle.
2. **Wheel Direction & Encoder Polarity Test (Robot Elevated on Stand)**:
   - Power via `2S LiPo` (`USB` unplugged). Press `BOOT` (`GPIO0`) `> 1 s` after power-on.
   - Command pure `+Vy` forward: `M1 (60°)` and `M3 (300°)` spin symmetrically forward, `M2 (180°)` stays stationary; verify encoder ticks increment with matching signs.
3. **Kicker Bench Verification**:
   - Confirm cam charges smoothly to `KW11` stop in `< 0.5 s` with zero stalling.
   - Roll a `42 mm` golf ball into the pocket: confirm `IR` break-beam triggers `FIRING`, ball launches `>= 2.0 m/s`, and cam re-arms automatically. Test jam timeout by holding striker lightly (confirm cutoff within `1.6 s`).
4. **OpenMV & Vyuha Field Test**:
   - Calibrate OpenMV orange golf-ball LAB thresholds under venue lighting; verify `$B,...` UART packets at `>= 30 Hz`.
   - Power on all 3 robots (`ROBOT_ID=1, 2, 3`), confirm `ESP-NOW` role assignment (`Rakshaka / Yoddha / Sutradhara`), switch off Robot 3 to verify `2-robot` fallback, and power off Robot 2 to verify `lost-comm` safe behavior.
