# Project Context: Non-Invasive Glucometer (SIH 2022 -> Community Prototype)

## 1. Project Evolution & Vision
- **Origin (`non_invasive_glucometer_1_0`, 2022–2023):** Built for **Smart India Hackathon (SIH) 2022 — Senior Hardware Edition** (Problem Statement `DA1064`, Ministry/Org: Department of Science & Technology, Grand Finale at SRM Institute of Science and Technology, August 25–29, 2022). None of the competing teams won the prize due to clinical accuracy limitations under real-world testing.
- **Intermediate R&D (`non_invasive_glucometer_2_0`, Jan–Dec 2026):** Initial modernization plan exploring ESP32/ESP8266, 16-bit ADC (`ADS1115`), `BPW34` photodiode + `MCP6002` TIA/LPF analog front-end, `HW-493` 650 nm red laser + linear polarizers, and offloading ML inference (DWT + XGBoost/1D-CNN) to a Flutter mobile app.
- **Current Goal:** Act as an applied research & engineering platform to overcome the optical/hardware bottlenecks using 2024–2026 peer-reviewed science, collect clean calibrated datasets, and build an accurate, safe, community-deployable **screening & wellness prototype** (while strictly respecting medical safety boundaries and ISO 15197 / Clarke Error Grid validation).

---

## 2. Complete Repository Analysis

### A. `non_invasive_glucometer_1_0/` (SIH 2022 Prototype & Literature)

#### Hardware & Firmware (`*.ino`, `*.h`, `*.stl`)
- **`final_result/glucose/glucose.ino`** (and duplicate text in `code_1.docx`, `code.txt` [which is actually a `.docx` file renamed `.txt`]):
  - Uses `MAX30100_PulseOximeter` (`Wire.h` I2C) + 16x2 `LiquidCrystal` display.
  - Note: Actually reads `pox.getHeartRate()` and `pox.getSpO2() + 20` and prints them formatted as `*BloodGlucose:HR/SpO2 mg/dl#` (a hackathon-stage proxy/placeholder; variable `oc` is never incremented inside the `if (millis() - tsLastReport > REPORTING_PERIOD_MS)` block in the saved file).
- **`ncs_final/ncs_final.ino`** & **`non_invasive_glucometer_2_0/ncs_final/ncs_final.ino`**:
  - Uses `PulseSensorPlayground` on analog pin `A1` + 16x2 LCD + `SoftwareSerial(2, 3)` to send readings to ESP8266.
  - `2.0/ncs_final/ncs_final.ino` adds `analogRead(A0)` (`NC=`) alongside `PulseSensor` (`GL:`), matching the prototype photo (`proto_type_1.jpg`) showing `GL: 85.00` and `NC=0.000` (nerve conductivity / EMG + glucose attempt).
- **`4_dat_iot_serial/4_dat_iot_serial.ino`** & **`final_result/iot/iot.ino`**:
  - ESP8266 (`ESP8266WiFi.h` + `ThingSpeak.h`) firmware reading `;val1:val2:val3:val4` over `Serial` (9600 baud) and uploading to ThingSpeak every 20 seconds.
  - Note: Contains an indexing bug (`Index4` overwritten twice, `Index5` uninitialized) and includes `secrets.h` (which is **gitignored**).
- **`swapnil/c1/c1.ino`**, **`swapnil/c2/c2.ino`**, **`swapnil/code_main_copy/code_main_copy.ino`**:
  - Alternate `GlucoQ` LCD sketches using linear calibration equations on analog pin `A5`/`A1`:
    - `c1.ino`: `v = (sensorValue * 5) / 1024; g = (309.53 * v) - 403.49` (10 samples averaged).
    - `c2.ino`: `g = (v - 2.4223) / 0.0001`.
    - `code_main_copy.ino`: incomplete `PulseSensorPlayground` loop where `g` is uninitialized.
- **`robot_dust_bin/robot_dust_bin.ino`**:
  - Unrelated Bluetooth-controlled robot/servo/metal-detector Arduino sketch accidentally saved in the 1.0 archive; left as-is for archival completeness.
