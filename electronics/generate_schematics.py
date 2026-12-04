"""
Electronics Package Generator for Sutradhara-Bot:
  1. /electronics/netlist.csv        (every net, source pin, destination pin, notes)
  2. /electronics/current_budget.csv (idle, nominal, kicking, peak stall budget)
  3. /electronics/schematic.svg      (two-page / wide schematic + power tree, every pin labelled)
  4. /electronics/schematic.pdf      (crisp vector PDF via ReportLab matching SVG)
"""

import csv
from pathlib import Path
import svgwrite
from reportlab.lib.pagesizes import A3, landscape
from reportlab.pdfgen import canvas
from reportlab.lib import colors

ELEC_DIR = Path(__file__).resolve().parent


# ---------------------------------------------------------------------------
# 1. Netlist Data (exact user-specified wiring)
# ---------------------------------------------------------------------------
NETLIST_ROWS = [
    ("BAT_POS", "BATT_2S:POS", "F1_5A:IN", "Power", "7.4V nom (6.4-8.4V)"),
    ("FUSED_VBAT", "F1_5A:OUT", "SW_MAIN:IN", "Power", "5A blade fuse"),
    ("VM", "SW_MAIN:OUT", "U2_TB6612_1:VM; U3_TB6612_2:VM; U4_BUCK:VIN+; C1_470UF:+; R1_100K:1", "Power", "Main switched motor/buck bus"),
    ("5V", "U4_BUCK:VOUT+", "U1_ESP32:VIN; J4_OPENMV:VIN; J5_IR_BB:VCC_5V", "Power", "5V 3A regulated buck output (Main SW OFF when USB connected)"),
    ("3V3", "U1_ESP32:3V3", "U2_TB6612_1:VCC,PWMA,PWMB; U3_TB6612_2:VCC,PWMA,BIN1; J6_MPU6050:VCC; M1_ENC:VCC; M2_ENC:VCC; M3_ENC:VCC; R3..R6_10K:1", "Power", "3.3V logic & encoder supply"),
    ("GND", "BATT_2S:NEG", "ALL_COMPONENTS:GND; C1_470UF:-; U3_TB6612_2:BIN2; R2_47K:2; R9_10K_PD:2; J7_KW11:NO", "Ground", "Single-point star common ground"),
    ("M1_IN1", "U1_ESP32:GPIO25", "U2_TB6612_1:AIN1", "PWM/Dir", "70% max duty >=20kHz LEDC"),
    ("M1_IN2", "U1_ESP32:GPIO26", "U2_TB6612_1:AIN2", "PWM/Dir", "70% max duty >=20kHz LEDC"),
    ("M2_IN1", "U1_ESP32:GPIO27", "U2_TB6612_1:BIN1", "PWM/Dir", "70% max duty >=20kHz LEDC"),
    ("M2_IN2", "U1_ESP32:GPIO14", "U2_TB6612_1:BIN2", "PWM/Dir", "Boot pulse gated by DRV_STBY pull-down"),
    ("M3_IN1", "U1_ESP32:GPIO13", "U3_TB6612_2:AIN1", "PWM/Dir", "70% max duty >=20kHz LEDC"),
    ("M3_IN2", "U1_ESP32:GPIO4", "U3_TB6612_2:AIN2", "PWM/Dir", "70% max duty >=20kHz LEDC"),
    ("KICK_PWM", "U1_ESP32:GPIO5", "U3_TB6612_2:PWMB", "PWM", "Strapping pin (check no <47k board PD); BIN1=3V3, BIN2=GND; 70% cap"),
    ("DRV_STBY", "U1_ESP32:GPIO23", "U2_TB6612_1:STBY; U3_TB6612_2:STBY; R9_10K_PD:1", "Control", "10k ext pull-down keeps drivers Hi-Z at boot"),
    ("M1_A", "U2_TB6612_1:AO1", "M1_MOTOR:+; C2_100NF:1", "Motor", "Drive M1 (60 deg) + 100nF across motor"),
    ("M1_B", "U2_TB6612_1:AO2", "M1_MOTOR:-; C2_100NF:2", "Motor", "Drive M1 (60 deg)"),
    ("M2_A", "U2_TB6612_1:BO1", "M2_MOTOR:+; C3_100NF:1", "Motor", "Drive M2 (180 deg) + 100nF across motor"),
    ("M2_B", "U2_TB6612_1:BO2", "M2_MOTOR:-; C3_100NF:2", "Motor", "Drive M2 (180 deg)"),
    ("M3_A", "U3_TB6612_2:AO1", "M3_MOTOR:+; C4_100NF:1", "Motor", "Drive M3 (300 deg) + 100nF across motor"),
    ("M3_B", "U3_TB6612_2:AO2", "M3_MOTOR:-; C4_100NF:2", "Motor", "Drive M3 (300 deg)"),
    ("KICK_A", "U3_TB6612_2:BO1", "KICK_MOTOR:+; C6_100NF:1", "Motor", "150:1 Kicker Motor + 100nF across motor"),
    ("KICK_B", "U3_TB6612_2:BO2", "KICK_MOTOR:-; C6_100NF:2", "Motor", "150:1 Kicker Motor"),
    ("ENC1_A", "M1_ENC:CHA", "U1_ESP32:GPIO34; R3_10K_PU:2", "Encoder", "Input-only GPIO; 10k ext pull-up to 3V3"),
    ("ENC1_B", "M1_ENC:CHB", "U1_ESP32:GPIO35; R4_10K_PU:2", "Encoder", "Input-only GPIO; 10k ext pull-up to 3V3"),
    ("ENC2_A", "M2_ENC:CHA", "U1_ESP32:GPIO36; R5_10K_PU:2", "Encoder", "Input-only GPIO; 10k ext pull-up to 3V3"),
    ("ENC2_B", "M2_ENC:CHB", "U1_ESP32:GPIO39; R6_10K_PU:2", "Encoder", "Input-only GPIO; 10k ext pull-up to 3V3"),
    ("ENC3_A", "M3_ENC:CHA", "U1_ESP32:GPIO18", "Encoder", "Internal INPUT_PULLUP (or 10k to 3V3)"),
    ("ENC3_B", "M3_ENC:CHB", "U1_ESP32:GPIO19", "Encoder", "Internal INPUT_PULLUP (or 10k to 3V3)"),
    ("VBAT_SENSE", "R1_100K:2", "U1_ESP32:GPIO33; R2_47K:1; C5_100NF:1", "Analog", "ADC1_CH5; 2.69V@8.4V, 2.11V@6.6V"),
    ("IR_BREAKBEAM", "J5_IR_BB:SIG_3V3", "U1_ESP32:GPIO32", "Digital IN", "3.3V-safe open-collector output (INPUT_PULLUP)"),
    ("CAM_HOME_SW", "J7_KW11:COM", "U1_ESP32:GPIO17", "Digital IN", "Cam armed-dwell microswitch (INPUT_PULLUP, WROOM-only)"),
    ("I2C_SDA", "U1_ESP32:GPIO21", "J6_MPU6050:SDA", "I2C", "400 kHz I2C; GY-521 3.3V pull-ups"),
    ("I2C_SCL", "U1_ESP32:GPIO22", "J6_MPU6050:SCL", "I2C", "400 kHz I2C; GY-521 3.3V pull-ups"),
    ("CAM_UART_RX", "J4_OPENMV:P4_TX", "U1_ESP32:GPIO16", "UART2", "115200 bps 3.3V CMOS telemetry (WROOM-only)"),
    ("START_BTN", "U1_ESP32:GPIO0_BOOT", "ONBOARD_BOOT_SW", "Digital IN", "Press >=1s AFTER power-on (strapping pin)"),
]


