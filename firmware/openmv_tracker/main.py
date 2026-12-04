"""
OpenMV Cam H7 Vision Script for Sutradhara-Bot
Outputs ball & goal bearing packets over UART3 (P4 TX, 3.3V CMOS, 115200 bps)
connected to ESP32 GPIO16 (UART2 RX):
  Format: $B,<seen 0/1>,<ball_deg>,<ball_cm>,<goal_deg>\n
"""

import math
import sensor
import image
import time
from pyb import UART

# LAB thresholds (calibrate under venue lighting using OpenMV IDE Threshold Editor)
ORANGE_BALL_LAB = (35, 80, 25, 75, 25, 75)
GOAL_YELLOW_LAB = (50, 90, -20, 20, 35, 80)

# Camera geometry: tilted 25 deg downward, mounted at Z = 126 mm
CAM_HFOV_DEG = 70.8
CAM_HEIGHT_CM = 12.6
CAM_TILT_DEG = 25.0

sensor.reset()
sensor.set_pixformat(sensor.RGB565)
sensor.set_framesize(sensor.QVGA)  # 320 x 240
sensor.skip_frames(time=500)
sensor.set_auto_gain(False)
sensor.set_auto_whitebal(False)

uart = UART(3, 115200, timeout_char=10)
clock = time.clock()

while True:
    clock.tick()
    img = sensor.snapshot()

    balls = img.find_blobs([ORANGE_BALL_LAB], pixels_threshold=15, area_threshold=20, merge=True)
    seen = 0
    ball_deg = 0.0
    ball_cm = 200.0

    if balls:
        b = max(balls, key=lambda x: x.pixels())
        seen = 1
        # Horizontal bearing: +right, -left
        ball_deg = ((b.cx() - 160.0) / 160.0) * (CAM_HFOV_DEG / 2.0)
        # Rough pinhole distance estimate from vertical pixel row
        vfov_deg = CAM_HFOV_DEG * (240.0 / 320.0)
        pitch_down = CAM_TILT_DEG + ((b.cy() - 120.0) / 120.0) * (vfov_deg / 2.0)
        pitch_down = max(3.0, min(80.0, pitch_down))
        ball_cm = CAM_HEIGHT_CM / math.tan(math.radians(pitch_down))

    goals = img.find_blobs([GOAL_YELLOW_LAB], pixels_threshold=120, area_threshold=150, merge=True)
    goal_deg = 0.0
    if goals:
        g = max(goals, key=lambda x: x.area())
        goal_deg = ((g.cx() - 160.0) / 160.0) * (CAM_HFOV_DEG / 2.0)

    uart.write("$B,{},{:.1f},{:.1f},{:.1f}\n".format(seen, ball_deg, ball_cm, goal_deg))
