#!/usr/bin/env python3
"""
Auto-Updating Component Shopping List PDF Generator
===================================================
Reads `hardware/glucometer_v3/glucometer_v3_bom_grouped.csv` and generates:
  D:/Non-Invasive Glucometer SIH_2022/shopping_components_list.pdf

Automatically reflects the latest hardware BOM & current bench inventory status
whenever `sync_and_build.py` runs.
"""

from __future__ import annotations

import csv
import datetime
import html
from pathlib import Path

import fitz  # PyMuPDF

ROOT = Path(__file__).resolve().parent.parent.parent
BOM_CSV = ROOT / "hardware" / "glucometer_v3" / "glucometer_v3_bom_grouped.csv"
OUT_PDF = ROOT / "shopping_components_list.pdf"

# Categorization synced with current conversation bench inventory & V3.0 architecture
ON_HAND_BENCH_NOTES: dict[str, tuple[str, str]] = {
    "BPW34": (
        "Have on Bench (Check Leads)",
        "Seen in breadboard photo (short-tab/SMD type); for custom PCB buy 1x new THT/SMD or reuse carefully.",
    ),
    "LED_940nm_IR333A": (
        "Check V1.0 Kit / Buy Backup",
        "Present in SIH 2022 V1.0 BOM (Q1); buy 1-2x fresh 5mm 940nm IR-333A or TSAL6200.",
    ),
    "FGA-10_InGaAs": (
        "Check V1.0 Kit / Buy Backup",
        "Present in SIH 2022 V1.0 BOM (Q1); needed for 1450nm SWIR band (800-1800nm).",
    ),
    "MCP6002": (
        "Have 1x SOIC-8; Need +2",
        "V3.0 uses 3x SOIC-8 (U1 VREF/Force, U2 BPW34 TIA, U3 FGA-10 TIA). Also need SOIC8-to-DIP8 adapter for breadboard.",
    ),
    "100k_1%": (
        "Have 100k Axial (Bench); Need 0805 for PCB",
        "TIA feedback resistor (R_FA). Never put 1.1 uF in parallel with this!",
    ),
    "10k_1%": (
        "Have 10k Axial (Bench); Need 0805 for PCB",
        "R1, R2 (1.65V divider) & R9 (FSR divider).",
    ),
}

PRIORITY_GROUPS: dict[str, tuple[str, str]] = {
    "OLED_SH1106_1.3": ("MUST BUY - UI & Display", "1.3\" SH1106 (or 0.96\" SSD1306) 4-Pin I2C OLED (0x3C) for standalone screen"),
    "ESP32-S3-WROOM-1": ("MUST BUY - Core MCU", "Dual-core Edge-AI module (N16R8 recommended: 16MB Flash, 8MB PSRAM)"),
    "ADS1115IDGS": ("MUST BUY - Bare IC for PCB", "Have blue module for breadboard; need bare MSOP-10 IC for V3.0 PCB"),
    "LED_660nm": ("MUST BUY - Optical", "5mm 660nm Deep-Red LED (hemoglobin / arterial PPG reference)"),
    "LED_1450nm_SWIR": ("MUST BUY - Optical (SWIR)", "1450nm SWIR LED (LED1450E / MTMD1450) for water/glucose overtone"),
    "FSR-402": ("MUST BUY - Confounder Sensor", "Force Sensitive Resistor (finger pressure gate to reject capillary blanching)"),
    "NTC_10k_3950": ("MUST BUY - Confounder Sensor", "10k Ohm NTC Thermistor (Beta=3950) for skin temperature drift compensation"),
    "MicroSD_SPI": ("MUST BUY - UI & Storage", "MicroSD push-push socket (DM3AT-SF-PEJM5) + 8-32GB MicroSD card"),
    "LiPo_3.7V": ("MUST BUY - Power", "JST-PH 2-pin header + 3.7V single-cell Li-Po battery (1000-2000mAh w/ PCM)"),
    "USB_C_Receptacle": ("MUST BUY / PCBA SMT", "16-pin USB-C port (HRO TYPE-C-31-M-12) for 5V power & USB data"),
    "TP4056": ("MUST BUY / PCBA SMT", "SOIC-8-EP 1A Li-Po charger IC"),
    "AP2112K-3.3": ("MUST BUY / PCBA SMT", "SOT-23-5 600mA 3.3V digital LDO"),
    "MCP1700-3.3": ("MUST BUY / PCBA SMT", "SOT-23 ultra-low-noise analog 3.3V LDO"),
    "BTN_Measure": ("MUST BUY - UI", "6mm tactile switch (Start 6s scan)"),
    "BTN_Calibrate": ("MUST BUY - UI", "6mm tactile switch (Reset personal bias)"),
    "BTN_Mode": ("MUST BUY - UI", "6mm tactile switch (Toggle Edge-AI vs Raw Logger)"),
    "Piezo_Buzzer": ("MUST BUY - UI Audio", "12x9.5mm Buzzer (eyes-free capture complete beep)"),
    "2N2222A": ("MUST BUY - Drivers", "TO-92 NPN transistors (constant-current LED sinks + buzzer drive)"),
    "BC547": ("MUST BUY - Drivers", "TO-92 NPN transistors (current-sense feedback for 20/30mA sinks)"),
    "SS14": ("MUST BUY / PCBA SMT", "SMA 1A Schottky OR-ing diode"),
    "1N4148": ("MUST BUY / PCBA SMT", "SOD-123 flyback diode across buzzer"),
    "10uH": ("MUST BUY / PCBA SMT", "0805 choke inductor for AVDD LC Pi-filter"),
    "47pF": ("MUST BUY / PCBA SMT", "0805 TIA feedback compensation cap (replaces buggy 1.1 uF!)"),
    "4.7nF": ("MUST BUY / PCBA SMT", "0805 Stage-2 3.39 kHz anti-aliasing LPF cap"),
    "10k_0.1%": ("MUST BUY / PCBA SMT", "0805 0.1% precision reference leg for NTC thermistor bridge"),
}