CURRENT_BUDGET_ROWS = [
    ("ESP32-WROOM-32 DevKit (Wi-Fi/ESP-NOW TX)", "5V Buck", 5.0, 80, 160, 260, 260, "TX bursts up to 260 mA"),
    ("OpenMV Cam H7 (Vision Active)", "5V Buck", 5.0, 110, 165, 175, 180, "160-170 mA @ 3.3V internal LDO"),
    ("IR Break-Beam (Emitter + Receiver)", "5V Buck", 5.0, 20, 22, 22, 25, "Continuous 940 nm IR emitter"),
    ("MPU6050 GY-521 IMU", "3V3 (via ESP32)", 3.3, 4, 4, 4, 5, "Negligible"),
    ("3x N20 Hall Encoders", "3V3 (via ESP32)", 3.3, 15, 18, 18, 25, "5-8 mA per encoder"),
    ("3x N20 6V 300rpm Drive Motors (70% PWM)", "VM (7.4V nom)", 7.4, 120, 750, 1200, 2400, "250 mA/motor cruise; 0.8 A/motor peak @70%"),
    ("1x N20 6V 150:1 Kicker Motor (70% PWM)", "VM (7.4V nom)", 7.4, 0, 180, 900, 1400, "400 ms recharge pulse only"),
    ("TB6612FNG Quiescent + Divider + Pull-ups", "3V3 / VM", 3.3, 5, 8, 10, 12, "Logic quiescent"),
]