- **3D Models & Design Assets:**
  - `gla.stl`, `gla1_1.stl`: 3D-printable enclosure/finger-clip STL meshes.
  - `circuit_d1.ai`, `circuit_d1.jpg`, `ss_circuit.jpg`, `ss2.jpg`, `a1.jpeg`, `a2.jpeg` (Lumisense Technologies `LM358P` conditioning PCB), `s1.jpeg`, `s2.jpeg` (940 nm `IR-333A` LED + `FGA-10` photodiode perfboard), `proto_type_1.jpg`, `proto_type_2.jpg`, `final_result/photo1.jpg`, `thinkspeak.jpg`, `glucothumb.jpg`.

#### Technical Specifications, Costing & Calibration Data
- **`q1_spec.docx`**:
  - **Emitter:** `IR-333A` (940 nm peak, 20 deg viewing angle, blue lens, 100 mA max, 1.8 V max, 5 mm).
  - **Detector:** `FGA-10` InGaAs photodiode (800–1800 nm, 5 V reverse, 80 pF, 10 ns fall time).
  - **Secondary Sensor:** EMG muscle sensor (55 mm, +5 V DC, 0–20 Hz) intended for diabetic neuropathy / nerve conductivity screening.
  - **Signal Conditioning:** `LM358` op-amp + discrete RC filter/gain resistors (100 Ω to 2.2 MΩ), 0.1 µF & 1 µF caps, 10 kΩ trimmer pot (`3386`), processed by Arduino Uno (`ATmega328P`, 10-bit ADC).
- **`cost_estimation.xlsx`** & **`final_result/cost_estimation.xlsx`**:
  - Prototype BOM cost: **Rs. 1,723** (Arduino Uno Rs. 800, Photodiode Rs. 90, IR TX Rs. 30, LCD Rs. 114, NodeMCU Rs. 189, passives/LM358/pot Rs. 71, Adapter Rs. 120, PCB Rs. 89, wires Rs. 120, case Rs. 100).
  - Product BOM target: **Rs. 943** (bare ATmega328P + WiFi module).
- **`validation.xlsx`** (Safe, anonymized Voltage-to-Glucose calibration table):
  - `Voltage 1` (337–1538 mV) vs `Glucose 1` (118–523 mg/dL) and `Voltage 2` (66–249 mV) vs `Glucose 2` (79–160 mg/dL).
- **Experimental Performance (`ppt_exp.pdf` & ignored volunteer sheets):**
  - On 13 Grand Finale validation samples (27–29 Aug 2022), absolute errors ranged from **0.299% to 33.66%**, averaging **~10.06% error (10.3 mg/dL mean difference)** — failing clinical consistency especially post-prandially and across individuals (`asif`: 101 vs 135 mg/dL = 33.66% error; `afrin` in front of evaluators: 92.5 vs 111 mg/dL = 20% error).

#### Reference Literature & Ph.D. Thesis in `1.0`
- **`a_non_invasive.pdf`**: Student project (`42S_BE_1719`, K.L.S. Gogte Institute of Technology) — 900–1100 nm NIR + pulse sensor + `LM324` + `2N3904` + Arduino Uno R3 regression.
- **`arduino_method.pdf`**: Daarani & Kavithamani (CIT Coimbatore, IJLTET) — 940 nm transmission NIR through fingertip, 50 kΩ load, HPF 2.34 Hz / LPF 1.59 kHz, Atmel `SAM3X8E` (Arduino Due), 2nd-order regression, HC-05 Bluetooth Android app.
- **`arduino_with_lm35.pdf`**: Sridevi, Arefin & Ibrahim (Bangladesh J. Med. Phys., 2021) — 940 nm LED + photodiode in-vitro & in-vivo feasibility study.
- **`doc_non_invasive.pdf`**: Jain, Maddila & Joshi (*Optical and Quantum Electronics*, 2019, `doi:10.1007/s11082-019-1766-3`) — Dual-channel NIR spectroscopy + Huber's regression model, reporting $R^2 = 0.9084$, MAD 3.87 mg/dL, MARD 3.25%.
- **`ijet_25252.pdf`**: Suprayitno et al. (*IJET*, 2018) — `MAX30100` + NodeMCU + Firebase IoT (14 subjects, reported 90.3% accuracy, deviations 1.2–39.6 mg/dL).
- **`nir_1.pdf`**: Abith et al. (*IRJMETS*, 2021) — Finger plethysmograph IR estimation.
- **`nir_sensor.pdf`**: Saha (*CSFHS*, 2020) — NIR blood glucose meter study.
- **`non_invasive_blood_glucose_level_monitoring_for_enhancement_using_ml.pdf`**: University of Bahrain B.Sc./thesis (Hajjaj, Jaffar, Mattar, April 2022) — NIR + ML/Fuzzy Logic + Clarke Error Grid evaluation.
- **`raspberry_pi_method.pdf`**: Alarcón-Paredes et al. (*Applied Sciences*, 2019, `doi:10.3390/app9153046`) — Raspberry Pi Zero + Pi Camera + visible red laser in a glove; blue-channel histogram + TensorFlow ANN on Flask microservice; MAE 10.37%, 90.32% in Clarke Zone A.
- **`sundararajan_anna_phd_thesis/sundararajan_anna_phd_01_08_08/*.doc`**: Ph.D. Thesis by **J. Sundararajan** (Anna University Chennai, Aug 2008, supervised by Dr. V. Palanisamy) — *"A Study on Non-Invasive Sensing Techniques for Blood Glucose Quantification"*. Uses **pulsed NIR laser diode + PVdF double-ring piezoelectric photo-acoustic transducer** targeting glycated hemoglobin (HbA1c) & glucose.