def _classify_row(val: str, fp: str) -> tuple[str, str]:
    if val in ON_HAND_BENCH_NOTES:
        return ON_HAND_BENCH_NOTES[val]
    if val in PRIORITY_GROUPS:
        return PRIORITY_GROUPS[val]
    if "0805" in fp:
        return ("PCBA SMT / 0805 Passive", f"0805 SMD passive ({val}) — standard stock at JLCPCB/PCBWay or SMD sample book.")
    return ("MUST BUY - PCB BOM", "Required for V3.0 custom PCB assembly.")


def generate_pdf() -> dict[str, object]:
    if not BOM_CSV.is_file():
        raise FileNotFoundError(f"Grouped BOM not found: {BOM_CSV}")

    rows: list[dict[str, str]] = []
    with BOM_CSV.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        for r in reader:
            rows.append(r)

    total_parts = sum(int(r["Qty"]) for r in rows)
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")

    # Put UI/OLED, Core MCUs, Optical Sensors at the very top of the main table
    order_priority = [
        "OLED_SH1106_1.3",
        "ESP32-S3-WROOM-1",
        "ADS1115IDGS",
        "MCP6002",
        "BPW34",
        "FGA-10_InGaAs",
        "LED_660nm",
        "LED_940nm_IR333A",
        "LED_1450nm_SWIR",
        "FSR-402",
        "NTC_10k_3950",
        "MicroSD_SPI",
        "LiPo_3.7V",
        "USB_C_Receptacle",
        "TP4056",
        "AP2112K-3.3",
        "MCP1700-3.3",
        "BTN_Measure",
        "BTN_Calibrate",
        "BTN_Mode",
        "Piezo_Buzzer",
        "2N2222A",
        "BC547",
    ]
    prio_map = {name: i for i, name in enumerate(order_priority)}
    sorted_rows = sorted(rows, key=lambda r: (prio_map.get(r["Value"], 999), r["Designators"]))

    table_rows_html: list[str] = []
    for r in sorted_rows:
        qty = html.escape(r["Qty"])
        des = html.escape(r["Designators"])
        val = html.escape(r["Value"])
        fp = html.escape(r["Footprint"].split(":")[-1])
        status, note = _classify_row(r["Value"], r["Footprint"])
        if "Have 1x" in status or "Have on Bench" in status or "Check V1.0" in status:
            badge_bg, badge_fg = "#fef3c7", "#92400e"
        elif "MUST BUY" in status:
            badge_bg, badge_fg = "#fee2e2", "#991b1b"
        else:
            badge_bg, badge_fg = "#e0f2fe", "#075985"
        table_rows_html.append(
            f"<tr>"
            f"<td style='text-align:center;font-weight:bold;'>{qty}</td>"
            f"<td><b>{val}</b><br><span style='color:#475569;font-size:8pt;'>{des}</span></td>"
            f"<td style='font-size:8pt;'>{fp}</td>"
            f"<td><span style='background:{badge_bg};color:{badge_fg};padding:2px 5px;border-radius:3px;font-weight:bold;font-size:7.5pt;'>{html.escape(status)}</span></td>"
            f"<td style='font-size:8pt;'>{html.escape(note)}</td>"
            f"</tr>"
        )

    html_doc = f"""
    <html>
    <head>
      <style>
        body {{ font-family: Helvetica, Arial, sans-serif; color: #0f172a; font-size: 9pt; line-height: 1.35; }}
        .banner {{ background: #0f172a; color: #ffffff; padding: 12px 16px; border-radius: 6px; margin-bottom: 10px; }}
        .banner h1 {{ margin: 0 0 4px 0; font-size: 15pt; color: #f8fafc; }}
        .banner p {{ margin: 0; font-size: 8.5pt; color: #cbd5e1; }}
        .box {{ border: 1px solid #cbd5e1; background: #f8fafc; padding: 8px 12px; border-radius: 5px; margin-bottom: 10px; }}
        .warn {{ border: 1.5px solid #dc2626; background: #fef2f2; padding: 8px 12px; border-radius: 5px; margin-bottom: 10px; color: #7f1d1d; }}
        h2 {{ font-size: 11pt; color: #1e3a8a; border-bottom: 1.5px solid #93c5fd; padding-bottom: 3px; margin: 12px 0 6px 0; }}
        table {{ width: 100%; border-collapse: collapse; margin-top: 4px; }}
        th {{ background: #1e293b; color: #ffffff; text-align: left; padding: 5px 6px; font-size: 8.5pt; }}
        td {{ border-bottom: 1px solid #e2e8f0; padding: 4px 6px; vertical-align: top; }}
        tr:nth-child(even) td {{ background: #f8fafc; }}
      </style>
    </head>
    <body>
      <div class="banner">
        <h1>Non-Invasive Glucometer V3.0 — Component Buying &amp; BOM Tracker</h1>
        <p>Auto-synced from hardware/glucometer_v3/glucometer_v3_bom_grouped.csv | Updated: {now_str} | {len(rows)} unique lines ({total_parts} total components)</p>
      </div>

      <div class="box">
        <b>Quick Status Summary (Current Bench Kit vs. Full V3.0 Custom PCB):</b><br/>
        • <b>Already on Bench (Breadboard):</b> ESP8266 NodeMCU (flashed COM11), 1x ADS1115 breakout module (needs header soldering), 1x MCP6002 (SOIC-8), 1x BPW34 photodiode, 1x HW-493 650nm laser, basic 10k/100k axial resistors.<br/>
        • <b>Optional Bench Bridge Tooling (if continuing breadboard before PCB):</b> 1x SOIC-8-to-DIP-8 adapter + pin headers, 1x DIP-8 MCP6002-I/P (optional), 0.1" male headers &amp; jumper wires.<br/>
        • <b>Custom V3.0 PCBA Strategy:</b> If ordering factory SMT assembly (JLCPCB / PCBWay), their SMT line typically stocks all <b>0805 resistors/capacitors, TP4056, AP2112K, MCP1700, MCP6002, ADS1115IDGS, USB-C, and ESP32-S3-WROOM-1</b>; you mainly buy &amp; solder the specialty optical sensors, <b>1.3" SH1106 I2C OLED</b>, FSR-402, NTC, Li-Po battery, and 3D-printed case.
      </div>

      <div class="warn">
        <b>CRITICAL HARDWARE NOTES:</b> (1) <b>NEVER</b> buy or install 1.1 uF in the MCP6002 TIA feedback loop (use <b>47 pF</b>!).
        (2) <b>Safety Disclaimer:</b> Experimental R&amp;D screening hardware only — NOT certified for clinical diagnosis or insulin dosing.
      </div>

      <h2>Complete V3.0 Shopping &amp; Assembly BOM ({len(rows)} Unique Line Items)</h2>
      <table>
        <thead>
          <tr>
            <th style="width:6%;text-align:center;">Qty</th>
            <th style="width:22%;">Component &amp; Designators</th>
            <th style="width:18%;">Footprint / Package</th>
            <th style="width:20%;">Buy / Inventory Status</th>
            <th style="width:34%;">Purpose &amp; Sourcing Notes</th>
          </tr>
        </thead>
        <tbody>
          {''.join(table_rows_html)}
        </tbody>
      </table>
    </body>
    </html>
    """

    story = fitz.Story(html=html_doc)
    writer = fitz.DocumentWriter(str(OUT_PDF))
    mediabox = fitz.paper_rect("a4")
    where = mediabox + (28, 28, -28, -28)

    more = 1
    page_num = 0
    while more:
        page_num += 1
        dev = writer.begin_page(mediabox)
        more, _ = story.place(where)
        story.draw(dev, None)
        writer.end_page()
    writer.close()

    return {
        "ok": True,
        "pdf_path": str(OUT_PDF),
        "pages": page_num,
        "unique_items": len(rows),
        "total_parts": total_parts,
    }


if __name__ == "__main__":
    import json
    print(json.dumps(generate_pdf(), indent=2))
