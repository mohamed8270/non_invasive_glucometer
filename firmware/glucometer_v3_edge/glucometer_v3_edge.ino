/*
 * Non-Invasive Glucometer V3.0 — Standalone Edge-AI Firmware (ESP32-S3)
 *
 * Hardware Architecture (matches custom_circuit_diagram.svg & build_glucometer_kicad.py):
 *   - 3-Wavelength TDM Constant-Current Emitters: 660 nm, 940 nm, 1450 nm
 *   - Dual-Band Photodiode TIAs: BPW34 (AIN0) + FGA-10 InGaAs (AIN1)
 *   - Confounder Sensors: FSR-402 Force (AIN2) + 10k NTC Skin Temp (AIN3)
 *   - 16-bit ADS1115 ADC (I2C 0x48 @ 860 SPS) + 1.3" SH1106/SSD1306 OLED (0x3C)
 *   - MicroSD SPI Raw Waveform Logger (anonymized subj_id) + Local Edge-AI Inference
 *
 * SAFETY NOTICE: Screening & research prototype ONLY. NOT for clinical diagnosis
 * or insulin dosing decisions.
 */

#include <Wire.h>
#include <SPI.h>
#include <SD.h>
#include <Preferences.h>
#include <Adafruit_ADS1X15.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>

#include "config_pins.h"
#include "signal_dsp.h"

Adafruit_ADS1115 ads;
Adafruit_SSD1306 display(128, 64, &Wire, -1);
Preferences prefs;

enum class DeviceMode {
  MEASURE_PREDICT = 0,
  RAW_DATA_LOGGER = 1
};

DeviceMode currentMode = DeviceMode::MEASURE_PREDICT;
float personalBiasOffset = 0.0f;
uint16_t subjectCounter = 1;
bool sdReady = false;

void allLedsOff() {
  digitalWrite(PIN_TDM_660, LOW);
  digitalWrite(PIN_TDM_940, LOW);
  digitalWrite(PIN_TDM_1450, LOW);
}

float readAdsVoltsSingle(uint8_t channel) {
  int16_t raw = ads.readADC_SingleEnded(channel);
  return (float)raw * ADS1115_LSB_VOLTS;
}

float sampleLedMinusDark(uint8_t ledPin, uint8_t adcChannel, float& outDark) {
  allLedsOff();
  delayMicroseconds(TDM_SETTLE_US);
  outDark = readAdsVoltsSingle(adcChannel);

  digitalWrite(ledPin, HIGH);
  delayMicroseconds(TDM_SETTLE_US);
  float vOn = readAdsVoltsSingle(adcChannel);
  digitalWrite(ledPin, LOW);

  float delta = vOn - outDark;
  return (delta > 0.0001f) ? delta : 0.0001f;
}

OpticalSample acquireTdmFrame() {
  OpticalSample s{};
  float d1 = 0.0f, d2 = 0.0f, d3 = 0.0f;
  s.v660   = sampleLedMinusDark(PIN_TDM_660,  0, d1); // BPW34 on AIN0
  s.v940   = sampleLedMinusDark(PIN_TDM_940,  0, d2); // BPW34 on AIN0
  s.v1450  = sampleLedMinusDark(PIN_TDM_1450, 1, d3); // FGA-10 on AIN1
  s.dark   = 0.5f * (d1 + d2);
  s.forceV = readAdsVoltsSingle(2);                   // FSR-402 on AIN2
  s.tempC  = computeNtcTempC(readAdsVoltsSingle(3));  // 10k NTC on AIN3
  return s;
}

void beepDone(uint16_t durationMs = 80) {
  digitalWrite(PIN_BUZZER, HIGH);
  delay(durationMs);
  digitalWrite(PIN_BUZZER, LOW);
}

void drawStatusScreen(const char* line1, const char* line2, const char* line3 = "") {
  display.clearDisplay();
  display.setTextSize(1);
  display.setTextColor(SSD1306_WHITE);
  display.setCursor(0, 0);
  display.println(F("GLUCOMETER V3 EDGE-AI"));
  display.drawLine(0, 10, 127, 10, SSD1306_WHITE);
  display.setCursor(0, 16);
  display.println(line1);
  display.setCursor(0, 30);
  display.println(line2);
  display.setCursor(0, 44);
  display.println(line3);
  display.setCursor(0, 56);
  display.print(F("SCREENING USE ONLY"));
  display.display();
}