def write_csvs():
    with open(ELEC_DIR / "netlist.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["NetName", "SourcePin", "DestinationPins", "SignalType", "Notes"])
        w.writerows(NETLIST_ROWS)

    with open(ELEC_DIR / "current_budget.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Subsystem", "Rail", "Rail_V", "Idle_mA", "Nominal_mA", "Kicking_mA", "WorstStall_mA", "Notes"])
        w.writerows(CURRENT_BUDGET_ROWS)

        # Compute totals referred to 2S LiPo battery (buck efficiency 88%)
        buck_5v_rows = [r for r in CURRENT_BUDGET_ROWS if r[1] in ("5V Buck", "3V3 (via ESP32)", "3V3 / VM")]
        vm_rows = [r for r in CURRENT_BUDGET_ROWS if r[1] == "VM (7.4V nom)"]
        totals = []
        for idx, label in [(3, "Idle"), (4, "Nominal"), (5, "Kicking"), (6, "WorstStall")]:
            i_5v = sum(r[idx] for r in buck_5v_rows)
            i_vm_buck = i_5v * (5.0 / 7.4) / 0.88
            i_vm_mot = sum(r[idx] for r in vm_rows)
            totals.append((label, i_5v, i_vm_buck + i_vm_mot))
        w.writerow([])
        w.writerow(["TOTAL_5V_RAIL_mA", "5V Buck (3000 mA max)", 5.0, totals[0][1], totals[1][1], totals[2][1], totals[3][1], "Max 495 mA << 3000 mA buck rating"])
        w.writerow(["TOTAL_BATTERY_DRAW_mA", "2S LiPo (5000 mA fuse)", 7.4, round(totals[0][2], 1), round(totals[1][2], 1), round(totals[2][2], 1), round(totals[3][2], 1), "Nominal ~1.25 A (~48 min on 1000mAh); Peak <4.2 A < 5A fuse"])
    print("Wrote netlist.csv and current_budget.csv")