#### Privacy-Ignored (`*.gitignore`) Files in `1.0`
- Credentials (`secrets.h`, `secrets.ino`, `iot_key.h`), team BOMs with personal emails/phones (`18372_quantum_hexagons_bom.*`, `sih_2022_bom_form.docx`), certificates & participant ID (`participant_card.pdf`, `sih_certificate.jpg`, `sih_cretficate.pdf`), volunteer glucose spreadsheets with names & ages (`datasheet_29_8_22.xlsx`, `error.xlsx`, `sugar_value.xlsx`), team/evaluator/volunteer photos & standees, and >50 MB `.psd`/`.mp4`/`.pptx` media files.

---

### B. `non_invasive_glucometer_2_0/` (2026 Modernization Notes & Papers)

- **`gemini_non_invasive_glucometer_ai_development.pdf`**: 25-page exported AI planning session proposing:
  - Upgrade from Arduino 10-bit ADC to `ADS1115` 16-bit I2C ADC + `ESP8266` (ordered mismatch instead of ESP32) + `LM2596` buck converter (9 V -> 3.3 V) + `MCP6002` dual op-amp + `BPW34` photodiode + `HW-493` 650 nm red laser + crossed linear polarizers + Flutter app running local TFLite/XGBoost model.
- **`components.txt`**: Lists the intended ESP32 + ADS1115 + MCP6002 + BPW34 + 650 nm laser + linear polarizers + 10 kΩ / 100 kΩ / 1 MΩ + 2.2 nF / 1.1 nF caps + power modules. (Note: Ordered components actually delivered `2.2 uF` and `1.1 uF` instead of `nF`, and `ESP8266` instead of `ESP32`).
- **`basic_circuit_diagram.jpg`**: Block/wiring diagram showing 650 nm laser -> polarizer -> finger -> 90-deg polarizer -> `BPW34` -> `MCP6002` TIA & filter -> `ADS1115` -> `ESP32`.
- **`signal_conditioning_glu.jpg`**, **`transmitter_glu.jpg`**, **`transciever_glu.jpg`**, **`abstract_glu.jpg`**, **`technologies_glu.jpg`**, **`signal_to_noise_glu.jpg`**: Reference schematics and literature figures (including `TL082` + `BPW34s` TIA with `1.68 MΩ || 100 pF` feedback and active LPF, `CA3140E` + `BC557` constant-current NIR LED driver, `BPV10NF`/`TSAL6200`/`TCRT1000` dual transmission+reflectance iGLU diagram, and compact photoacoustic lock-in amplifier abstract).
- **Research Papers in `2.0`:**
  - `iomt_glu.pdf`: Jain, Pancholi & Joshi (*IEEE iSES*, 2019, `doi:10.1109/iSES47678.2019.00034`) — iGLU 940 nm absorption + reflectance (`BPV10NF`/`TSAL6200` + `TCRT1000`), coherent RMS calibration, Matern 5/2 GPR; MAD 5.82 mg/dL, MARD 5.20%, RMSE 7.50 mg/dL.
  - `filters_and_noise_cancellation_glu.pdf`: Prawiroredjo et al. (*IOP Conf. Ser.: Mater. Sci. Eng.*, 2019, `doi:10.1088/1757-899X/532/1/012010`) — 1450 nm LED + TIA + 50 Hz notch + LPF (<100 mV AC noise).
  - `rf_and_nir_mm_wave_glu.pdf`: Cano-Garcia et al. (*Sensors*, 2021, `doi:10.3390/s21093275`) — Combined 37–39 GHz mmWave + 900–1800 nm NIR transmission + ANN in aqueous solutions.
  - `bio_sensor_glu_with_ehn_accuracy.pdf`: Qin et al. (*IEEE* Shanghai Univ.) — PIN-diode nonlinear metamaterial microwave biosensor (6.72–7.22 GHz).

