"""
Automated Wiring & Electrical Pin Audit for Sutradhara-Bot (ESP32-WROOM-32 DevKit)
Checks the user-specified wiring verbatim without silently modifying pins:
  - Duplicate GPIO assignments
  - Input-only pins (34, 35, 36, 39) used only as inputs with external pull-ups
  - Boot strapping pins (0, 2, 5, 12, 15) and boot-glitch pins (1, 3, 5, 14, 15)
  - ADC2 vs Wi-Fi/ESP-NOW conflicts
  - Voltage divider math & ESP32 ADC1 linearity bounds
  - Motor PWM duty cap & 6V motor RMS/average voltage on 2S LiPo (8.4V max)
  - Flash/PSRAM safety (GPIO 6..11 forbidden; 16/17 free on WROOM-32, not WROVER)
"""

from dataclasses import dataclass

@dataclass
class PinNet:
    gpio: int
    net: str
    direction: str  # "OUT", "IN", "BIDIR"
    note: str = ""


SPECIFIED_PINS = [
    PinNet(25, "M1_IN1", "OUT", "TB6612 #1 PWMA=3V3, PWM on IN1/IN2"),
    PinNet(26, "M1_IN2", "OUT", "TB6612 #1"),
    PinNet(27, "M2_IN1", "OUT", "TB6612 #1 PWMB=3V3"),
    PinNet(14, "M2_IN2", "OUT", "TB6612 #1 (MTMS boot glitch, gated by STBY pull-down)"),
    PinNet(13, "M3_IN1", "OUT", "TB6612 #2 PWMA=3V3"),
    PinNet(4,  "M3_IN2", "OUT", "TB6612 #2"),
    PinNet(5,  "KICK_PWM", "OUT", "TB6612 #2 PWMB (IN1=3V3, IN2=GND); STRAPPING PIN"),
    PinNet(23, "DRV_STBY", "OUT", "Both TB6612 STBY + 10k ext pull-down"),
    PinNet(34, "ENC1_A", "IN", "Input-only; 10k ext pull-up to 3V3"),
    PinNet(35, "ENC1_B", "IN", "Input-only; 10k ext pull-up to 3V3"),
    PinNet(36, "ENC2_A", "IN", "Input-only; 10k ext pull-up to 3V3"),
    PinNet(39, "ENC2_B", "IN", "Input-only; 10k ext pull-up to 3V3"),
    PinNet(18, "ENC3_A", "IN", "3V3 encoder; internal or 10k pull-up"),
    PinNet(19, "ENC3_B", "IN", "3V3 encoder; internal or 10k pull-up"),
    PinNet(33, "VBAT_SENSE", "IN", "ADC1_CH5 via 100k/47k divider"),
    PinNet(32, "IR_BREAKBEAM", "IN", "3.3V-safe open-collector or clamped output"),
    PinNet(17, "CAM_HOME_SW", "IN", "KW11 microswitch to GND (INPUT_PULLUP)"),
    PinNet(21, "I2C_SDA", "BIDIR", "MPU6050 SDA (3.3V pull-up)"),
    PinNet(22, "I2C_SCL", "BIDIR", "MPU6050 SCL (3.3V pull-up)"),
    PinNet(16, "CAM_UART_RX", "IN", "OpenMV P4 TX (3.3V) -> ESP32 RX2"),
    PinNet(0,  "START_BTN", "IN", "On-board BOOT button; STRAPPING PIN"),
]

FLASH_PINS = {6, 7, 8, 9, 10, 11}
INPUT_ONLY_PINS = {34, 35, 36, 39}
STRAPPING_PINS = {0, 2, 5, 12, 15}
ADC2_PINS = {0, 2, 4, 12, 13, 14, 15, 25, 26, 27}
ADC1_PINS = {32, 33, 34, 35, 36, 39}
BOOT_PULSE_PINS = {1, 3, 5, 14, 15}
WROVER_PSRAM_PINS = {16, 17}

print("=== SUTRADHARA-BOT WIRING & PIN AUDIT ===")