# ---------------------------------------------------------------------------
# 2. Vector Schematic & Power Tree Drawing (Shared Spec -> SVG & PDF)
# ---------------------------------------------------------------------------
def build_draw_commands():
    """Return list of vector primitives on a 1600 x 1120 logical canvas (origin top-left)."""
    boxes = []
    lines = []
    texts = []

    def add_box(x, y, w, h, title, fill="#f8fafc", stroke="#1e293b", left_pins=None, right_pins=None):
        boxes.append((x, y, w, h, title, fill, stroke, left_pins or [], right_pins or []))

    def add_wire(pts, color="#334155", width=1.6, label=None, label_pos=None):
        lines.append((pts, color, width, label, label_pos))

    def add_text(x, y, txt, size=11, bold=False, color="#0f172a", anchor="start"):
        texts.append((x, y, txt, size, bold, color, anchor))

    # Header
    add_text(30, 34, "SUTRADHARA-BOT — COMPLETE WIRING SCHEMATIC & POWER TREE (REV 1.0)", 18, True, "#0f172a")
    add_text(30, 56, "Controller: ESP32-WROOM-32 DevKit | Drivers: 2x TB6612FNG | Supply: 2S 7.4V LiPo -> 5A Fuse -> Main SW -> 5V 3A Buck", 11, False, "#475569")

    # --- SECTION A: POWER TREE (Top Band y=75..275) ---
    add_box(30, 82, 1540, 195, "POWER DISTRIBUTION TREE & PROTECTION", "#f1f5f9", "#64748b")
    add_box(45, 112, 165, 118, "2S LiPo 7.4V\n(6.4 - 8.4V)", "#fef3c7", "#b45309", right_pins=[("B+ (8.4V)", "#dc2626"), ("B- (GND)", "#0f172a")])
    add_box(245, 112, 115, 118, "F1: 5A Fuse", "#fee2e2", "#b91c1c", left_pins=[("IN", "#dc2626"), ("", "#fee2e2")], right_pins=[("OUT", "#dc2626"), ("", "#fee2e2")])
    add_box(395, 112, 140, 118, "SW1: Main\nPower Switch", "#fee2e2", "#b91c1c", left_pins=[("IN", "#dc2626"), ("", "#fee2e2")], right_pins=[("VM", "#dc2626"), ("", "#fee2e2")])
    add_box(570, 112, 230, 118, "VM Bus & Bulk Cap\nC1=470uF | 100k/47k", "#ffedd5", "#c2410c",
            left_pins=[("VM", "#dc2626"), ("GND", "#0f172a")],
            right_pins=[("VM->TB6612", "#dc2626"), ("VM->Buck", "#dc2626"), ("GPIO33(2.69V)", "#7c3aed")])
    add_box(840, 112, 185, 118, "U4: 5V 3A Buck\nConverter", "#dcfce7", "#15803d",
            left_pins=[("VIN+", "#dc2626"), ("GND", "#0f172a")],
            right_pins=[("5V(495mA nom)", "#15803d"), ("", "#dcfce7")])
    add_box(1065, 112, 225, 118, "5V Consumers\n(SW OFF for USB!)", "#ecfdf5", "#15803d",
            left_pins=[("ESP32 VIN", "#15803d"), ("OpenMV VIN", "#15803d"), ("IR Break-Beam", "#15803d")])
    add_box(1335, 112, 220, 138, "ESP32 3V3 LDO Rail", "#e0f2fe", "#0369a1",
            left_pins=[("TB6612 VCC/PWM", "#0284c7"), ("MPU6050 VCC", "#0284c7"), ("3x Encoders VCC", "#0284c7"), ("4x 10k PU(34..39)", "#0284c7")])

    add_wire([(210, 168), (245, 168)], "#dc2626", 2.2)
    add_wire([(360, 168), (395, 168)], "#dc2626", 2.2)
    add_wire([(535, 168), (570, 168)], "#dc2626", 2.2)
    add_wire([(800, 189), (840, 168)], "#dc2626", 2.2)
    add_wire([(1025, 168), (1065, 168)], "#15803d", 2.2)
    add_wire([(1290, 168), (1335, 168)], "#0284c7", 2.0, "3V3", (1302, 160))
    add_text(50, 265, "Common Ground: Star-routed battery negative -> C1(-), Buck GND, TB6612 #1/#2 GND, ESP32 GND, OpenMV/IMU/Encoders/Break-beam/KW11 GND.", 10.5, True, "#334155")

    # --- SECTION B: MAIN SCHEMATIC (y=295..1090) ---
    # Left Column: Sensors & Inputs (x=30..360)
    add_box(30, 315, 290, 155, "Encoders M1 & M2\n(VCC = 3V3, 10k PU on 34,35,36,39)", "#f0f9ff", "#0369a1",
            right_pins=[("M1_A + 10k PU -> GPIO34", "#0284c7"),
                        ("M1_B + 10k PU -> GPIO35", "#0284c7"),
                        ("M2_A + 10k PU -> GPIO36", "#0284c7"),
                        ("M2_B + 10k PU -> GPIO39", "#0284c7")])
    add_box(30, 490, 290, 105, "Encoder M3 (VCC = 3V3)", "#f0f9ff", "#0369a1",
            right_pins=[("M3_A -> GPIO18", "#0284c7"), ("M3_B -> GPIO19", "#0284c7")])
    add_box(30, 615, 290, 120, "OpenMV Cam H7 (5V Power)", "#fefce8", "#a16207",
            right_pins=[("P4 UART3_TX (3.3V) -> GPIO16", "#ca8a04"), ("GND -> GND", "#0f172a")])
    add_box(30, 755, 290, 120, "MPU6050 GY-521 (VCC = 3V3)", "#faf5ff", "#7e22ce",
            right_pins=[("SDA -> GPIO21", "#7e22ce"), ("SCL -> GPIO22", "#7e22ce")])
    add_box(30, 895, 290, 180, "Switches, Break-Beam & VBAT", "#fff1f2", "#be123c",
            right_pins=[("IR Break-Beam (3.3V-safe) -> GPIO32", "#be123c"),
                        ("KW11 Cam Home (to GND) -> GPIO17", "#be123c"),
                        ("VBAT 100k/47k + 100nF -> GPIO33", "#7c3aed"),
                        ("Start Button (On-board BOOT) -> GPIO0", "#be123c")])

    # Center: ESP32-WROOM-32 DevKit (x=500..900, y=315..1075)
    esp_left = [
        ("GPIO34 (ENC1_A, 10k PU)", "#0284c7"),
        ("GPIO35 (ENC1_B, 10k PU)", "#0284c7"),
        ("GPIO36 (ENC2_A, 10k PU)", "#0284c7"),
        ("GPIO39 (ENC2_B, 10k PU)", "#0284c7"),
        ("GPIO18 (ENC3_A)", "#0284c7"),
        ("GPIO19 (ENC3_B)", "#0284c7"),
        ("GPIO16 (CAM_UART_RX)", "#ca8a04"),
        ("GPIO21 (I2C_SDA)", "#7e22ce"),
        ("GPIO22 (I2C_SCL)", "#7e22ce"),
        ("GPIO32 (IR_BREAKBEAM)", "#be123c"),
        ("GPIO17 (CAM_HOME_SW)", "#be123c"),
        ("GPIO33 (VBAT_SENSE ADC1)", "#7c3aed"),
        ("GPIO0  (BOOT / START*)", "#be123c"),
    ]
    esp_right = [
        ("VIN (5V Buck) / 3V3 Out", "#15803d"),
        ("GND (Common)", "#0f172a"),
        ("GPIO25 (M1_IN1 PWM)", "#ea580c"),
        ("GPIO26 (M1_IN2 PWM)", "#ea580c"),
        ("GPIO27 (M2_IN1 PWM)", "#ea580c"),
        ("GPIO14 (M2_IN2 PWM*)", "#ea580c"),
        ("GPIO13 (M3_IN1 PWM)", "#ea580c"),
        ("GPIO4  (M3_IN2 PWM)", "#ea580c"),
        ("GPIO5  (KICK_PWM*)", "#dc2626"),
        ("GPIO23 (DRV_STBY + 10k PD)", "#0f766e"),
    ]
    add_box(500, 315, 390, 760, "U1: ESP32-WROOM-32 DevKit\n(*Strapping / Boot Flags Audited)", "#eff6ff", "#1d4ed8",
            left_pins=esp_left, right_pins=esp_right)

    # Connect Left Modules to ESP32 Left Pins
    # Pin y positions for box(x, y, w, h) with N pins: evenly spaced from y+55 to y+h-22
    def pin_y(by, bh, idx, total):
        top = by + 56
        bot = by + bh - 20
        return top if total == 1 else top + idx * (bot - top) / (total - 1)

    esp_ly = [pin_y(315, 760, i, len(esp_left)) for i in range(len(esp_left))]
    # M1/M2 Encoders -> 0..3
    for i in range(4):
        sy = pin_y(315, 155, i, 4)
        add_wire([(320, sy), (500, esp_ly[i])], "#0284c7", 1.5)
    # M3 Encoder -> 4..5
    for i in range(2):
        sy = pin_y(490, 105, i, 2)
        add_wire([(320, sy), (500, esp_ly[4 + i])], "#0284c7", 1.5)
    # OpenMV -> 6
    add_wire([(320, pin_y(615, 120, 0, 2)), (500, esp_ly[6])], "#ca8a04", 1.6)
    # MPU6050 -> 7..8
    for i in range(2):
        add_wire([(320, pin_y(755, 120, i, 2)), (500, esp_ly[7 + i])], "#7e22ce", 1.6)
    # Break-beam, KW11, VBAT, BOOT -> 9..12
    for i in range(4):
        col = "#7c3aed" if i == 2 else "#be123c"
        add_wire([(320, pin_y(895, 180, i, 4)), (500, esp_ly[9 + i])], col, 1.6)

    # Right Column: TB6612FNG #1, TB6612FNG #2, Motors + 100nF caps
    add_box(1060, 315, 250, 355, "U2: TB6612FNG #1\n(Drive M1 & M2)", "#fff7ed", "#c2410c",
            left_pins=[("VM (7.4V) + 470uF", "#dc2626"),
                       ("VCC / PWMA / PWMB (3V3)", "#0284c7"),
                       ("AIN1 <- GPIO25", "#ea580c"),
                       ("AIN2 <- GPIO26", "#ea580c"),
                       ("BIN1 <- GPIO27", "#ea580c"),
                       ("BIN2 <- GPIO14", "#ea580c"),
                       ("STBY <- GPIO23 (10k PD)", "#0f766e"),
                       ("GND", "#0f172a")],
            right_pins=[("AO1", "#c2410c"), ("AO2", "#c2410c"), ("BO1", "#c2410c"), ("BO2", "#c2410c")])

    add_box(1060, 700, 250, 375, "U3: TB6612FNG #2\n(Drive M3 & Kicker)", "#fff7ed", "#c2410c",
            left_pins=[("VM (7.4V)", "#dc2626"),
                       ("VCC / PWMA (3V3)", "#0284c7"),
                       ("AIN1 <- GPIO13", "#ea580c"),
                       ("AIN2 <- GPIO4", "#ea580c"),
                       ("PWMB <- GPIO5*", "#dc2626"),
                       ("BIN1=3V3 | BIN2=GND", "#0284c7"),
                       ("STBY <- GPIO23 (10k PD)", "#0f766e"),
                       ("GND", "#0f172a")],
            right_pins=[("AO1", "#c2410c"), ("AO2", "#c2410c"), ("BO1", "#dc2626"), ("BO2", "#dc2626")])

    # Connect ESP32 Right Pins to U2 and U3
    esp_ry = [pin_y(315, 760, i, len(esp_right)) for i in range(len(esp_right))]
    u2_ly = [pin_y(315, 355, i, 8) for i in range(8)]
    u3_ly = [pin_y(700, 375, i, 8) for i in range(8)]

    # M1 IN1/IN2 (esp_ry[2,3] -> u2_ly[2,3])
    add_wire([(890, esp_ry[2]), (980, esp_ry[2]), (980, u2_ly[2]), (1060, u2_ly[2])], "#ea580c", 1.7)
    add_wire([(890, esp_ry[3]), (990, esp_ry[3]), (990, u2_ly[3]), (1060, u2_ly[3])], "#ea580c", 1.7)
    # M2 IN1/IN2 (esp_ry[4,5] -> u2_ly[4,5])
    add_wire([(890, esp_ry[4]), (1000, esp_ry[4]), (1000, u2_ly[4]), (1060, u2_ly[4])], "#ea580c", 1.7)
    add_wire([(890, esp_ry[5]), (1010, esp_ry[5]), (1010, u2_ly[5]), (1060, u2_ly[5])], "#ea580c", 1.7)
    # M3 IN1/IN2 (esp_ry[6,7] -> u3_ly[2,3])
    add_wire([(890, esp_ry[6]), (975, esp_ry[6]), (975, u3_ly[2]), (1060, u3_ly[2])], "#ea580c", 1.7)
    add_wire([(890, esp_ry[7]), (985, esp_ry[7]), (985, u3_ly[3]), (1060, u3_ly[3])], "#ea580c", 1.7)
    # Kicker PWM (esp_ry[8] -> u3_ly[4])
    add_wire([(890, esp_ry[8]), (995, esp_ry[8]), (995, u3_ly[4]), (1060, u3_ly[4])], "#dc2626", 1.9)
    # STBY (esp_ry[9] -> u2_ly[6] & u3_ly[6])
    add_wire([(890, esp_ry[9]), (1025, esp_ry[9]), (1025, u2_ly[6]), (1060, u2_ly[6])], "#0f766e", 1.8)
    add_wire([(1025, esp_ry[9]), (1025, u3_ly[6]), (1060, u3_ly[6])], "#0f766e", 1.8)

    # Motors + 100nF Caps on Far Right (x=1390..1570)
    mot_specs = [
        (330, "M1 Drive (60 deg)\nN20 300rpm + 100nF", "#c2410c", 315, 355, 0),
        (500, "M2 Drive (180 deg)\nN20 300rpm + 100nF", "#c2410c", 315, 355, 2),
        (715, "M3 Drive (300 deg)\nN20 300rpm + 100nF", "#c2410c", 700, 375, 0),
        (890, "Kicker Motor\nN20 150:1 + 100nF", "#dc2626", 700, 375, 2),
    ]
    for my, title, col, drv_y, drv_h, p_idx in mot_specs:
        add_box(1385, my, 185, 130, title, "#f8fafc", col, left_pins=[("M+", col), ("M-", col)])
        dy1 = pin_y(drv_y, drv_h, p_idx, 4)
        dy2 = pin_y(drv_y, drv_h, p_idx + 1, 4)
        my1 = pin_y(my, 130, 0, 2)
        my2 = pin_y(my, 130, 1, 2)
        add_wire([(1310, dy1), (1385, my1)], col, 2.0)
        add_wire([(1310, dy2), (1385, my2)], col, 2.0)
        # 100nF bridge indicator
        add_wire([(1352, my1), (1352, my2)], "#64748b", 1.3, "100nF", (1325, (my1 + my2) / 2))

    return boxes, lines, texts


