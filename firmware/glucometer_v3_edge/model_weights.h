#pragma once
/*
 * Auto-exported / baseline Edge-AI model parameters for ESP32-S3 local inference.
 * Overwritten automatically by: ml_pipeline/train_loso_and_export.py
 *
 * Feature vector x[8]:
 *   [0] ln(dc_660 / dc_940)         - Vis/NIR scattering ratio
 *   [1] ln(dc_1450 / dc_940)        - SWIR water-hydration normalization ratio
 *   [2] pi_660  (AC_rms / DC)       - 660 nm perfusion index
 *   [3] pi_940  (AC_rms / DC)       - 940 nm perfusion index
 *   [4] pi_1450 (AC_rms / DC)       - 1450 nm perfusion index
 *   [5] ac_ratio_660_940            - Pulsatile hemoglobin/glucose modulation ratio
 *   [6] skin_temp_c                 - NTC skin temperature (C)
 *   [7] contact_force_v             - FSR-402 contact pressure (V)
 */

constexpr int EDGE_NUM_FEATURES = 8;

// Placeholder z-score normalization (replaced by Python LOSO training export)
constexpr float EDGE_FEAT_MEAN[EDGE_NUM_FEATURES] = {
    0.0f, 0.0f, 0.015f, 0.020f, 0.010f, 0.75f, 32.5f, 1.25f
};
constexpr float EDGE_FEAT_STD[EDGE_NUM_FEATURES] = {
    1.0f, 1.0f, 0.010f, 0.012f, 0.008f, 0.25f, 2.5f, 0.45f
};

// Placeholder linear/Huber weights (mg/dL) until calibrated on community dataset
constexpr float EDGE_LINEAR_WEIGHTS[EDGE_NUM_FEATURES] = {
    12.0f, -18.0f, 4.5f, 9.0f, -6.0f, 5.0f, -2.5f, 1.0f
};
constexpr float EDGE_LINEAR_BIAS = 105.0f;

// Set to 1 once train_loso_and_export.py exports a trained 2-layer MLP
#define EDGE_USE_MLP 0
#if EDGE_USE_MLP
constexpr int EDGE_MLP_HIDDEN = 16;
constexpr float EDGE_W1[EDGE_NUM_FEATURES][EDGE_MLP_HIDDEN] = {{0}};
constexpr float EDGE_B1[EDGE_MLP_HIDDEN] = {0};
constexpr float EDGE_W2[EDGE_MLP_HIDDEN] = {0};
constexpr float EDGE_B2 = 105.0f;
#endif
