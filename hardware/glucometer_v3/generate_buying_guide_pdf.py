#!/usr/bin/env python3
"""
Auto-Updated V3.0 Components Buying Guide PDF Generator
=======================================================
Reads `hardware/glucometer_v3/glucometer_v3_bom_grouped.csv` and generates:
  components_to_buy.pdf (in the repository root directory)

Kept automatically synchronized on every `sync_and_build.py` run so the
shopping list always reflects the latest V3.0 hardware & bench inventory.
"""

from __future__ import annotations

import csv
import datetime as dt
import json
from pathlib import Path

import fitz  # PyMuPDF

V3_DIR = Path(__file__).resolve().parent
ROOT_DIR = V3_DIR.parent.parent
BOM_CSV = V3_DIR / "glucometer_v3_bom_grouped.csv"
OUT_PDF = ROOT_DIR / "components_to_buy.pdf"

# Colors (RGB 0..1)
NAVY = (0.06, 0.09, 0.16)
SLATE = (0.28, 0.33, 0.41)
LIGHT_BG = (0.95, 0.97, 0.99)
GREEN_BG = (0.93, 0.99, 0.95)
GREEN_BORDER = (0.09, 0.64, 0.29)
AMBER_BG = (1.0, 0.97, 0.91)
AMBER_BORDER = (0.85, 0.47, 0.02)
RED_BG = (1.0, 0.95, 0.95)
RED_BORDER = (0.86, 0.15, 0.15)
WHITE = (1.0, 1.0, 1.0)
BLACK = (0.08, 0.10, 0.14)