def render_svg(boxes, lines, texts):
    W, H = 1600, 1120
    dwg = svgwrite.Drawing(str(ELEC_DIR / "schematic.svg"), size=(f"{W}px", f"{H}px"), viewBox=f"0 0 {W} {H}")
    dwg.add(dwg.rect((0, 0), (W, H), fill="#ffffff"))

    for x, y, w, h, title, fill, stroke, lpins, rpins in boxes:
        dwg.add(dwg.rect((x, y), (w, h), rx=6, ry=6, fill=fill, stroke=stroke, stroke_width=1.8))
        for li, tline in enumerate(title.split("\n")):
            dwg.add(dwg.text(tline, insert=(x + w / 2, y + 18 + li * 14), text_anchor="middle",
                             font_size="12px", font_weight="bold" if li == 0 else "normal",
                             font_family="Arial, sans-serif", fill="#0f172a"))
        for idx, (pname, pcol) in enumerate(lpins):
            py = y + 56 if len(lpins) == 1 else y + 56 + idx * (h - 76) / (len(lpins) - 1)
            dwg.add(dwg.circle((x, py), r=3.5, fill=pcol))
            dwg.add(dwg.text(pname, insert=(x + 8, py + 4), text_anchor="start",
                             font_size="10.5px", font_family="Consolas, monospace", fill=pcol))
        for idx, (pname, pcol) in enumerate(rpins):
            py = y + 56 if len(rpins) == 1 else y + 56 + idx * (h - 76) / (len(rpins) - 1)
            dwg.add(dwg.circle((x + w, py), r=3.5, fill=pcol))
            dwg.add(dwg.text(pname, insert=(x + w - 8, py + 4), text_anchor="end",
                             font_size="10.5px", font_family="Consolas, monospace", fill=pcol))

    for pts, col, width, lbl, lpos in lines:
        dwg.add(dwg.polyline(pts, fill="none", stroke=col, stroke_width=width))
        if lbl and lpos:
            dwg.add(dwg.text(lbl, insert=lpos, font_size="9.5px", font_family="Arial, sans-serif", fill="#334155"))

    for x, y, txt, size, bold, col, anchor in texts:
        dwg.add(dwg.text(txt, insert=(x, y), text_anchor=anchor, font_size=f"{size}px",
                         font_weight="bold" if bold else "normal", font_family="Arial, sans-serif", fill=col))

    dwg.save()
    print("Saved schematic.svg")


