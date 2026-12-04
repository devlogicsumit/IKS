#pragma once
#include <Arduino.h>

// ---------------------------------------------------------------------------
// EXACT HARDWARE WIRING (Audited - Do Not Alter Silently)
// ---------------------------------------------------------------------------
// Drive Motors (TB6612FNG PWMA/PWMB tied to 3V3; PWM applied on IN1/IN2)
constexpr uint8_t PIN_M1_IN1 = 25;   // 60 deg
constexpr uint8_t PIN_M1_IN2 = 26;
constexpr uint8_t PIN_M2_IN1 = 27;   // 180 deg
constexpr uint8_t PIN_M2_IN2 = 14;   // Boot pulse mitigated by DRV_STBY pull-down
constexpr uint8_t PIN_M3_IN1 = 13;   // 300 deg
constexpr uint8_t PIN_M3_IN2 = 4;

// Kicker Motor (TB6612FNG #2 Channel B: IN1=3V3, IN2=GND)
constexpr uint8_t PIN_KICK_PWM = 5;  // Strapping pin (ensure breakout PD >= 100k)

// Standby (Both TB6612FNG drivers, 10k external pull-down to GND)
constexpr uint8_t PIN_DRV_STBY = 23;

// Quadrature Encoders (Powered from 3V3)
constexpr uint8_t PIN_ENC1_A = 34;   // Input-only, 10k external pull-up to 3V3
constexpr uint8_t PIN_ENC1_B = 35;   // Input-only, 10k external pull-up to 3V3
constexpr uint8_t PIN_ENC2_A = 36;   // Input-only, 10k external pull-up to 3V3
constexpr uint8_t PIN_ENC2_B = 39;   // Input-only, 10k external pull-up to 3V3
constexpr uint8_t PIN_ENC3_A = 18;
constexpr uint8_t PIN_ENC3_B = 19;

// Sensors & User Input
constexpr uint8_t PIN_VBAT_ADC     = 33; // 100k / 47k divider (ADC1_CH5)
constexpr uint8_t PIN_IR_BREAKBEAM = 32; // 3.3V-safe output, LOW = ball present
constexpr uint8_t PIN_CAM_HOME_SW  = 17; // WROOM-32 only, LOW = cam armed dwell
constexpr uint8_t PIN_I2C_SDA      = 21; // MPU6050
constexpr uint8_t PIN_I2C_SCL      = 22; // MPU6050
constexpr uint8_t PIN_CAM_RX       = 16; // UART2 RX <- OpenMV P4 TX (3.3V)
constexpr uint8_t PIN_START_BTN    = 0;  // On-board BOOT button (press after power-on)

// PWM & Safety Constants
constexpr uint32_t PWM_FREQ_HZ       = 20000; // >=20kHz silent & low ripple
constexpr uint8_t  PWM_RES_BITS      = 8;
constexpr uint8_t  PWM_MAX_RAW       = 255;
constexpr float    PWM_DUTY_CAP      = 0.70f; // 6V motors on 8.4V max 2S LiPo
constexpr uint8_t  PWM_CAP_RAW       = 178;   // floor(255 * 0.70)
