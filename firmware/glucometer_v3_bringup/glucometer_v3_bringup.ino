/*
 * glucometer_v3_bringup.ino — Dual-Target Optical Bench Bring-Up Firmware
 * =========================================================================
 * Supports BOTH:
 *   - ESP8266 (NodeMCU / D1 Mini) bench prototype from V2.0 parts
 *   - ESP32-S3 (V3.0 target MCU)
 *
 * Cycles Time-Division Multiplexed (TDM) slots:
 *   DARK -> 660 nm -> DARK -> 940 nm -> DARK -> 1450 nm (ESP32-S3 / optional)
 * and prints CSV lines at 115200 baud for oscilloscope/Python inspection:
 *   ms,dark_v,v660_delta,v940_delta,v1450_delta,force_v,temp_c
 *
 * SAFETY NOTICE:
 * Experimental R&D bench capture tool ONLY. NOT for clinical diagnosis or
 * insulin dosing.
 */

#include <Arduino.h>
#include <Wire.h>
#include <Adafruit_ADS1X15.h>

// ---------------------------------------------------------------------------
// Board-Specific Pin Mapping
// ---------------------------------------------------------------------------
#if defined(ESP8266)
  #define PIN_I2C_SDA   D2   // GPIO4
  #define PIN_I2C_SCL   D1   // GPIO5
  #define PIN_LED_660   D5   // GPIO14 -> 10k base resistor -> NPN driver or LED
  #define PIN_LED_940   D6   // GPIO12 -> IR-333A (940 nm) driver
  #define PIN_LED_1450  -1   // Not connected on minimal ESP8266 bench test
  #define TARGET_BOARD  "ESP8266"
#elif defined(ARDUINO_ARCH_ESP32) || defined(ESP32)
  #define PIN_I2C_SDA   8
  #define PIN_I2C_SCL   9
  #define PIN_LED_660   4    // Q1 driver (660 nm)
  #define PIN_LED_940   5    // Q3 driver (940 nm)
  #define PIN_LED_1450  6    // Q5 driver (1450 nm SWIR)
  #define TARGET_BOARD  "ESP32-S3"
#else
  #error "Unsupported board: select ESP8266 or ESP32-S3."
#endif

// ---------------------------------------------------------------------------
// Hardware Configuration (ADS1115 @ 0x48, GAIN_ONE = +/-4.096 V)
// ---------------------------------------------------------------------------
static constexpr uint8_t  ADS_ADDR           = 0x48;
static constexpr float    ADS_LSB_V          = 0.000125f;  // 4.096 V / 32768
static constexpr uint16_t LED_SETTLE_US      = 800;        // Wait after switching LED
static constexpr float    NTC_R_FIXED        = 10000.0f;   // 10k divider
static constexpr float    NTC_BETA           = 3950.0f;
static constexpr float    NTC_T0_K           = 298.15f;    // 25 C
static constexpr float    V_REF_3V3          = 3.30f;

Adafruit_ADS1115 ads;
bool ads_ready = false;

static void all_leds_off() {
  digitalWrite(PIN_LED_660, LOW);
  digitalWrite(PIN_LED_940, LOW);
  if (PIN_LED_1450 >= 0) {
    digitalWrite(PIN_LED_1450, LOW);
  }
}

static float read_ads_volts(uint8_t channel) {
  int16_t raw = ads.readADC_SingleEnded(channel);
  return static_cast<float>(raw) * ADS_LSB_V;
}

static float estimate_ntc_temp_c(float ntc_v) {
  if (ntc_v <= 0.05f || ntc_v >= (V_REF_3V3 - 0.05f)) {
    return 33.0f;  // Fallback when NTC thermistor is not attached on breadboard
  }
  float r_ntc = NTC_R_FIXED * ntc_v / (V_REF_3V3 - ntc_v);
  float inv_t = (1.0f / NTC_T0_K) + (1.0f / NTC_BETA) * logf(r_ntc / NTC_R_FIXED);
  return (1.0f / inv_t) - 273.15f;
}

