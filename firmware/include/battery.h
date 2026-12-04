#pragma once
#include <Arduino.h>

void initBatteryMonitor();
void updateBatteryMonitor(uint32_t now_ms);
float getBatteryVoltage();
bool isBatteryLowWarn();
bool isBatteryCutoffActive();