---

## 3. Technical Scientist Audit: Critical Bugs & Physics Bottlenecks Found

Before building hardware or collecting training data, **five critical flaws** in the existing `1.0` and `2.0` designs must be corrected:

1. **Polarimetry Depolarization in Finger Tissue (`2.0` Risk):**
   - Glucose is chiral (optical rotation $\theta = [\alpha]_\lambda \cdot c \cdot l$), which works in clear fluids (cuvette / eye aqueous humor). However, **human finger tissue is strongly multiple-scattering** (collagen, dermis, bone). Multiple scattering scrambles linear polarization across a whole finger, nearly destroying the tiny millidegree rotation signal.
   - *Scientific Workaround:* Keep the `BPW34` + `ADS1115` + `MCP6002` electronics, **drop crossed polarizers for finger transmission**, and pivot to **Multi-Wavelength Optical PPG + Diffuse Absorption/Reflectance (650 nm / 850–940 nm / 1050–1300–1450–1650 nm)** plus **synchronous modulation (software lock-in)** and **contact pressure + skin temperature compensation** (matching 2024–2026 IEEE JBHI & *Biosensors* breakthroughs).
2. **TIA Feedback Capacitor Bug in `2.0` PDF (`1.1 uF` vs `10–100 pF`):**
   - `gemini_non_invasive_glucometer_ai_development.pdf` (p. 22) instructed placing `100 kΩ || 1.1 µF` in the `MCP6002` TIA feedback loop. That yields $f_c = \frac{1}{2\pi \cdot 100\text{k}\Omega \cdot 1.1\mu\text{F}} \approx 1.44\text{ Hz}$, which **heavily attenuates the pulsatile PPG waveform (1–3 Hz and its dicrotic notch harmonics up to 10 Hz)** and slows step settling!
   - *Fix:* Use **10 pF – 100 pF** across the TIA feedback resistor (`100 kΩ`–`1 MΩ`) for op-amp phase compensation, and keep the `10 kΩ + 2.2 µF` ($f_c \approx 7.2\text{ Hz}$) strictly in Stage 2 (or `10 kΩ + 1 µF` for $f_c \approx 15.9\text{ Hz}$ to preserve PPG morphology while rejecting 50/60 Hz mains hum, then apply digital notch/bandpass filtering).
3. **Photodiode Bias Polarity Bug in `basic_circuit_diagram.jpg`:**
   - In `basic_circuit_diagram.jpg`, `BPW34` cathode is tied to `+3.3 V`, anode goes to `VINA-`, and `VINA+` is tied to `GND`. Under light, photocurrent flows *into* `VINA-`, forcing `VOUTA` to swing **negative** — which clips at `0 V` on a single-supply (`0 V` to `3.3 V`) `MCP6002`!
   - *Fix:* Either use the **1.65 V virtual ground** at `VINA+` with `BPW34` anode -> `VINA+` and cathode -> `VINA-` (zero-bias photovoltaic mode, lowest dark current & noise), OR connect `BPW34` anode to `GND` and cathode to `VINA-` with `VINA+` at `0.1–0.5 V` so `VOUTA` swings **positively** upward toward `3.3 V`.