def render_pdf(boxes, lines, texts):
    W, H = 1600.0, 1120.0
    pw, ph = landscape(A3)  # ~1190 x 841 pt
    scale = min(pw / W, ph / H) * 0.96
    ox = (pw - W * scale) / 2.0
    oy = (ph - H * scale) / 2.0

    def tx(x):
        return ox + x * scale

    def ty(y):
        return oy + (H - y) * scale

    c = canvas.Canvas(str(ELEC_DIR / "schematic.pdf"), pagesize=landscape(A3))
    c.setTitle("Sutradhara-Bot Wiring Schematic & Power Tree")

    for x, y, w, h, title, fill, stroke, lpins, rpins in boxes:
        c.setFillColor(colors.HexColor(fill))
        c.setStrokeColor(colors.HexColor(stroke))
        c.setLineWidth(1.2)
        c.roundRect(tx(x), ty(y + h), w * scale, h * scale, 4, fill=1, stroke=1)
        for li, tline in enumerate(title.split("\n")):
            c.setFillColor(colors.HexColor("#0f172a"))
            c.setFont("Helvetica-Bold" if li == 0 else "Helvetica", 8.5 if li == 0 else 7.5)
            c.drawCentredString(tx(x + w / 2), ty(y + 18 + li * 14), tline)
        for idx, (pname, pcol) in enumerate(lpins):
            py = y + 56 if len(lpins) == 1 else y + 56 + idx * (h - 76) / (len(lpins) - 1)
            c.setFillColor(colors.HexColor(pcol))
            c.circle(tx(x), ty(py), 2.2, fill=1, stroke=0)
            c.setFont("Courier", 7.2)
            c.drawString(tx(x + 8), ty(py + 3), pname)
        for idx, (pname, pcol) in enumerate(rpins):
            py = y + 56 if len(rpins) == 1 else y + 56 + idx * (h - 76) / (len(rpins) - 1)
            c.setFillColor(colors.HexColor(pcol))
            c.circle(tx(x + w), ty(py), 2.2, fill=1, stroke=0)
            c.setFont("Courier", 7.2)
            c.drawRightString(tx(x + w - 8), ty(py + 3), pname)

    for pts, col, width, lbl, lpos in lines:
        c.setStrokeColor(colors.HexColor(col))
        c.setLineWidth(width * 0.7)
        p = c.beginPath()
        p.moveTo(tx(pts[0][0]), ty(pts[0][1]))
        for px, py in pts[1:]:
            p.lineTo(tx(px), ty(py))
        c.drawPath(p, fill=0, stroke=1)
        if lbl and lpos:
            c.setFillColor(colors.HexColor("#334155"))
            c.setFont("Helvetica", 6.8)
            c.drawString(tx(lpos[0]), ty(lpos[1]), lbl)

    for x, y, txt, size, bold, col, anchor in texts:
        c.setFillColor(colors.HexColor(col))
        c.setFont("Helvetica-Bold" if bold else "Helvetica", size * 0.72)
        c.drawString(tx(x), ty(y), txt)

    c.showPage()
    c.save()
    print("Saved schematic.pdf")


def main():
    write_csvs()
    boxes, lines, texts = build_draw_commands()
    render_svg(boxes, lines, texts)
    render_pdf(boxes, lines, texts)


if __name__ == "__main__":
    main()