void setup() {
  Serial.begin(115200);
  delay(250);

  pinMode(PIN_LED_660, OUTPUT);
  pinMode(PIN_LED_940, OUTPUT);
  if (PIN_LED_1450 >= 0) {
    pinMode(PIN_LED_1450, OUTPUT);
  }
  all_leds_off();

  Wire.begin(PIN_I2C_SDA, PIN_I2C_SCL);
  Wire.setClock(400000);

  ads_ready = ads.begin(ADS_ADDR, &Wire);
  if (ads_ready) {
    ads.setGain(GAIN_ONE);               // +/- 4.096 V full-scale
    ads.setDataRate(RATE_ADS1115_860SPS); // Max ADS1115 rate (~1.16 ms/conversion)
  } else {
    Serial.println("# WARN: ADS1115 not found at 0x48; falling back to A0 stub.");
  }

  Serial.print("# BOARD=");
  Serial.println(TARGET_BOARD);
  Serial.println("# NOTICE: Experimental optical R&D capture only. NOT for clinical/insulin use.");
  Serial.println("ms,dark_v,v660_delta,v940_delta,v1450_delta,force_v,temp_c");
}

void loop() {
  const unsigned long now_ms = millis();

  if (!ads_ready) {
    // Minimal breadboard fallback if user temporarily tests MCP6002 -> MCU A0
    float v_dark = 1.65f;
    all_leds_off();
    delayMicroseconds(LED_SETTLE_US);
#if defined(ESP8266)
    v_dark = analogRead(A0) * (3.30f / 1023.0f);
#endif
    digitalWrite(PIN_LED_940, HIGH);
    delayMicroseconds(LED_SETTLE_US);
    float v_940 = v_dark;
#if defined(ESP8266)
    v_940 = analogRead(A0) * (3.30f / 1023.0f);
#endif
    all_leds_off();
    Serial.printf("%lu,%.5f,0.00000,%.5f,0.00000,0.00000,33.00\n",
                  now_ms, v_dark, max(0.0f, v_940 - v_dark));
    delay(10);
    return;
  }

  // Slot 0: Dark baseline (AIN0 = BPW34/MCP6002 TIA output)
  all_leds_off();
  delayMicroseconds(LED_SETTLE_US);
  const float dark_0 = read_ads_volts(0);

  // Slot 1: 660 nm LED
  digitalWrite(PIN_LED_660, HIGH);
  delayMicroseconds(LED_SETTLE_US);
  const float raw_660 = read_ads_volts(0);
  digitalWrite(PIN_LED_660, LOW);

  // Slot 2: Inter-pulse dark baseline (suppresses 50/60 Hz ambient drift)
  delayMicroseconds(LED_SETTLE_US);
  const float dark_1 = read_ads_volts(0);

  // Slot 3: 940 nm NIR LED
  digitalWrite(PIN_LED_940, HIGH);
  delayMicroseconds(LED_SETTLE_US);
  const float raw_940 = read_ads_volts(0);
  digitalWrite(PIN_LED_940, LOW);

  // Slot 4: 1450 nm SWIR LED (AIN1 = FGA-10 InGaAs TIA, if populated)
  float v1450_delta = 0.0f;
  if (PIN_LED_1450 >= 0) {
    delayMicroseconds(LED_SETTLE_US);
    const float dark_swir = read_ads_volts(1);
    digitalWrite(PIN_LED_1450, HIGH);
    delayMicroseconds(LED_SETTLE_US);
    const float raw_1450 = read_ads_volts(1);
    digitalWrite(PIN_LED_1450, LOW);
    v1450_delta = raw_1450 - dark_swir;
  }

  // Auxiliary channels: AIN2 = FSR402 force voltage, AIN3 = NTC thermistor
  const float force_v = read_ads_volts(2);
  const float temp_c = estimate_ntc_temp_c(read_ads_volts(3));

  const float dark_avg = 0.5f * (dark_0 + dark_1);
  const float v660_delta = raw_660 - dark_avg;
  const float v940_delta = raw_940 - dark_1;

  Serial.printf("%lu,%.5f,%.5f,%.5f,%.5f,%.4f,%.2f\n",
                now_ms, dark_avg, v660_delta, v940_delta, v1450_delta, force_v, temp_c);
}
