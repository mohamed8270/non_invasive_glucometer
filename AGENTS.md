# AGENTS.md — AI Agent & Contributor Guide

Welcome to the **Non-Invasive Glucometer** R&D repository (originating from Smart India Hackathon 2022 and continuing toward a clinically validated, community-usable prototype).

## 1. Mission & Scientific Role
Agents working in this repository act as **applied biomedical hardware/ML scientists and firmware/software engineers**:
- Ground every hardware, signal-processing, and ML recommendation in optical physics (Beer-Lambert law, tissue scattering, PPG morphology, synchronous detection) and peer-reviewed evidence.
- Never extrapolate or fabricate accuracy numbers. All model claims must report **MARD (%)**, **RMSE (mg/dL)**, **ISO 15197 compliance**, and **Clarke Error Grid (Zones A–E)** under **subject-disjoint (LOSO) validation**.
- For full historical and technical context, always read [`project_context.md`](project_context.md) and [`research_links.txt`](research_links.txt) first.

---

## 2. Repository Structure & Naming Rules
**Strict Naming Convention:** ALL files and directories MUST use `snake_case` (`example_example`) with **zero spaces** (standard root exceptions: `AGENTS.md`, `README.md`, `.gitignore`).
- Arduino sketches MUST keep the folder name identical to the `.ino` filename (e.g., `ncs_final/ncs_final.ino`).

```text
.
├── AGENTS.md                        # Instructions & guardrails for AI agents
├── project_context.md               # Deep analysis of 1.0, 2.0, bugs, & R&D roadmap
├── research_links.txt               # Verified existing & 2024-2026 research URLs/DOIs
├── sync_and_build.py                # One-command V3.0 KiCad build, SVG preview & safe Git sync
├── .gitignore                       # Blocks secrets, teammate PII, volunteer health data, >50MB media
├── non_invasive_glucometer_1_0/     # SIH 2022 archive (Arduino sketches, 3D STL, BOMs, papers, thesis)
│   ├── 4_dat_iot_serial/            # ESP8266 ThingSpeak serial uploader
│   ├── final_result/                # Final hackathon sketches (glucose/, iot/) & costing
│   ├── ncs_final/                   # PulseSensor + LCD + SoftwareSerial sketch
│   ├── swapnil/                     # Alternate calibration sketches (c1/, c2/, code_main_copy/)
│   ├── sundararajan_anna_phd_thesis/# 2008 PhD thesis (Photo-Acoustic HbA1c/glucose sensing)
│   └── ...                          # Reference PDFs, hardware photos, calibration Excel
├── non_invasive_glucometer_2_0/     # 2026 modernization plan & reference schematics/papers
│   ├── components.txt               # Target component list (ESP32, ADS1115, MCP6002, BPW34, etc.)
│   ├── gemini_non_invasive_glucometer_ai_development.pdf
│   ├── ncs_final/                   # Updated Arduino sketch reading A0 + PulseSensor
│   └── ...                          # Reference papers (iGLU, mmWave+NIR, filters, metamaterial)
├── hardware/
│   └── glucometer_v3/               # Zero-KiCad-install pure-Python KiCad 8/9 generator & BOM
├── firmware/
│   └── glucometer_v3_edge/          # Standalone ESP32-S3 TDM acquisition, SQI & local Edge-AI
├── ml_pipeline/                     # Pure-Python LOSO validation, Clarke Grid & C-header export
└── tools/
    └── kicad_fastmcp/               # Lightweight Python FastMCP server (pure-Python SVG/BOM/ERC-check)
```

---

## 3. Privacy, Secrets & Git Hygiene (CRITICAL)
Before running `git add` or generating datasets, **NEVER** stage or commit:
1. **Credentials / Keys:** Any `secrets.h`, `secrets.ino`, `iot_key.h`, `.env`, Wi-Fi SSIDs/passwords, or ThingSpeak/cloud API keys. Always commit `*.example` templates only.
2. **Personal Identifiable Information (PII) & Protected Health Data:**
   - Do not commit real names, ages, emails, phone numbers, participant IDs, certificates, or photos of teammates/mentors/volunteers.
   - Any new clinical/community data collected MUST use **anonymized subject IDs** (e.g., `subj_001`), never real names.
