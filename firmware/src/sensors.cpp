#include "sensors.h"
#include "pins.h"
#include <Wire.h>
#include <math.h>
#include <stdlib.h>

constexpr uint8_t MPU6050_ADDR = 0x68;
constexpr uint32_t VISION_TIMEOUT_MS = 250;

static HardwareSerial CamSerial(2);
static float g_gyro_z_bias = 0.0f;
static float g_yaw_deg = 0.0f;
static uint32_t g_last_imu_us = 0;
static bool g_imu_ok = false;

static VisionFrame g_vision = {false, 0.0f, 0.0f, 0.0f, 0, false};
static char g_rx_buf[96];
static size_t g_rx_len = 0;

static bool readGyroZRaw(int16_t& gz) {
    Wire.beginTransmission(MPU6050_ADDR);
    Wire.write(0x47); // GYRO_ZOUT_H
    if (Wire.endTransmission(false) != 0) return false;
    if (Wire.requestFrom(MPU6050_ADDR, static_cast<uint8_t>(2)) != 2) return false;
    uint8_t hi = Wire.read();
    uint8_t lo = Wire.read();
    gz = static_cast<int16_t>((hi << 8) | lo);
    return true;
}

static float wrapDeg(float deg) {
    while (deg > 180.0f) deg -= 360.0f;
    while (deg < -180.0f) deg += 360.0f;
    return deg;
}

void initSensors() {
    // MPU6050 on SDA=21, SCL=22 (400 kHz)
    Wire.begin(PIN_I2C_SDA, PIN_I2C_SCL, 400000);
    Wire.beginTransmission(MPU6050_ADDR);
    Wire.write(0x6B); // PWR_MGMT_1
    Wire.write(0x00); // Wake up
    g_imu_ok = (Wire.endTransmission() == 0);

    if (g_imu_ok) {
        // Set DLPF ~42 Hz & Gyro +-500 deg/s (FS_SEL=1 -> 65.5 LSB/(deg/s))
        Wire.beginTransmission(MPU6050_ADDR);
        Wire.write(0x1A);
        Wire.write(0x03);
        Wire.endTransmission();

        Wire.beginTransmission(MPU6050_ADDR);
        Wire.write(0x1B);
        Wire.write(0x08);
        Wire.endTransmission();

        // Stationary gyro-Z bias calibration
        int32_t sum = 0;
        int valid = 0;
        for (int i = 0; i < 250; ++i) {
            int16_t gz = 0;
            if (readGyroZRaw(gz)) {
                sum += gz;
                valid++;
            }
            delay(2);
        }
        if (valid > 0) g_gyro_z_bias = static_cast<float>(sum) / static_cast<float>(valid);
    }
    g_last_imu_us = micros();

    // OpenMV UART2 RX on GPIO16 (TX unused -> -1)
    CamSerial.begin(115200, SERIAL_8N1, PIN_CAM_RX, -1);
}

static void parseVisionLine(const char* line, uint32_t now_ms) {
    // Expected format from OpenMV: $B,<seen 0/1>,<ball_deg>,<ball_cm>,<goal_deg>\n
    if (line[0] != '$' || line[1] != 'B' || line[2] != ',') return;
    char copy[96];
    strncpy(copy, line + 3, sizeof(copy) - 1);
    copy[sizeof(copy) - 1] = '\0';

    char* tok1 = strtok(copy, ",");
    char* tok2 = strtok(nullptr, ",");
    char* tok3 = strtok(nullptr, ",");
    char* tok4 = strtok(nullptr, ",");
    if (!tok1 || !tok2 || !tok3 || !tok4) return;

    g_vision.ball_seen = (atoi(tok1) != 0);
    g_vision.ball_bearing_deg = static_cast<float>(atof(tok2));
    g_vision.ball_dist_cm = static_cast<float>(atof(tok3));
    g_vision.goal_bearing_deg = static_cast<float>(atof(tok4));
    g_vision.last_rx_ms = now_ms;
    g_vision.valid = true;
}

void updateSensors(uint32_t now_ms) {
    // Integrate IMU yaw
    uint32_t now_us = micros();
    float dt_s = static_cast<float>(now_us - g_last_imu_us) * 1e-6f;
    g_last_imu_us = now_us;
    if (g_imu_ok && dt_s > 0.0f && dt_s < 0.1f) {
        int16_t gz_raw = 0;
        if (readGyroZRaw(gz_raw)) {
            float gz_dps = (static_cast<float>(gz_raw) - g_gyro_z_bias) / 65.5f;
            if (fabsf(gz_dps) < 0.25f) gz_dps = 0.0f; // deadband suppresses drift
            g_yaw_deg = wrapDeg(g_yaw_deg - gz_dps * dt_s);
        }
    }

    // Drain OpenMV UART non-blocking
    while (CamSerial.available() > 0) {
        char c = static_cast<char>(CamSerial.read());
        if (c == '\n' || c == '\r') {
            if (g_rx_len > 0) {
                g_rx_buf[g_rx_len] = '\0';
                parseVisionLine(g_rx_buf, now_ms);
                g_rx_len = 0;
            }
        } else if (g_rx_len < sizeof(g_rx_buf) - 1) {
            g_rx_buf[g_rx_len++] = c;
        } else {
            g_rx_len = 0;
        }
    }
    if (g_vision.valid && (now_ms - g_vision.last_rx_ms > VISION_TIMEOUT_MS)) {
        g_vision.valid = false;
        g_vision.ball_seen = false;
    }
}

float getYawDeg() { return g_yaw_deg; }
void resetYaw() { g_yaw_deg = 0.0f; }
const VisionFrame& getVisionFrame() { return g_vision; }