4. **Laser Power & GPIO Overload (`HW-493`):**
   - The `HW-493` 650 nm laser module is rated for 5 V (~25–40 mA). Powering it at 3.3 V can drop it below lasing threshold or cause mode-hopping intensity noise, and driving it straight from `ESP8266` GPIO `D5` (max 12 mA) risks damaging the pin.
   - *Fix:* Power the emitter via a dedicated **transistor/MOSFET switch (`2N2222`/`BC547` or N-MOSFET) + regulated constant-current drive** (like `transmitter_glu.jpg` or an LED driver), and modulate emitters at a known frequency (e.g., 200–500 Hz TDM/chopped) so ambient light and DC drift can be subtracted via **digital synchronous demodulation (lock-in)**!
5. **Preventing ML "Shortcut Learning" (2025–2026 Clinical Literature Warning):**
   - Systematic reviews (2025–2026) show most academic NIBGM ML models fail in the real world due to **data leakage** (random train/test splits where the same person's readings appear in both train and test, causing the model to memorize skin tone/baseline HR rather than glucose).
   - *Fix:* Enforce **Leave-One-Subject-Out (LOSO)** or **Subject-Disjoint cross-validation**, record **metadata** (skin temperature, finger pressure/contact quality, ambient light baseline, age, fasting/post-prandial state), and validate strictly using **Clarke Error Grid (Zone A+B)**, **MARD (%)**, and **ISO 15197** criteria.

---

## 4. Recommended Next-Gen Prototype Architecture (V2.5 / V3.0 Roadmap)

### Phase 1: Clean Optical + Environmental Data Logger (Hardware)
- **MCU:** Upgrade to **ESP32-S3 / ESP32** (keep ESP8266 only for initial `ADS1115` I2C bring-up if already on hand).
- **ADC:** Keep **ADS1115** (16-bit, up to 860 SPS) for high-resolution DC + AC capture, OR use integrated optical AFE (`MAX30102` / `MAX86141` / `AS7265x` Triad 18-channel spectrometer).
- **Optical Emitters (Multi-Wavelength Transmission + Reflectance):**
  - `650/660 nm` (Red — blood volume / hemoglobin reference)
  - `940 nm` (`IR-333A` / `TSAL6200` — first optical window, PPG + baseline)
  - Optional SWIR upgrade: `1300 nm` / `1450 nm` (water reference) / `1650 nm` (glucose C-H/O-H overtone) + `InGaAs` photodiode (`FGA-10`, already in 1.0 BOM!). Note: `BPW34` silicon sensitivity cuts off above ~1100 nm, whereas `FGA-10` covers 800–1800 nm!
- **Confounder Sensors:** Contact skin temperature (`MAX30205` or `MLX90614` / thermistor) + Finger clip pressure sensor (`FSR-402` or mechanical spring-stop clip) + Dark light-shielded enclosure (`gla.stl` updated).
- **Firmware:** Modulate each LED sequentially (Time-Division Multiplexing + Dark-Frame Subtraction) to cancel ambient light and measure clean AC (PPG) + DC (Beer-Lambert attenuation) per wavelength.

### Phase 2: Clinical-Grade Dataset & Preprocessing Pipeline (Python)
- Collect paired **Optical Multi-Wavelength Waveforms + Confounders + Fingerstick Reference (ISO-certified glucometer)** across fasting, post-prandial, and OGTT-like swings across diverse volunteers (anonymized IDs only, NEVER commit names to Git).
- Signal Processing: Dark-frame subtraction -> Wavelet/Bandpass denoising (0.5–10 Hz AC PPG + DC baseline) -> Beer-Lambert log-ratios ($\ln(I_{\lambda_1}/I_{\lambda_2})$), perfusion index ($AC/DC$), second-derivative PPG features, and skin temp normalization.
- Modeling: Compare **XGBoost / LightGBM / Huber Regression** vs **1D-CNN / CNN-GRU** strictly under **Leave-One-Subject-Out (LOSO)** validation + **Clarke Error Grid** plotting.

### Phase 3: Community Screening Prototype & Companion App
- **Flutter Mobile App** (or local web dashboard) receiving BLE/Wi-Fi telemetry from ESP32, running quantized **TFLite / ONNX** inference locally, displaying **Signal Quality Index (SQI)** before accepting a reading, and clearly labeling the prototype as **Research / Community Screening Only (not a replacement for medical diagnosis or insulin dosing)** per FDA/CDSCO safety guidance.
