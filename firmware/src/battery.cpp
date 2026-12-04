#include "battery.h"
#include "pins.h"
#include <esp_adc_cal.h>
#include <driver/adc.h>

// 100k top / 47k bottom divider -> V_bat = V_adc * (147 / 47)
constexpr float DIVIDER_GAIN      = (100.0f + 47.0f) / 47.0f;
constexpr float VBAT_WARN_V       = 6.80f;
constexpr float VBAT_CUTOFF_V     = 6.50f;
constexpr float VBAT_RECOVER_V    = 7.05f;
constexpr uint32_t CUTOFF_HOLD_MS = 1500;

static esp_adc_cal_characteristics_t g_adc_chars;
static float g_vbat_filtered = 7.40f;
static uint32_t g_below_cutoff_since_ms = 0;
static bool g_cutoff_active = false;
static uint32_t g_last_sample_ms = 0;

void initBatteryMonitor() {
    adc1_config_width(ADC_WIDTH_BIT_12);
    // GPIO33 = ADC1_CHANNEL_5; 12dB (equiv. legacy 11dB) handles up to ~2.69V (linear <=2.45V)
    adc1_config_channel_atten(ADC1_CHANNEL_5, ADC_ATTEN_DB_12);
    esp_adc_cal_characterize(ADC_UNIT_1, ADC_ATTEN_DB_12, ADC_WIDTH_BIT_12, 1100, &g_adc_chars);

    // Seed initial reading
    uint32_t mv = esp_adc_cal_raw_to_voltage(adc1_get_raw(ADC1_CHANNEL_5), &g_adc_chars);
    g_vbat_filtered = (static_cast<float>(mv) / 1000.0f) * DIVIDER_GAIN;
}

void updateBatteryMonitor(uint32_t now_ms) {
    if (now_ms - g_last_sample_ms < 50) return;
    g_last_sample_ms = now_ms;

    uint32_t sum_raw = 0;
    for (int i = 0; i < 8; ++i) {
        sum_raw += static_cast<uint32_t>(adc1_get_raw(ADC1_CHANNEL_5));
    }
    uint32_t mv = esp_adc_cal_raw_to_voltage(sum_raw / 8, &g_adc_chars);
    float v_inst = (static_cast<float>(mv) / 1000.0f) * DIVIDER_GAIN;

    // Ignore spurious 0V reads if USB-only bench testing without LiPo connected
    if (v_inst < 2.0f) return;

    g_vbat_filtered = 0.85f * g_vbat_filtered + 0.15f * v_inst;

    if (!g_cutoff_active) {
        if (g_vbat_filtered < VBAT_CUTOFF_V) {
            if (g_below_cutoff_since_ms == 0) g_below_cutoff_since_ms = now_ms;
            if (now_ms - g_below_cutoff_since_ms >= CUTOFF_HOLD_MS) {
                g_cutoff_active = true;
            }
        } else {
            g_below_cutoff_since_ms = 0;
        }
    } else if (g_vbat_filtered > VBAT_RECOVER_V) {
        g_cutoff_active = false;
        g_below_cutoff_since_ms = 0;
    }
}

float getBatteryVoltage() { return g_vbat_filtered; }
bool isBatteryLowWarn() { return g_vbat_filtered < VBAT_WARN_V; }
bool isBatteryCutoffActive() { return g_cutoff_active; }
