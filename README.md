# Non-Invasive Glucometer R&D

> **Medical & Regulatory Disclaimer:** This repository contains experimental biomedical hardware, firmware, and machine-learning research intended **strictly for research and community wellness screening R&D**. It is **NOT** a medically certified device and **MUST NOT** be used for clinical diagnosis, diabetes management, or insulin dosing unless independently validated and certified under applicable regulatory standards (e.g., **CDSCO Class C**, **FDA**, and **ISO 15197**).

---

## Overview

This project originated at the **Smart India Hackathon (SIH) 2022 — Senior Hardware Edition** (Problem Statement `DA1064`, Department of Science & Technology) and is being modernized into an accurate, reproducible, community-usable non-invasive blood glucose screening prototype.

- **Phase 1 ([`non_invasive_glucometer_1_0/`](non_invasive_glucometer_1_0/)):** SIH 2022 Grand Finale prototype (`IR-333A` 940 nm LED, `FGA-10` photodiode, `LM358` signal conditioning, Arduino Uno + `MAX30100`/`PulseSensor`, ESP8266 ThingSpeak IoT, 3D-printable finger-clip STLs, BOMs, reference papers, and Dr. J. Sundararajan's 2008 Ph.D. thesis on photo-acoustic glucose/HbA1c sensing).
- **Phase 2 ([`non_invasive_glucometer_2_0/`](non_invasive_glucometer_2_0/)):** 2026 modernization plan upgrading to a 16-bit `ADS1115` ADC, `MCP6002` analog front-end, `BPW34` photodiode, `ESP32`/`ESP8266`, and local mobile ML inference (Flutter + TFLite/XGBoost), backed by reference schematics and peer-reviewed papers.
- **Phase 3 (Active R&D Roadmap):** Correcting analog/optical bottlenecks identified in `1.0` & `2.0` (see [`project_context.md`](project_context.md)) and moving toward **multi-wavelength NIR/SWIR + PPG + synchronous modulation (lock-in) + temperature/pressure compensation** validated under strict **Leave-One-Subject-Out (LOSO)** protocols.

---

## Repository Structure

All files and folders strictly follow `snake_case` naming (`example_example`) with zero spaces (except standard root files).

```text
.
├── README.md                        # Project overview, safety disclaimer & roadmap
├── AGENTS.md                        # Guardrails & onboarding guide for AI coding/research agents
├── project_context.md               # Full technical audit of 1.0 & 2.0, hardware bugs & V2/V3 plan
├── research_links.txt               # Legacy citations + 2024–2026 peer-reviewed research & GlucoFM
├── .gitignore                       # Blocks credentials, teammate/volunteer PII & oversized binaries
├── non_invasive_glucometer_1_0/     # SIH 2022 archive (Arduino sketches, STL clips, BOM, papers, thesis)
└── non_invasive_glucometer_2_0/     # 2026 modernization notes, schematics & reference papers
```

---

## Key Technical Findings & Planned Architecture

Our technical audit (detailed in [`project_context.md`](project_context.md)) identified five critical issues to solve for the working prototype:

1. **Multi-Wavelength Optical Sensing over Whole-Finger Polarimetry:** Multiple scattering in finger tissue depolarizes linearly polarized light; shifting from crossed polarizers to multi-wavelength NIR/SWIR (`650/660 nm`, `940 nm`, and `1300/1450/1650 nm` with `FGA-10` InGaAs) + PPG morphology + temperature/pressure sensing aligns with 2024–2026 peer-reviewed benchmarks.
2. **Analog Front-End (AFE) Fixes:**
   - Keep `10–100 pF` feedback capacitance across the `MCP6002` transimpedance amplifier (never `1.1 µF`, which attenuates 1–3 Hz PPG harmonics) and place `µF` filtering in Stage 2 (`~15 Hz` cutoff).
   - Bias `BPW34` with a `1.65 V` virtual ground (zero-bias photovoltaic mode) to avoid negative-swing op-amp clipping.
3. **Synchronous Detection & Emitter Drive:** Switch emitters via a transistor/MOSFET constant-current driver (never directly from MCU GPIO) and use time-division multiplexing + dark-frame subtraction to reject ambient light.
4. **Preventing ML Shortcut Learning:** All models must be trained and evaluated using **subject-disjoint (Leave-One-Subject-Out)** validation with **MARD (%)**, **RMSE (mg/dL)**, **ISO 15197**, and **Clarke Error Grid (Zones A–E)** metrics.
5. **Glycemic Foundation Modeling:** Explore downstream trend/postprandial modeling inspired by dual-stream CGM architectures such as Google Research's [GlucoFM](https://research.google/blog/glucofm-foundation-model-for-continuous-glucose-monitoring/).

---

## Privacy & Contributor Hygiene

- **Credentials & API Keys:** `secrets.h`, `secrets.ino`, `iot_key.h`, and `.env` are excluded via [`.gitignore`](.gitignore). Never commit Wi-Fi passwords or ThingSpeak keys.
- **Subject & Teammate Privacy:** Personal registration docs, certificates, volunteer spreadsheets containing names/ages/readings, and team/volunteer media are gitignored. Any new datasets collected MUST use anonymized subject IDs (e.g., `subj_001`).

---

## Further Reading

- [`project_context.md`](project_context.md) — Deep file-by-file analysis, circuit bug audit, and phased hardware/ML plan.
- [`AGENTS.md`](AGENTS.md) — Rules and hardware/ML constraints for AI agents and contributors.
- [`research_links.txt`](research_links.txt) — Curated bibliography of legacy papers, 2024–2026 IEEE/MDPI/PMC studies, FDA guidance, and GlucoFM.