WindowFeatures captureAndExtractWindow(bool logToSdAndSerial) {
  ChannelAccumulator ch660, ch940, ch1450;
  double sumForce = 0.0, sumTemp = 0.0;
  int validForceCount = 0;

  File logFile;
  char subjId[16];
  snprintf(subjId, sizeof(subjId), "subj_%03u", subjectCounter);

  if (logToSdAndSerial && sdReady) {
    char fname[32];
    snprintf(fname, sizeof(fname), "/%s.csv", subjId);
    logFile = SD.open(fname, FILE_APPEND);
    if (logFile && logFile.size() == 0) {
      logFile.println("subj_id,ms,v660,v940,v1450,dark,force_v,temp_c");
    }
  }

  uint32_t tStart = millis();
  for (uint16_t k = 0; k < WINDOW_SAMPLES; ++k) {
    OpticalSample s = acquireTdmFrame();
    ch660.push(s.v660);
    ch940.push(s.v940);
    ch1450.push(s.v1450);
    sumForce += s.forceV;
    sumTemp  += s.tempC;
    if (s.forceV >= FORCE_MIN_VOLTS && s.forceV <= FORCE_MAX_VOLTS) {
      validForceCount++;
    }

    if (logToSdAndSerial) {
      Serial.printf("%s,%lu,%.5f,%.5f,%.5f,%.5f,%.3f,%.2f\n",
                    subjId, (unsigned long)(millis() - tStart),
                    s.v660, s.v940, s.v1450, s.dark, s.forceV, s.tempC);
      if (logFile) {
        logFile.printf("%s,%lu,%.5f,%.5f,%.5f,%.5f,%.3f,%.2f\n",
                       subjId, (unsigned long)(millis() - tStart),
                       s.v660, s.v940, s.v1450, s.dark, s.forceV, s.tempC);
      }
    }

    if (k % 50 == 0) {
      char prog[24], fbuf[24];
      snprintf(prog, sizeof(prog), "Sampling: %u%%", (unsigned)(100 * k / WINDOW_SAMPLES));
      if (s.forceV < FORCE_MIN_VOLTS) snprintf(fbuf, sizeof(fbuf), "PRESS FIRMER");
      else if (s.forceV > FORCE_MAX_VOLTS) snprintf(fbuf, sizeof(fbuf), "PRESS LIGHTER");
      else snprintf(fbuf, sizeof(fbuf), "HOLD STEADY %.1fC", s.tempC);
      drawStatusScreen(prog, fbuf, subjId);
    }
  }
  if (logFile) logFile.close();

  uint32_t elapsedMs = millis() - tStart;
  float dc660  = ch660.meanDc();
  float dc940  = ch940.meanDc();
  float dc1450 = ch1450.meanDc();
  float pi660  = ch660.acRms()  / dc660;
  float pi940  = ch940.acRms()  / dc940;
  float pi1450 = ch1450.acRms() / dc1450;

  WindowFeatures wf{};
  wf.x[0] = logf(dc660 / dc940);
  wf.x[1] = logf(dc1450 / dc940);
  wf.x[2] = pi660;
  wf.x[3] = pi940;
  wf.x[4] = pi1450;
  wf.x[5] = (pi940 > 1e-5f) ? (pi660 / pi940) : 1.0f;
  wf.meanTempC  = (float)(sumTemp / WINDOW_SAMPLES);
  wf.meanForceV = (float)(sumForce / WINDOW_SAMPLES);
  wf.x[6] = wf.meanTempC;
  wf.x[7] = wf.meanForceV;

  float forceFrac = (float)validForceCount / (float)WINDOW_SAMPLES;
  wf.forceValid = (forceFrac >= 0.80f);
  wf.heartRateBpm = (elapsedMs > 0) ? ((float)ch940.zeroCrossings * 60000.0f / (float)elapsedMs) : 0.0f;
  bool hrPlausible = (wf.heartRateBpm >= 40.0f && wf.heartRateBpm <= 160.0f);
  wf.sqiPercent = 100.0f * (0.6f * forceFrac + (hrPlausible ? 0.4f : 0.0f));
  wf.sqiValid = wf.forceValid && hrPlausible && (pi940 > 0.001f);
  return wf;
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_TDM_660, OUTPUT);
  pinMode(PIN_TDM_940, OUTPUT);
  pinMode(PIN_TDM_1450, OUTPUT);
  pinMode(PIN_BUZZER, OUTPUT);
  pinMode(PIN_BTN_MEASURE, INPUT_PULLUP);
  pinMode(PIN_BTN_CALIBRATE, INPUT_PULLUP);
  pinMode(PIN_BTN_MODE, INPUT_PULLUP);
  allLedsOff();

  Wire.begin(PIN_I2C_SDA, PIN_I2C_SCL);
  Wire.setClock(400000);

  display.begin(SSD1306_SWITCHCAPVCC, OLED_ADDR);
  if (!ads.begin(ADS1115_ADDR, &Wire)) {
    drawStatusScreen("ERROR: ADS1115", "Check I2C 0x48", "Halted.");
    for (;;) delay(1000);
  }
  ads.setGain(GAIN_ONE); // +/-4.096V
  ads.setDataRate(RATE_ADS1115_860SPS);

  SPI.begin(PIN_SD_CLK, PIN_SD_MISO, PIN_SD_MOSI, PIN_SD_CS);
  sdReady = SD.begin(PIN_SD_CS);

  prefs.begin("gluco_v3", false);
  personalBiasOffset = prefs.getFloat("bias", 0.0f);
  subjectCounter     = prefs.getUShort("subj", 1);

  drawStatusScreen("READY (Place Finger)", "BTN1: Measure", sdReady ? "SD: OK" : "SD: Serial Only");
}