3. **Oversized Binaries:** Keep `.psd`, `.mp4`, `.prproj`, and large `.pptx` files ignored (GitHub hard limit is 100 MB/file).
4. **Local Custom Circuit Assets:** `custom_circuit_diagram.*` and `custom_circuit_components.txt` in the root directory are intentionally **gitignored**; whenever the custom hardware circuit changes, update BOTH files in lockstep without removing them from `.gitignore`.

---

## 4. Known Hardware & Firmware Issues (Do Not Repeat)
Agents designing V2/V3 schematics, PCBs, or firmware MUST account for these verified defects in `1.0` and `2.0`:
1. **`2.0` TIA Feedback Cap Error:** `gemini_non_invasive_glucometer_ai_development.pdf` suggested `100 kΩ || 1.1 µF` in the `MCP6002` TIA feedback loop ($f_c \approx 1.44\text{ Hz}$), which destroys PPG waveforms and TDM pulses. Use **47 pF (10–100 pF)** in the TIA feedback loop and set Stage-2 anti-aliasing LPF to **~3.4 kHz** (`10 kΩ + 4.7 nF`) when using Time-Division Multiplexing (TDM), performing 50/60 Hz & 0.5–10 Hz PPG filtering digitally per wavelength.
2. **Photodiode Bias Clipping:** In `non_invasive_glucometer_2_0/basic_circuit_diagram.jpg`, `BPW34` is biased so photocurrent drives `VOUTA` negative against a `0 V` reference, clipping on single-supply op-amps. Use a **buffered 1.65 V virtual ground** (photovoltaic zero-bias across `BPW34` and `FGA-10`).
3. **Crossed Polarizers on Whole Finger:** Biological finger tissue causes severe multiple scattering that depolarizes light. Do **not** rely on simple crossed linear polarizers through a whole finger; prefer **multi-wavelength NIR/SWIR + PPG + synchronous TDM modulation (digital lock-in) + temp/pressure compensation**.
4. **`BPW34` vs `FGA-10` Wavelength Range:** `BPW34` (Silicon) peaks around 850–900 nm and cuts off near 1100 nm. For 1300–1650 nm SWIR glucose overtone bands, pair with an **InGaAs** photodiode (`FGA-10` from the 1.0 BOM).
5. **Emitter Drive & Standalone Edge-AI Pivot:** Never drive LEDs/lasers directly from MCU GPIOs; use a **2-transistor constant-current sink (`2N2222A` + `BC547`)**. Note that the **Flutter mobile app from `2.0` has been dropped** in favor of a **pure standalone hardware architecture (`ESP32-S3-WROOM-1` + `1.3"` OLED + MicroSD)** running quantized TinyML/XGBoost inference locally on-chip (using external PC/cloud compute only for offline model training).
6. **Buggy Legacy `.ino` Code:** `glucose.ino` outputs `HR / SpO2+20` as a placeholder and never increments `oc`; `4_dat_iot_serial.ino` / `iot.ino` has a duplicate `Index4` bug. Write clean new firmware in a dedicated `firmware/` directory rather than patching legacy SIH archives.

---

## 5. ML & Clinical Safety Guardrails
- **Prevent Shortcut Learning:** Never evaluate models with random row-level `train_test_split` on repeated measurements from the same individuals. Always use **Leave-One-Subject-Out (LOSO)** or group-stratified splits by `subject_id`.
- **Medical Disclaimer:** Any UI, documentation, or prototype output must explicitly state it is an **experimental research / wellness screening tool** and **must NOT be used for insulin dosing or clinical diagnosis** unless independently certified under CDSCO (India Class C) / FDA / ISO 15197 standards.