# 1. Duplicate check
seen = {}
dups = []
for p in SPECIFIED_PINS:
    if p.gpio in seen:
        dups.append((p.gpio, seen[p.gpio], p.net))
    seen[p.gpio] = p.net
print(f"1. Duplicate pins      : {'NONE (21 unique GPIOs)' if not dups else dups}")

# 2. SPI Flash pins check
flash_hits = [p for p in SPECIFIED_PINS if p.gpio in FLASH_PINS]
print(f"2. SPI Flash conflict  : {'NONE' if not flash_hits else flash_hits}")

# 3. Input-only pins check
bad_io = [p for p in SPECIFIED_PINS if p.gpio in INPUT_ONLY_PINS and p.direction != "IN"]
print(f"3. Input-only misuse   : {'NONE (34,35,36,39 all IN w/ 10k pull-ups)' if not bad_io else bad_io}")

# 4. ADC2 vs ESP-NOW check
adc2_analog = [p for p in SPECIFIED_PINS if p.gpio in ADC2_PINS and "ADC" in p.net.upper()]
print(f"4. ADC2 + WiFi conflict: {'NONE (VBAT_SENSE is GPIO33 on ADC1)' if not adc2_analog else adc2_analog}")

# 5. Strapping & Boot glitch warnings
print("5. Strapping / Boot Flags:")
for p in SPECIFIED_PINS:
    flags = []
    if p.gpio in STRAPPING_PINS:
        flags.append("STRAPPING")
    if p.gpio in BOOT_PULSE_PINS:
        flags.append("BOOT_PULSE")
    if p.gpio in WROVER_PSRAM_PINS:
        flags.append("WROOM_ONLY(no PSRAM)")
    if flags:
        print(f"   - GPIO{p.gpio:<2d} ({p.net:12s}): {', '.join(flags)} -> {p.note}")

# 6. Voltage levels & divider math
R_TOP, R_BOT = 100.0, 47.0  # kOhm
ratio = R_BOT / (R_TOP + R_BOT)
print("\n6. Voltage Levels & Battery Divider (100k / 47k -> ratio = {:.4f}):".format(ratio))
for label, vbat in [("Max 2S (8.40V)", 8.40), ("Nominal (7.40V)", 7.40), ("Cutoff (6.60V)", 6.60), ("Hard min (6.20V)", 6.20)]:
    v_adc = vbat * ratio
    lin_warn = " [NOTE: >2.45V ESP32 ADC1 11dB non-linear zone]" if v_adc > 2.45 else " [LINEAR 11dB OK]"
    print(f"   - {label:18s}: V_GPIO33 = {v_adc:.3f} V{lin_warn}")

# 7. TB6612FNG + GPIO5 strapping divider check
r_esp_pu = 45.0   # kOhm typ internal pull-up during reset
r_tb_pd = 200.0   # kOhm typ TB6612FNG internal pull-down
v_g5_ic = 3.3 * r_tb_pd / (r_esp_pu + r_tb_pd)
v_g5_clone10k = 3.3 * 10.0 / (r_esp_pu + 10.0)
print(f"\n7. GPIO5 Boot Strapping Check (requires HIGH >= 2.475V at reset):")
print(f"   - With bare TB6612FNG (200k int PD): V_GPIO5 = {v_g5_ic:.2f} V (SAFE HIGH)")
print(f"   - WARNING if breakout adds 10k PD : V_GPIO5 = {v_g5_clone10k:.2f} V (PULLED LOW!) -> check breakout PCB!")

# 8. Motor PWM cap check
print("\n8. 6V Motor Overvoltage & PWM Cap Check (70% max duty):")
for label, vbat in [("Fresh 2S (8.4V)", 8.4), ("Nominal (7.4V)", 7.4)]:
    v_avg = 0.70 * vbat
    v_rms = (0.70 ** 0.5) * vbat
    print(f"   - {label}: Avg = {v_avg:.2f} V (<=6V safe), Thermal RMS = {v_rms:.2f} V (use >=20kHz PWM)")
