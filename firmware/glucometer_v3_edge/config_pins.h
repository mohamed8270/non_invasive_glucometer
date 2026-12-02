#pragma once
/*
 * V3.0 Custom Hardware Configuration & Pin Map
 * Matches: hardware/glucometer_v3/build_glucometer_kicad.py & custom_circuit_diagram.svg
 */

#include <Arduino.h>

// Optical TDM Emitter Control Pins (drive 2N2222A+BC547 constant-current sinks)
constexpr uint8_t PIN_TDM_660  = 4;
constexpr uint8_t PIN_TDM_940  = 5;
constexpr uint8_t PIN_TDM_1450 = 6;

// ADS1115 16-bit ADC + I2C OLED Bus
constexpr uint8_t PIN_ADC_RDY  = 7;
constexpr uint8_t PIN_I2C_SDA  = 8;
constexpr uint8_t PIN_I2C_SCL  = 9;
constexpr uint8_t ADS1115_ADDR = 0x48;
constexpr uint8_t OLED_ADDR    = 0x3C;

// MicroSD SPI Bus
constexpr uint8_t PIN_SD_CS    = 10;
constexpr uint8_t PIN_SD_MOSI  = 11;
constexpr uint8_t PIN_SD_CLK   = 12;
constexpr uint8_t PIN_SD_MISO  = 13;

// Standalone Local User Controls & Feedback
constexpr uint8_t PIN_BTN_MEASURE   = 14;
constexpr uint8_t PIN_BTN_CALIBRATE = 15;
constexpr uint8_t PIN_BTN_MODE      = 16;
constexpr uint8_t PIN_BUZZER        = 17;

// Analog Front-End Constants (3.3V isolated AVDD, 1.65V virtual ground)
constexpr float AVDD_VOLTS          = 3.300f;
constexpr float VREF_VIRTUAL_GROUND = 1.650f;
constexpr float ADS1115_LSB_VOLTS   = 4.096f / 32768.0f; // PGA +/-4.096V covers 0..3.3V cleanly

// NTC 10k (Beta = 3950) Steinhart-Hart Constants with R10 = 10k 0.1% upper leg
constexpr float NTC_R_SERIES = 10000.0f;
constexpr float NTC_R0       = 10000.0f;
constexpr float NTC_BETA     = 3950.0f;
constexpr float NTC_T0_K     = 298.15f; // 25.0 C

// FSR-402 Force Acceptance Gate (Volts on AIN2) — prevents air gaps & capillary blanching
constexpr float FORCE_MIN_VOLTS = 0.45f;
constexpr float FORCE_MAX_VOLTS = 2.35f;

// TDM Frame Timing
// ADS1115 @ 860 SPS takes ~1.16 ms/conversion; 2000 us slot gives settled LED + ADC read
constexpr uint32_t TDM_SETTLE_US   = 500;
constexpr uint16_t WINDOW_SAMPLES  = 500; // ~6.0 seconds at ~83 Hz effective multi-wavelength frame rate