void loop() {
  if (digitalRead(PIN_BTN_MODE) == LOW) {
    delay(200);
    currentMode = (currentMode == DeviceMode::MEASURE_PREDICT)
                      ? DeviceMode::RAW_DATA_LOGGER
                      : DeviceMode::MEASURE_PREDICT;
    drawStatusScreen(
        currentMode == DeviceMode::MEASURE_PREDICT ? "Mode: EDGE-AI" : "Mode: RAW LOGGER",
        "Press BTN1 to start");
    delay(400);
  }

  if (digitalRead(PIN_BTN_MEASURE) == LOW) {
    delay(150);
    bool logRaw = (currentMode == DeviceMode::RAW_DATA_LOGGER);
    WindowFeatures wf = captureAndExtractWindow(logRaw);
    beepDone();

    if (!wf.sqiValid) {
      char err[24];
      snprintf(err, sizeof(err), "SQI %.0f%% F=%.2fV", wf.sqiPercent, wf.meanForceV);
      drawStatusScreen("LOW SIGNAL QUALITY", err, "Retry steady finger");
    } else {
      float estMgDl = predictGlucoseMgDl(wf, personalBiasOffset);
      char l1[24], l2[24], l3[24];
      snprintf(l1, sizeof(l1), "Est: %.0f mg/dL", estMgDl);
      snprintf(l2, sizeof(l2), "HR:%.0f T:%.1fC", wf.heartRateBpm, wf.meanTempC);
      snprintf(l3, sizeof(l3), "SQI:%.0f%% %s", wf.sqiPercent, logRaw ? "LOGGED" : "");
      drawStatusScreen(l1, l2, l3);
      Serial.printf("RESULT,est_mg_dl=%.1f,hr=%.1f,temp=%.2f,force=%.2f,sqi=%.0f\n",
                    estMgDl, wf.heartRateBpm, wf.meanTempC, wf.meanForceV, wf.sqiPercent);
    }
    if (logRaw) {
      subjectCounter++;
      prefs.putUShort("subj", subjectCounter);
    }
    delay(500);
  }

  if (digitalRead(PIN_BTN_CALIBRATE) == LOW) {
    delay(200);
    // Allows resetting personal bias offset to 0; USB serial "BIAS:<float>" sets few-shot calibration
    personalBiasOffset = 0.0f;
    prefs.putFloat("bias", personalBiasOffset);
    drawStatusScreen("Bias Reset: 0.0", "Send BIAS:<val> USB", "for 1-pt calib");
    delay(600);
  }

  if (Serial.available()) {
    String cmd = Serial.readStringUntil('\n');
    cmd.trim();
    if (cmd.startsWith("BIAS:")) {
      personalBiasOffset = cmd.substring(5).toFloat();
      prefs.putFloat("bias", personalBiasOffset);
      Serial.printf("OK,bias=%.2f\n", personalBiasOffset);
    }
  }
}