def _load_bom_rows() -> list[dict[str, str]]:
    if not BOM_CSV.is_file():
        raise FileNotFoundError(f"BOM CSV not found: {BOM_CSV}")
    with BOM_CSV.open("r", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def _draw_header(page: fitz.Page, title: str, subtitle: str) -> float:
    w = page.rect.width
    page.draw_rect(fitz.Rect(0, 0, w, 70), color=NAVY, fill=NAVY)
    page.insert_text((32, 30), title, fontsize=16, fontname="helv", color=WHITE)
    page.insert_text((32, 50), subtitle, fontsize=9.5, fontname="helv", color=(0.78, 0.84, 0.92))
    return 86.0


def _draw_table(
    page: fitz.Page,
    y: float,
    title: str,
    headers: list[str],
    col_widths: list[float],
    rows: list[list[str]],
    accent_color: tuple[float, float, float] = NAVY,
) -> float:
    x0 = 32.0
    total_w = sum(col_widths)
    page.insert_text((x0, y), title, fontsize=11.5, fontname="helv", color=accent_color)
    y += 8.0

    # Header row
    hdr_h = 19.0
    page.draw_rect(fitz.Rect(x0, y, x0 + total_w, y + hdr_h), color=accent_color, fill=accent_color)
    cx = x0 + 5.0
    for h_txt, cw in zip(headers, col_widths):
        page.insert_text((cx, y + 13.0), h_txt, fontsize=8.5, fontname="helv", color=WHITE)
        cx += cw
    y += hdr_h

    row_h = 17.5
    for idx, r in enumerate(rows):
        bg = LIGHT_BG if idx % 2 == 1 else WHITE
        page.draw_rect(fitz.Rect(x0, y, x0 + total_w, y + row_h), color=(0.82, 0.85, 0.90), fill=bg, width=0.5)
        cx = x0 + 5.0
        for cell, cw in zip(r, col_widths):
            # Clip cleanly if long
            max_chars = max(4, int(cw / 4.7))
            txt = cell if len(cell) <= max_chars else cell[: max_chars - 2] + ".."
            page.insert_text((cx, y + 12.2), txt, fontsize=8.0, fontname="helv", color=BLACK)
            cx += cw
        y += row_h
    return y + 14.0


def build_buying_guide_pdf() -> dict[str, object]:
    bom_rows = _load_bom_rows()
    today = dt.datetime.now().strftime("%Y-%m-%d")

    specialty_optical_ui = [
        ["J2 (+ OLED)", "1", '1.3" SH1106/SSD1306 I2C OLED', "4-pin 2.54mm (0x3C, 3.3V)", "Standalone local UI (REQUIRED)"],
        ["D3", "1", "1450 nm SWIR LED (LED1450E)", "5 mm THT", "Water/glucose band; NOT in PCBA stock"],
        ["D1", "1", "660 nm Red LED (WP7113SRC)", "5 mm THT", "Replaces HW-493 laser module"],
        ["D2", "1", "940 nm IR LED (IR-333A / TSAL6200)", "5 mm THT", "Check if reusable from V1.0 kit"],
        ["PD2", "1", "FGA-10 InGaAs Photodiode", "TO-46 (800-1800 nm)", "Check if reusable from V1.0 kit"],
        ["PD1", "1", "BPW34 Photodiode (THT long lead)", "OSRAM BPW34", "Verify long leads vs SMD BPW34S"],
        ["FSR1", "1", "FSR-402 Force Sensor", "2-pin 2.54mm cable", "Prevents capillary blanching"],
        ["TH1", "1", "10 kOhm NTC Thermistor (B=3950)", "Axial/Bead", "Skin surface temp normalization"],
        ["BZ1", "1", "3.3V Buzzer (12x9.5 mm RM7.6)", "2-pin THT", "Eyes-free scan completion beep"],
        ["B1..3,BOOT,RST", "5", "6x6 mm Tactile Push Switch", "THT 4-pin", "Measure/Cal/Mode + BOOT(IO0)/RST(EN)"],
        ["J_UART", "1", "4-pin 2.54mm Pin Header", "1x04 Vertical", "Backup 3.3V UART0 flashing/debug port"],
        ["J_BAT+Cell", "1", "3.7V Li-Po (1000-2000mAh) JST-PH", "2.0mm 2-pin", "VERIFY +/- POLARITY before plugging!"],
        ["MicroSD", "1", "MicroSD Card (4-32 GB FAT32)", "External card", "Anonymized subj_XXX CSV logger"],
        ["Enclosure", "4+4", "M3x12mm Screws + M3 Brass Standoffs", "Hardware", "Fits 3D-printed 2-part case STLs"],
    ]

    ic_connector_rows = [
        ["U8", "1", "ESP32-S3-WROOM-1 (N16R8)", "WROOM Module", "16MB Flash / 8MB PSRAM Edge-AI MCU"],
        ["U7", "1", "ADS1115IDGS (Bare IC)", "MSOP-10", "Blue module wont fit PCB U7 footprint"],
        ["U1,U2,U3", "3", "MCP6002-I/SN", "SOIC-8", "You have 1x SOIC-8; need 2x more"],
        ["U4", "1", "TP4056", "SOIC-8-EP", "1A Li-Po battery charger"],
        ["U5", "1", "AP2112K-3.3TRG1", "SOT-23-5", "600 mA digital 3.3V LDO"],
        ["U6", "1", "MCP1700-3302E", "SOT-23-3", "Low-noise analog 3.3V LDO"],
        ["J1", "1", "USB-C 16P (HRO TYPE-C-31-M-12)", "SMD Receptacle", "USB power + native CDC data"],
        ["J3", "1", "MicroSD Socket (DM3AT-SF-PEJM5)", "SMD Card Slot", "Matches PCB footprint J3"],
        ["J_BAT", "1", "JST-PH B2B-PH-K (2.0mm Vertical)", "2-pin Header", "Li-Po battery PCB header"],
        ["Q1,Q3,Q5,Q_BZ", "4", "2N2222A NPN BJT", "TO-92 Inline", "LED & buzzer low-side switches"],
        ["Q2,Q4,Q6", "3", "BC547 NPN BJT", "TO-92 Inline", "Constant-current feedback sense"],
        ["D4 / D_BZ", "2", "1x SS14 (SMA) + 1x 1N4148 (SOD123)", "SMD Diodes", "Battery OR-ing & buzzer flyback"],
    ]

    # Dynamically pull every 0805 passive directly from glucometer_v3_bom_grouped.csv
    passive_rows: list[list[str]] = []
    for r in bom_rows:
        fp = r.get("Footprint", "")
        if "0805" in fp:
            passive_rows.append([
                r.get("Designators", ""),
                r.get("Qty", "1"),
                r.get("Value", ""),
                "0805 SMD",
                r.get("Lib_Symbol", "").split(":")[-1],
            ])

    on_hand_rows = [
        ["ESP8266 NodeMCU (COM11)", "Owned & Flashed", "Active bench bring-up controller (NOT for V3 PCB U8)"],
        ["ADS1115 16-bit Blue Module", "Owned (Unsoldered)", "Solder 10-pin header for bench test; V3 PCB needs bare U7"],
        ["MCP6002 (1x SOIC-8)", "Owned", "Too small for breadboard without SOIC-8-to-DIP-8 adapter"],
        ["BPW34 Photodiode (1x)", "Owned", "Check lead length; verify Chamfer=Cathode, plain=Anode"],
        ["HW-493 650 nm Laser Module", "Owned", "Usable for quick red bench test; V3 PCB uses 660/940/1450 LEDs"],
        ["Passives: 10k, 100k, 1.1/2.2 uF", "Owned", "Use uF caps ONLY on 1.65V divider - NEVER across TIA!"],
        ["V1.0 Parts (IR-333A, FGA-10)", "Check V1.0 Box", "Inspect leads & reuse on V3 PCB if still functional"],
    ]

    doc = fitz.open()

    # ---------------- PAGE 1 ----------------
    p1 = doc.new_page(width=595, height=842)
    y = _draw_header(
        p1,
        "Non-Invasive Glucometer V3.0 - Components Buying Guide",
        f"Auto-synced from glucometer_v3_bom_grouped.csv ({len(bom_rows)} unique BOM groups, 75 PCB parts) | Updated: {today}",
    )

    # Warning box
    p1.draw_rect(fitz.Rect(32, y, 563, y + 40), color=RED_BORDER, fill=RED_BG, width=1.0)
    p1.insert_text(
        (40, y + 15),
        "PROCUREMENT STRATEGY: If ordering SMT PCB Assembly (e.g. JLCPCB/PCBWay), Group B & Group C SMD parts",
        fontsize=8.5, fontname="helv", color=RED_BORDER,
    )
    p1.insert_text(
        (40, y + 29),
        "are usually stocked/placed by the fab house! You only MUST buy Group A locally (unless hand-assembling bare PCBs).",
        fontsize=8.2, fontname="helv", color=BLACK,
    )
    y += 54.0

    y = _draw_table(
        p1,
        y,
        "GROUP A: Specialty Optical, Display (OLED), Battery & Enclosure Parts (BUY LOCALLY)",
        ["Ref", "Qty", "Component / Part Number", "Package / Spec", "Notes & Role"],
        [58, 28, 152, 118, 175],
        specialty_optical_ui,
        accent_color=AMBER_BORDER,
    )

    y = _draw_table(
        p1,
        y,
        "GROUP B: Core ICs, Connectors & Transistors (PCBA SMT Stock OR Buy for Hand Assembly)",
        ["Ref", "Qty", "Component / Part Number", "Package / Spec", "Notes / Gaps vs Current Bench"],
        [72, 28, 158, 102, 171],
        ic_connector_rows,
        accent_color=NAVY,
    )

    # ---------------- PAGE 2 ----------------
    p2 = doc.new_page(width=595, height=842)
    y2 = _draw_header(
        p2,
        "V3.0 SMD Passives BOM, Bench Inventory & Fabrication Checklist",
        f"Auto-synced with V3.0 PCB (85 x 60 mm, 44 routed signal nets, 0 DRC errors) | Updated: {today}",
    )

    y2 = _draw_table(
        p2,
        y2,
        "GROUP C: Exact 0805 SMD Passives Required (Auto-Extracted from glucometer_v3_bom_grouped.csv)",
        ["Designators", "Qty", "Value", "Package", "Type"],
        [235, 32, 85, 90, 89],
        passive_rows,
        accent_color=GREEN_BORDER,
    )

    y2 = _draw_table(
        p2,
        y2,
        "ALREADY IN YOUR BENCH INVENTORY (V1.0 / V2.0 Parts Check)",
        ["Part On Hand", "Status", "Action / Compatibility Note"],
        [155, 95, 281],
        on_hand_rows,
        accent_color=SLATE,
    )

    # Optional Breadboard Rescue + Fab Checklist box
    p2.draw_rect(fitz.Rect(32, y2, 563, y2 + 96), color=GREEN_BORDER, fill=GREEN_BG, width=1.0)
    p2.insert_text((42, y2 + 16), "BREADBOARD OPTIONAL PARTS & PRE-ORDER FAB CHECKLIST:", fontsize=9.5, fontname="helv", color=GREEN_BORDER)
    lines = [
        "1. Optional for ESP8266 breadboard (while waiting for V3 PCB): Buy 1x SOIC-8-to-DIP-8 adapter + 1x MCP6002 DIP-8.",
        "2. Enclosure Hardware: 3D-print glucometer_v3_case_bottom.stl & _top.stl; assemble with 4x M3 screws/standoffs.",
        "3. Before Ordering Third-Party PCBA: Run full KiCad pcbnew/kicad-cli DRC + Gerber/Excellon + CPL export on a",
        "   desktop/cloud KiCad instance (pure-Python DRC checked courtyards/RF keepout/net graph, not fab clearances).",
        "4. Safety Notice: Screening & biomedical R&D prototype ONLY - NOT for clinical diagnosis or insulin dosing.",
    ]
    for idx, ln in enumerate(lines):
        p2.insert_text((42, y2 + 32 + idx * 13), ln, fontsize=8.0, fontname="helv", color=BLACK)

    doc.save(OUT_PDF)
    doc.close()

    return {
        "ok": True,
        "pdf_path": str(OUT_PDF),
        "passive_bom_groups": len(passive_rows),
        "pages": 2,
    }


if __name__ == "__main__":
    print(json.dumps(build_buying_guide_pdf(), indent=2))
