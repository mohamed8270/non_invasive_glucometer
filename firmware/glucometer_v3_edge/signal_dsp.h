#pragma once
/*
 * Signal Processing, Digital Lock-In Subtraction, PPG Extraction & SQI Gate
 */

#include <math.h>
#include "config_pins.h"
#include "model_weights.h"

struct OpticalSample {
  float v660;   // Dark-subtracted volts (LED_ON - DARK)
  float v940;   // Dark-subtracted volts (LED_ON - DARK)
  float v1450;  // Dark-subtracted volts (LED_ON - DARK)
  float dark;   // Baseline ambient/dark TIA output (V)
  float forceV; // FSR-402 contact voltage (V)
  float tempC;  // Skin surface temperature (C)
};

struct WindowFeatures {
  float x[EDGE_NUM_FEATURES];
  float heartRateBpm;
  float sqiPercent;
  float meanForceV;
  float meanTempC;
  bool  forceValid;
  bool  sqiValid;
};

// Simple 1st-order IIR DC tracker + 0.5-10 Hz AC estimator per channel
struct ChannelAccumulator {
  double sumDc = 0.0;
  double sumSqAc = 0.0;
  float  dcTracker = 0.0f;
  float  prevAc = 0.0f;
  int    count = 0;
  int    zeroCrossings = 0;

  void reset() {
    sumDc = 0.0;
    sumSqAc = 0.0;
    dcTracker = 0.0f;
    prevAc = 0.0f;
    count = 0;
    zeroCrossings = 0;
  }

  void push(float v) {
    if (count == 0) {
      dcTracker = v;
    } else {
      // ~0.5 Hz DC tracking at ~83 Hz sample rate (alpha = 0.036)
      dcTracker = 0.964f * dcTracker + 0.036f * v;
    }
    float ac = v - dcTracker;
    sumDc += (double)v;
    sumSqAc += (double)(ac * ac);
    if (count > 5 && prevAc <= 0.0f && ac > 0.0f) {
      zeroCrossings++;
    }
    prevAc = ac;
    count++;
  }

  float meanDc() const {
    return (count > 0) ? (float)(sumDc / count) : 0.001f;
  }

  float acRms() const {
    return (count > 0) ? sqrtf((float)(sumSqAc / count)) : 0.0f;
  }
};

inline float computeNtcTempC(float vTemp) {
  float clamped = fminf(fmaxf(vTemp, 0.05f), AVDD_VOLTS - 0.05f);
  // Divider: AVDD_3V3 -- R10(10k) -- V_T -- NTC1 -- AGND
  float rNtc = NTC_R_SERIES * (clamped / (AVDD_VOLTS - clamped));
  float invT = (1.0f / NTC_T0_K) + (1.0f / NTC_BETA) * logf(rNtc / NTC_R0);
  return (1.0f / invT) - 273.15f;
}

inline float predictGlucoseMgDl(const WindowFeatures& wf, float personalBiasOffset) {
  float z[EDGE_NUM_FEATURES];
  for (int i = 0; i < EDGE_NUM_FEATURES; ++i) {
    float sd = (fabsf(EDGE_FEAT_STD[i]) > 1e-6f) ? EDGE_FEAT_STD[i] : 1.0f;
    z[i] = (wf.x[i] - EDGE_FEAT_MEAN[i]) / sd;
  }

#if EDGE_USE_MLP
  float pred = EDGE_B2;
  for (int h = 0; h < EDGE_MLP_HIDDEN; ++h) {
    float acc = EDGE_B1[h];
    for (int i = 0; i < EDGE_NUM_FEATURES; ++i) {
      acc += z[i] * EDGE_W1[i][h];
    }
    float act = (acc > 0.0f) ? acc : 0.0f; // ReLU
    pred += act * EDGE_W2[h];
  }
#else
  float pred = EDGE_LINEAR_BIAS;
  for (int i = 0; i < EDGE_NUM_FEATURES; ++i) {
    pred += z[i] * EDGE_LINEAR_WEIGHTS[i];
  }
#endif

  pred += personalBiasOffset;
  return fminf(fmaxf(pred, 40.0f), 500.0f);
}
