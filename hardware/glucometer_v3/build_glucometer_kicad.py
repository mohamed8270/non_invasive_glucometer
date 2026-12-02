"""Zero-dependency Python generator for the V3.0 Custom Standalone Edge-AI Glucometer KiCad project.

Generates valid KiCad 8/9 files (.kicad_pro, .kicad_sch, .kicad_pcb) and BOM CSV
in under 30 MB RAM without requiring KiCad Desktop to be installed.
"""

from __future__ import annotations

import csv
import json
import uuid
from dataclasses import dataclass
from pathlib import Path


def _uid() -> str:
    return str(uuid.uuid4())


@dataclass(frozen=True)
class ComponentSpec:
    ref: str
    value: str
    lib_id: str
    footprint: str
    sch_x: float
    sch_y: float
    pcb_x: float
    pcb_y: float
    pads: int
    role: str


COMPONENTS: list[ComponentSpec] = [
    # --- Block 1: Power Management & Virtual Ground ---
    ComponentSpec("J1", "USB_C_Receptacle", "Connector:USB_C_Receptacle_USB2.0_16P", "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12", 40.64, 40.64, 108.0, 148.0, 16, "5V power & native USB-C data"),
    ComponentSpec("U4", "TP4056", "Battery_Management:TP4056", "Package_SO:SOIC-8-1EP_3.9x4.9mm_P1.27mm_EP2.41x3.3mm", 66.04, 40.64, 118.0, 145.0, 9, "1A single-cell Li-Po charger"),
    ComponentSpec("R_PROG", "1.2k", "Device:R", "Resistor_SMD:R_0805_2012Metric", 66.04, 58.42, 118.0, 151.0, 2, "TP4056 1A charge current set"),
    ComponentSpec("D4", "SS14", "Device:D_Schottky", "Diode_SMD:D_SMA", 86.36, 40.64, 126.0, 146.0, 2, "USB/Battery OR power path"),
    ComponentSpec("U5", "AP2112K-3.3", "Regulator_Linear:AP2112K-3.3", "Package_TO_SOT_SMD:SOT-23-5", 106.68, 40.64, 134.0, 146.0, 5, "Digital 3.3V 600mA LDO (VDD_3V3)"),
    ComponentSpec("L1", "10uH", "Device:L", "Inductor_SMD:L_0805_2012Metric", 106.68, 66.04, 125.0, 136.0, 2, "LC Pi-filter choke for AVDD"),
    ComponentSpec("U6", "MCP1700-3.3", "Regulator_Linear:MCP1700x-330xxTT", "Package_TO_SOT_SMD:SOT-23", 127.0, 66.04, 118.0, 132.0, 3, "Low-noise Analog 3.3V LDO (AVDD_3V3)"),
    ComponentSpec("U1", "MCP6002", "Amplifier_Operational:MCP6002-xSN", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", 152.4, 66.04, 112.0, 124.0, 8, "U1B: 1.65V VREF buffer; U1A: FSR buffer"),
    ComponentSpec("R1", "10k_1%", "Device:R", "Resistor_SMD:R_0805_2012Metric", 142.24, 53.34, 107.0, 128.0, 2, "Virtual ground upper divider"),
    ComponentSpec("R2", "10k_1%", "Device:R", "Resistor_SMD:R_0805_2012Metric", 142.24, 78.74, 107.0, 121.0, 2, "Virtual ground lower divider"),
    ComponentSpec("C1", "1uF", "Device:C", "Capacitor_SMD:C_0805_2012Metric", 147.32, 78.74, 110.0, 128.0, 2, "Virtual ground bypass capacitor"),

    # --- Block 2: 3-Wavelength TDM Constant-Current Emitters ---
    ComponentSpec("D1", "LED_660nm", "Device:LED", "LED_THT:LED_D5.0mm", 66.04, 106.68, 106.0, 108.0, 2, "660nm Red emitter (PPG/blood volume)"),
    ComponentSpec("Q1", "2N2222A", "Transistor_BJT:2N2222", "Package_TO_SOT_THT:TO-92_Inline", 66.04, 121.92, 112.0, 108.0, 3, "660nm drive switch"),
    ComponentSpec("Q2", "BC547", "Transistor_BJT:BC547", "Package_TO_SOT_THT:TO-92_Inline", 53.34, 129.54, 116.0, 108.0, 3, "660nm current-sense clamp"),
    ComponentSpec("R3", "1k", "Device:R", "Resistor_SMD:R_0805_2012Metric", 43.18, 121.92, 112.0, 113.0, 2, "Q1 base drive resistor"),
    ComponentSpec("R_S1", "33R_1%", "Device:R", "Resistor_SMD:R_0805_2012Metric", 66.04, 137.16, 116.0, 113.0, 2, "660nm 20mA current sense"),

    ComponentSpec("D2", "LED_940nm_IR333A", "Device:LED", "LED_THT:LED_D5.0mm", 96.52, 106.68, 106.0, 114.0, 2, "940nm NIR emitter (PPG + scattering)"),
    ComponentSpec("Q3", "2N2222A", "Transistor_BJT:2N2222", "Package_TO_SOT_THT:TO-92_Inline", 96.52, 121.92, 122.0, 108.0, 3, "940nm drive switch"),
    ComponentSpec("Q4", "BC547", "Transistor_BJT:BC547", "Package_TO_SOT_THT:TO-92_Inline", 83.82, 129.54, 126.0, 108.0, 3, "940nm current-sense clamp"),
    ComponentSpec("R5", "1k", "Device:R", "Resistor_SMD:R_0805_2012Metric", 76.2, 121.92, 122.0, 113.0, 2, "Q3 base drive resistor"),
    ComponentSpec("R_S2", "22R_1%", "Device:R", "Resistor_SMD:R_0805_2012Metric", 96.52, 137.16, 126.0, 113.0, 2, "940nm 30mA current sense"),

    ComponentSpec("D3", "LED_1450nm_SWIR", "Device:LED", "LED_THT:LED_D5.0mm", 127.0, 106.68, 106.0, 120.0, 2, "1450nm SWIR emitter (water/overtone)"),
    ComponentSpec("Q5", "2N2222A", "Transistor_BJT:2N2222", "Package_TO_SOT_THT:TO-92_Inline", 127.0, 121.92, 132.0, 108.0, 3, "1450nm drive switch"),
    ComponentSpec("Q6", "BC547", "Transistor_BJT:BC547", "Package_TO_SOT_THT:TO-92_Inline", 114.3, 129.54, 136.0, 108.0, 3, "1450nm current-sense clamp"),
    ComponentSpec("R7", "1k", "Device:R", "Resistor_SMD:R_0805_2012Metric", 106.68, 121.92, 132.0, 113.0, 2, "Q5 base drive resistor"),
    ComponentSpec("R_S3", "22R_1%", "Device:R", "Resistor_SMD:R_0805_2012Metric", 127.0, 137.16, 136.0, 113.0, 2, "1450nm 30mA current sense"),

    # --- Block 3: Dual-Band Photodiode TIAs ---
    ComponentSpec("PD1", "BPW34", "Device:D_Photo", "OptoDevice:Osram_BPW34", 182.88, 66.04, 108.0, 135.0, 2, "Silicon PIN photodiode (400-1100nm)"),
    ComponentSpec("U2", "MCP6002", "Amplifier_Operational:MCP6002-xSN", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", 205.74, 66.04, 120.0, 125.0, 8, "BPW34 TIA + 3.39kHz anti-alias buffer"),
    ComponentSpec("R_FA", "100k_1%", "Device:R", "Resistor_SMD:R_0805_2012Metric", 205.74, 50.8, 120.0, 120.0, 2, "BPW34 TIA feedback gain"),
    ComponentSpec("C_FA", "47pF", "Device:C", "Capacitor_SMD:C_0805_2012Metric", 215.9, 50.8, 123.0, 120.0, 2, "BPW34 TIA stability cap (33.8kHz)"),
    ComponentSpec("R_L1", "10k", "Device:R", "Resistor_SMD:R_0805_2012Metric", 226.06, 66.04, 126.0, 125.0, 2, "Stage-2 anti-alias resistor"),
    ComponentSpec("C_L1", "4.7nF", "Device:C", "Capacitor_SMD:C_0805_2012Metric", 233.68, 76.2, 129.0, 125.0, 2, "Stage-2 anti-alias cap (3.39kHz)"),

    ComponentSpec("PD2", "FGA-10_InGaAs", "Device:D_Photo", "Package_TO_SOT_THT:TO-46-2", 182.88, 111.76, 108.0, 141.0, 2, "InGaAs photodiode (800-1800nm SWIR)"),
    ComponentSpec("U3", "MCP6002", "Amplifier_Operational:MCP6002-xSN", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", 205.74, 111.76, 135.0, 125.0, 8, "FGA-10 TIA + 3.39kHz anti-alias buffer"),
    ComponentSpec("R_FB", "220k_1%", "Device:R", "Resistor_SMD:R_0805_2012Metric", 205.74, 96.52, 135.0, 120.0, 2, "FGA-10 TIA feedback gain"),
    ComponentSpec("C_FB", "47pF", "Device:C", "Capacitor_SMD:C_0805_2012Metric", 215.9, 96.52, 138.0, 120.0, 2, "FGA-10 TIA stability cap (15.4kHz)"),
    ComponentSpec("R_L2", "10k", "Device:R", "Resistor_SMD:R_0805_2012Metric", 226.06, 111.76, 141.0, 125.0, 2, "Stage-2 anti-alias resistor"),
    ComponentSpec("C_L2", "4.7nF", "Device:C", "Capacitor_SMD:C_0805_2012Metric", 233.68, 121.92, 144.0, 125.0, 2, "Stage-2 anti-alias cap (3.39kHz)"),

    # --- Block 4: Confounder Compensation Sensors ---
    ComponentSpec("FSR1", "FSR-402", "Sensor:Force_Sensor_FSR", "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical", 182.88, 147.32, 108.0, 128.0, 2, "Finger contact pressure sensor"),
    ComponentSpec("R9", "10k_1%", "Device:R", "Resistor_SMD:R_0805_2012Metric", 195.58, 157.48, 114.0, 130.0, 2, "FSR force voltage divider"),
    ComponentSpec("TH1", "NTC_10k_3950", "Device:Thermistor_NTC", "Resistor_THT:R_Axial_DIN0204_L3.6mm_D1.6mm_P2.54mm_Vertical", 218.44, 157.48, 114.0, 136.0, 2, "Skin surface temperature thermistor"),
    ComponentSpec("R10", "10k_0.1%", "Device:R", "Resistor_SMD:R_0805_2012Metric", 218.44, 142.24, 118.0, 138.0, 2, "Precision temperature bridge reference"),
    ComponentSpec("C_T", "100nF", "Device:C", "Capacitor_SMD:C_0805_2012Metric", 228.6, 157.48, 121.0, 138.0, 2, "Thermistor RC noise bypass"),

    # --- Block 5: 16-bit ADC, ESP32-S3 Edge-AI & Standalone UI ---
    ComponentSpec("U7", "ADS1115IDGS", "Analog_ADC:ADS1115IDGS", "Package_SO:MSOP-10_3x3mm_P0.5mm", 269.24, 76.2, 148.0, 132.0, 10, "16-bit 860 SPS Delta-Sigma ADC"),
    ComponentSpec("U8", "ESP32-S3-WROOM-1", "RF_Module:ESP32-S3-WROOM-1", "RF_Module:ESP32-S3-WROOM-1", 320.04, 88.9, 164.0, 125.0, 41, "Standalone Edge-AI MCU (TFLite Micro / XGBoost)"),
    ComponentSpec("J2", "OLED_SH1106_1.3", "Connector_Generic:Conn_01x04", "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical", 320.04, 144.78, 164.0, 146.0, 4, "Standalone I2C 1.3in OLED display"),
    ComponentSpec("J3", "MicroSD_SPI", "Connector:Micro_SD_Card", "Connector_Card:microSD_HC_Hirose_DM3AT-SF-PEJM5", 355.6, 144.78, 166.0, 108.0, 9, "Anonymized raw PPG waveform logger"),
    ComponentSpec("BZ1", "Piezo_Buzzer", "Device:Buzzer", "Buzzer_Beeper:Buzzer_12x9.5RM7.6", 355.6, 114.3, 153.0, 148.0, 2, "Capture-complete audio feedback"),
]


def _make_symbol_def(lib_id: str, pads: int) -> str:
    """Create a minimal valid embedded symbol definition so KiCad loads without external libs."""
    pins = []
    for i in range(1, min(pads, 16) + 1):
        side_y = 2.54 * ((i - 1) - (min(pads, 16) - 1) / 2.0)
        pins.append(
            f'        (pin passive line (at -7.62 {side_y:.2f} 0) (length 2.54) '
            f'(name "P{i}" (effects (font (size 1.016 1.016)))) '
            f'(number "{i}" (effects (font (size 1.016 1.016)))))'
        )
    pin_block = "\n".join(pins)
    return (
        f'    (symbol "{lib_id}" (in_bom yes) (on_board yes)\n'
        f'      (property "Reference" "U" (at 0 5.08 0) (effects (font (size 1.27 1.27))))\n'
        f'      (property "Value" "{lib_id.split(":")[-1]}" (at 0 -5.08 0) (effects (font (size 1.27 1.27))))\n'
        f'      (property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))\n'
        f'      (symbol "{lib_id.split(":")[-1]}_1_1"\n'
        f'        (rectangle (start -5.08 -3.81) (end 5.08 3.81) (stroke (width 0.254) (type default)) (fill (type background)))\n'
        f'{pin_block}\n'
        f'      )\n'
        f'    )'
    )


def build_project(out_dir: Path) -> dict[str, str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    pro_path = out_dir / "glucometer_v3.kicad_pro"
    sch_path = out_dir / "glucometer_v3.kicad_sch"
    pcb_path = out_dir / "glucometer_v3.kicad_pcb"
    bom_path = out_dir / "glucometer_v3_bom.csv"

    # 1. .kicad_pro
    pro_data = {
        "board": {
            "design_settings": {
                "defaults": {"board_outline_line_width": 0.1, "copper_line_width": 0.25},
                "rules": {"min_clearance": 0.2, "min_track_width": 0.2},
            }
        },
        "meta": {"filename": pro_path.name, "version": 1},
        "net_settings": {
            "classes": [
                {"clearance": 0.2, "name": "Default", "track_width": 0.25, "via_diameter": 0.6, "via_drill": 0.3},
                {"clearance": 0.25, "name": "Power", "track_width": 0.6, "via_diameter": 0.8, "via_drill": 0.4},
            ]
        },
        "sheets": [[_uid(), "Root"]],
    }
    pro_path.write_text(json.dumps(pro_data, indent=2), encoding="utf-8")

    # 2. .kicad_sch
    unique_libs: dict[str, int] = {}
    for c in COMPONENTS:
        unique_libs.setdefault(c.lib_id, c.pads)

    lib_defs = "\n".join(_make_symbol_def(lib_id, pads) for lib_id, pads in unique_libs.items())
    placed = []
    for c in COMPONENTS:
        placed.append(
            f'  (symbol (lib_id "{c.lib_id}") (at {c.sch_x} {c.sch_y} 0) (unit 1)\n'
            f'    (in_bom yes) (on_board yes) (dnp no) (uuid "{_uid()}")\n'
            f'    (property "Reference" "{c.ref}" (at {c.sch_x} {c.sch_y - 4.5:.2f} 0) (effects (font (size 1.27 1.27))))\n'
            f'    (property "Value" "{c.value}" (at {c.sch_x} {c.sch_y + 4.5:.2f} 0) (effects (font (size 1.27 1.27))))\n'
            f'    (property "Footprint" "{c.footprint}" (at {c.sch_x} {c.sch_y} 0) (effects (font (size 1.0 1.0)) hide))\n'
            f'  )'
        )

    nets = [
        # Power & virtual ground (source + destinations)
        ("VDD_3V3", 116.84, 38.1),
        ("VDD_3V3", 58.42, 101.6),
        ("VDD_3V3", 312.42, 81.28),
        ("AVDD_3V3", 137.16, 63.5),
        ("AVDD_3V3", 198.12, 58.42),
        ("AVDD_3V3", 261.62, 68.58),
        ("VREF_1V65", 162.56, 63.5),
        ("VREF_1V65", 175.26, 66.04),
        ("VREF_1V65", 175.26, 111.76),
        # Optical TDM control (ESP32 -> Emitter drivers)
        ("TDM_660", 33.02, 121.92),
        ("TDM_660", 312.42, 86.36),
        ("TDM_940", 71.12, 121.92),
        ("TDM_940", 312.42, 88.9),
        ("TDM_1450", 101.6, 121.92),
        ("TDM_1450", 312.42, 91.44),
        # Analog sensor channels -> ADS1115
        ("ADC_AIN0_VISNIR", 243.84, 66.04),
        ("ADC_AIN0_VISNIR", 261.62, 73.66),
        ("ADC_AIN1_SWIR", 243.84, 111.76),
        ("ADC_AIN1_SWIR", 261.62, 76.2),
        ("ADC_AIN2_FORCE", 205.74, 147.32),
        ("ADC_AIN2_FORCE", 261.62, 78.74),
        ("ADC_AIN3_TEMP", 236.22, 147.32),
        ("ADC_AIN3_TEMP", 261.62, 81.28),
        # Digital I2C & IRQ (ADS1115 <-> ESP32-S3 <-> OLED)
        ("I2C_SDA", 289.56, 78.74),
        ("I2C_SDA", 312.42, 96.52),
        ("I2C_SDA", 312.42, 142.24),
        ("I2C_SCL", 289.56, 83.82),
        ("I2C_SCL", 312.42, 99.06),
        ("I2C_SCL", 312.42, 144.78),
        ("ADC_RDY_IRQ", 289.56, 88.9),
        ("ADC_RDY_IRQ", 312.42, 93.98),
    ]
    labels_sexpr = "\n".join(
        f'  (global_label "{name}" (shape bidirectional) (at {lx} {ly} 0) (effects (font (size 1.27 1.27))) (uuid "{_uid()}"))'
        for name, lx, ly in nets
    )

    wire_pairs = [
        (48.26, 40.64, 58.42, 40.64),     # J1 -> U4
        (73.66, 40.64, 78.74, 40.64),     # U4 -> D4
        (93.98, 40.64, 99.06, 40.64),     # D4 -> U5
        (114.3, 40.64, 116.84, 38.1),     # U5 -> VDD_3V3
        (106.68, 48.26, 106.68, 63.5),    # VBUS/VDD -> L1
        (114.3, 66.04, 119.38, 66.04),    # L1 -> U6
        (134.62, 66.04, 137.16, 63.5),    # U6 -> AVDD_3V3
        (142.24, 58.42, 142.24, 73.66),   # R1 -> R2 virtual ground divider
        (142.24, 66.04, 147.32, 66.04),   # Divider -> U1B
        (157.48, 66.04, 162.56, 63.5),    # U1B -> VREF_1V65
        (33.02, 121.92, 38.1, 121.92),    # TDM_660 -> R3
        (48.26, 121.92, 58.42, 121.92),   # R3 -> Q1
        (66.04, 111.76, 66.04, 116.84),   # D1 -> Q1
        (66.04, 127.0, 66.04, 132.08),    # Q1 -> R_S1
        (71.12, 121.92, 73.66, 121.92),   # TDM_940 -> R5
        (81.28, 121.92, 88.9, 121.92),    # R5 -> Q3
        (96.52, 111.76, 96.52, 116.84),   # D2 -> Q3
        (96.52, 127.0, 96.52, 132.08),    # Q3 -> R_S2
        (101.6, 121.92, 104.14, 121.92),  # TDM_1450 -> R7
        (111.76, 121.92, 119.38, 121.92), # R7 -> Q5
        (127.0, 111.76, 127.0, 116.84),   # D3 -> Q5
        (127.0, 127.0, 127.0, 132.08),    # Q5 -> R_S3
        (190.5, 66.04, 198.12, 66.04),    # PD1 -> U2A
        (213.36, 66.04, 220.98, 66.04),   # U2A -> R_L1
        (231.14, 66.04, 243.84, 66.04),   # R_L1/U2B -> ADC_AIN0_VISNIR
        (190.5, 111.76, 198.12, 111.76),  # PD2 -> U3A
        (213.36, 111.76, 220.98, 111.76), # U3A -> R_L2
        (231.14, 111.76, 243.84, 111.76), # R_L2/U3B -> ADC_AIN1_SWIR
        (190.5, 147.32, 205.74, 147.32),  # FSR1 -> ADC_AIN2_FORCE
        (223.52, 147.32, 236.22, 147.32), # TH1 -> ADC_AIN3_TEMP
        (276.86, 78.74, 289.56, 78.74),   # U7 -> I2C_SDA
        (276.86, 83.82, 289.56, 83.82),   # U7 -> I2C_SCL
        (276.86, 88.9, 289.56, 88.9),     # U7 -> ADC_RDY_IRQ
    ]
    wires_sexpr = "\n".join(
        f'  (wire (pts (xy {x1} {y1}) (xy {x2} {y2})) (stroke (width 0) (type default)) (uuid "{_uid()}"))'
        for x1, y1, x2, y2 in wire_pairs
    )

    sch_text = (
        f'(kicad_sch\n'
        f'  (version 20231120)\n'
        f'  (generator "build_glucometer_kicad.py")\n'
        f'  (generator_version "3.1")\n'
        f'  (uuid "{_uid()}")\n'
        f'  (paper "A3")\n'
        f'  (title_block\n'
        f'    (title "Non-Invasive Glucometer V3.0 — Standalone Edge-AI")\n'
        f'    (comment 1 "660nm+940nm+1450nm TDM | BPW34+FGA-10 TIAs | FSR-402+NTC | ADS1115+ESP32-S3")\n'
        f'  )\n'
        f'  (lib_symbols\n{lib_defs}\n  )\n'
        f'{chr(10).join(placed)}\n'
        f'{wires_sexpr}\n'
        f'{labels_sexpr}\n'
        f'  (sheet_instances (path "/" (page "1")))\n'
        f')\n'
    )
    sch_path.write_text(sch_text, encoding="utf-8")

    # 3. .kicad_pcb (78mm x 56mm compact handheld PCB: 100..178 x 100..156)
    fp_blocks = []
    for c in COMPONENTS:
        pad_lines = []
        if "SOIC-8" in c.footprint:
            for p in range(1, 9):
                row_y = 2.6 if p <= 4 else -2.6
                col_x = ((p - 1) % 4 - 1.5) * 1.27
                pad_lines.append(f'    (pad "{p}" smd rect (at {col_x:.2f} {row_y:.2f}) (size 0.6 1.5) (layers "F.Cu" "F.Paste" "F.Mask"))')
        elif "MSOP-10" in c.footprint:
            for p in range(1, 11):
                row_y = 2.2 if p <= 5 else -2.2
                col_x = ((p - 1) % 5 - 2.0) * 0.5
                pad_lines.append(f'    (pad "{p}" smd rect (at {col_x:.2f} {row_y:.2f}) (size 0.3 1.0) (layers "F.Cu" "F.Paste" "F.Mask"))')
        elif "0805" in c.footprint or c.pads == 2:
            pad_lines.append('    (pad "1" smd rect (at -0.95 0) (size 1.0 1.25) (layers "F.Cu" "F.Paste" "F.Mask"))')
            pad_lines.append('    (pad "2" smd rect (at 0.95 0) (size 1.0 1.25) (layers "F.Cu" "F.Paste" "F.Mask"))')
        else:
            for p in range(1, min(c.pads, 8) + 1):
                px = (p - 1) * 1.27 - 1.9
                pad_lines.append(f'    (pad "{p}" smd rect (at {px:.2f} 0) (size 0.8 1.2) (layers "F.Cu" "F.Paste" "F.Mask"))')
        fp_blocks.append(
            f'  (footprint "{c.footprint}" (layer "F.Cu")\n'
            f'    (uuid "{_uid()}")\n'
            f'    (at {c.pcb_x} {c.pcb_y})\n'
            f'    (property "Reference" "{c.ref}" (at 0 -2.2) (layer "F.SilkS") (uuid "{_uid()}") (effects (font (size 0.8 0.8) (thickness 0.12))))\n'
            f'    (property "Value" "{c.value}" (at 0 2.2) (layer "F.Fab") (uuid "{_uid()}") (effects (font (size 0.8 0.8) (thickness 0.12))))\n'
            f'{chr(10).join(pad_lines)}\n'
            f'  )'
        )

    pcb_tracks = [
        (108.0, 148.0, 118.0, 145.0, 0.5, "F.Cu"),  # USB -> TP4056
        (118.0, 145.0, 126.0, 146.0, 0.5, "F.Cu"),  # TP4056 -> SS14
        (126.0, 146.0, 134.0, 146.0, 0.5, "F.Cu"),  # SS14 -> AP2112K
        (126.0, 146.0, 125.0, 136.0, 0.4, "B.Cu"),  # Power -> LC choke
        (125.0, 136.0, 118.0, 132.0, 0.4, "F.Cu"),  # LC choke -> MCP1700
        (118.0, 132.0, 112.0, 124.0, 0.35, "F.Cu"), # AVDD -> U1 VREF
        (108.0, 135.0, 120.0, 125.0, 0.25, "F.Cu"), # PD1 BPW34 -> U2 TIA
        (120.0, 125.0, 148.0, 132.0, 0.25, "F.Cu"), # U2 -> ADS1115 AIN0
        (108.0, 141.0, 135.0, 125.0, 0.25, "B.Cu"), # PD2 FGA-10 -> U3 TIA
        (135.0, 125.0, 148.0, 132.0, 0.25, "B.Cu"), # U3 -> ADS1115 AIN1
        (108.0, 128.0, 112.0, 124.0, 0.25, "F.Cu"), # FSR1 -> U1A
        (114.0, 136.0, 148.0, 132.0, 0.25, "B.Cu"), # NTC -> ADS1115 AIN3
        (148.0, 132.0, 164.0, 125.0, 0.25, "F.Cu"), # ADS1115 I2C/IRQ -> ESP32-S3
        (164.0, 125.0, 164.0, 146.0, 0.25, "F.Cu"), # ESP32-S3 I2C -> OLED
        (164.0, 125.0, 166.0, 108.0, 0.25, "F.Cu"), # ESP32-S3 SPI -> MicroSD
        (164.0, 125.0, 112.0, 108.0, 0.25, "B.Cu"), # ESP32-S3 TDM -> Emitters
    ]
    tracks_sexpr = "\n".join(
        f'  (segment (start {x1} {y1}) (end {x2} {y2}) (width {w}) (layer "{layer}") (net 0) (uuid "{_uid()}"))'
        for x1, y1, x2, y2, w, layer in pcb_tracks
    )

    pcb_text = (
        f'(kicad_pcb\n'
        f'  (version 20240108)\n'
        f'  (generator "build_glucometer_kicad.py")\n'
        f'  (generator_version "3.1")\n'
        f'  (general (thickness 1.6) (legacy_teardrops no))\n'
        f'  (paper "A4")\n'
        f'  (layers\n'
        f'    (0 "F.Cu" signal)\n'
        f'    (31 "B.Cu" signal)\n'
        f'    (36 "B.SilkS" user "B.Silkscreen")\n'
        f'    (37 "F.SilkS" user "F.Silkscreen")\n'
        f'    (44 "Edge.Cuts" user)\n'
        f'    (46 "B.CrtYd" user "B.Courtyard")\n'
        f'    (47 "F.CrtYd" user "F.Courtyard")\n'
        f'    (48 "B.Fab" user)\n'
        f'    (49 "F.Fab" user)\n'
        f'  )\n'
        f'  (setup (pad_to_mask_clearance 0.05))\n'
        f'  (net 0 "")\n'
        f'  (gr_rect (start 100 100) (end 178 156) (stroke (width 0.1) (type default)) (fill none) (layer "Edge.Cuts") (uuid "{_uid()}"))\n'
        f'  (gr_text "ANALOG ZONE (AVDD/AGND)" (at 122 103) (layer "F.SilkS") (uuid "{_uid()}") (effects (font (size 1.2 1.2) (thickness 0.2))))\n'
        f'  (gr_text "DIGITAL / RF ZONE (ESP32-S3)" (at 160 103) (layer "F.SilkS") (uuid "{_uid()}") (effects (font (size 1.2 1.2) (thickness 0.2))))\n'
        f'{chr(10).join(fp_blocks)}\n'
        f'{tracks_sexpr}\n'
        f')\n'
    )
    pcb_path.write_text(pcb_text, encoding="utf-8")

    # 4. BOM CSV
    with bom_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Ref", "Value", "Footprint", "Lib_Symbol", "Use_Case"])
        for c in COMPONENTS:
            w.writerow([c.ref, c.value, c.footprint, c.lib_id, c.role])

    return {
        "project": str(pro_path),
        "schematic": str(sch_path),
        "pcb": str(pcb_path),
        "bom": str(bom_path),
    }


if __name__ == "__main__":
    result = build_project(Path(__file__).resolve().parent)
    print(json.dumps(result, indent=2))
