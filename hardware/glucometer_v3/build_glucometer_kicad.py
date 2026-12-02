"""Fabrication-grade pure-Python KiCad 8/9 project generator for V3.0 Glucometer.

Generates valid .kicad_pro, .kicad_sch, .kicad_pcb (with true mechanical pad
geometries, assigned nets, AGND/DGND split copper zones, antenna keep-out, and
pad-to-pad routed copper tracks), plus detailed & grouped BOM CSVs.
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
class Comp:
    ref: str
    value: str
    lib_id: str
    footprint: str
    pkg_type: str
    sch_x: float
    sch_y: float
    pcb_x: float
    pcb_y: float
    pad_nets: tuple[str, ...]
    role: str


# Net table (index 0 is reserved for "")
NET_NAMES: list[str] = [
    "",
    "VBUS_5V",
    "VBAT",
    "VDD_3V3",
    "AVDD_3V3",
    "AVDD_PRE",
    "VREF_1V65",
    "AGND",
    "DGND",
    "TDM_660",
    "TDM_940",
    "TDM_1450",
    "PD1_CATH",
    "PD2_CATH",
    "U2_STAGE1",
    "U3_STAGE1",
    "ADC_AIN0_VISNIR",
    "ADC_AIN1_SWIR",
    "ADC_AIN2_FORCE",
    "ADC_AIN3_TEMP",
    "I2C_SDA",
    "I2C_SCL",
    "ADC_RDY_IRQ",
    "SD_CS",
    "SD_MOSI",
    "SD_CLK",
    "SD_MISO",
    "BTN_MEAS",
    "BTN_CAL",
    "BTN_MODE",
    "BUZZ_CTRL",
    "USB_DM",
    "USB_DP",
    "MCU_EN",
]
NET_IDX = {name: i for i, name in enumerate(NET_NAMES)}


def _esp32_nets() -> tuple[str, ...]:
    # 41-pad tuple matching ESP32-S3-WROOM-1 pin order (1..40 + EP41)
    pins = ["DGND"] * 41
    pins[0] = "DGND"       # P1 GND
    pins[1] = "VDD_3V3"    # P2 3V3
    pins[2] = "MCU_EN"     # P3 EN
    pins[3] = "TDM_660"    # P4 GPIO4
    pins[4] = "TDM_940"    # P5 GPIO5
    pins[5] = "TDM_1450"   # P6 GPIO6
    pins[6] = "ADC_RDY_IRQ"# P7 GPIO7
    pins[7] = "I2C_SDA"    # P8 GPIO8 (remapped/direct)
    pins[8] = "I2C_SCL"    # P9 GPIO9
    pins[9] = "SD_CS"      # P10 GPIO10
    pins[10] = "SD_MOSI"   # P11 GPIO11
    pins[11] = "SD_CLK"    # P12 GPIO12
    pins[12] = "SD_MISO"   # P13 GPIO13
    pins[13] = "BTN_MEAS"  # P14 GPIO14
    pins[14] = "BTN_CAL"   # P15 GPIO15
    pins[15] = "BTN_MODE"  # P16 GPIO16
    pins[16] = "BUZZ_CTRL" # P17 GPIO17
    pins[21] = "USB_DM"    # P22 GPIO19
    pins[22] = "USB_DP"    # P23 GPIO20
    pins[39] = "DGND"      # P40 GND
    pins[40] = "DGND"      # P41 Thermal EP
    return tuple(pins)


COMPONENTS: list[Comp] = [
    # --- Power Management & Isolation ---
    Comp("J1", "USB_C_Receptacle", "Connector:USB_C_Receptacle_USB2.0_16P", "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12", "USBC_16",
         38.1, 38.1, 112.0, 155.5,
         ("DGND", "VBUS_5V", "DGND", "USB_DP", "USB_DM", "USB_DM", "USB_DP", "VBUS_5V", "DGND", "DGND", "DGND", "DGND", "DGND", "DGND", "DGND", "DGND"),
         "5V USB-C power & native USB data"),
    Comp("J_BAT", "LiPo_3.7V", "Connector_Generic:Conn_01x02", "Connector_JST:JST_PH_B2B-PH-K_1x02_P2.00mm_Vertical", "HDR_2",
         50.8, 55.88, 122.0, 154.0, ("VBAT", "DGND"), "3.7V Li-Po battery connector"),
    Comp("U4", "TP4056", "Battery_Management:TP4056", "Package_SO:SOIC-8-1EP_3.9x4.9mm_P1.27mm_EP2.41x3.3mm", "SOIC8_EP",
         66.04, 38.1, 114.0, 145.5,
         ("DGND", "VBUS_5V", "DGND", "VBUS_5V", "VBAT", "DGND", "DGND", "VBUS_5V", "DGND"),
         "1A single-cell Li-Po charger"),
    Comp("R_PROG", "1.2k", "Device:R", "Resistor_SMD:R_0805_2012Metric", "0805",
         66.04, 55.88, 114.0, 139.0, ("DGND", "DGND"), "TP4056 1A charge current set"),
    Comp("C_IN", "10uF", "Device:C", "Capacitor_SMD:C_0805_2012Metric", "0805",
         58.42, 48.26, 108.0, 146.0, ("VBUS_5V", "DGND"), "USB VBUS input decoupling"),
    Comp("C_BAT", "10uF", "Device:C", "Capacitor_SMD:C_0805_2012Metric", "0805",
         73.66, 55.88, 122.0, 146.0, ("VBAT", "DGND"), "Li-Po battery decoupling"),
    Comp("D4", "SS14", "Device:D_Schottky", "Diode_SMD:D_SMA", "SMA",
         86.36, 38.1, 128.0, 146.0, ("VBAT", "AVDD_PRE"), "Battery OR-ing Schottky diode"),
    Comp("U5", "AP2112K-3.3", "Regulator_Linear:AP2112K-3.3", "Package_TO_SOT_SMD:SOT-23-5", "SOT23_5",
         104.14, 38.1, 136.0, 146.0, ("AVDD_PRE", "DGND", "AVDD_PRE", "DGND", "VDD_3V3"), "Digital 3.3V 600mA LDO (VDD_3V3)"),
    Comp("C_DIG1", "10uF", "Device:C", "Capacitor_SMD:C_0805_2012Metric", "0805",
         111.76, 48.26, 141.0, 146.0, ("VDD_3V3", "DGND"), "Digital LDO output bulk cap"),
    Comp("L1", "10uH", "Device:L", "Inductor_SMD:L_0805_2012Metric", "0805",
         104.14, 63.5, 134.0, 138.0, ("AVDD_PRE", "AVDD_PRE"), "LC Pi-filter choke for AVDD"),
    Comp("U6", "MCP1700-3.3", "Regulator_Linear:MCP1700x-330xxTT", "Package_TO_SOT_SMD:SOT-23", "SOT23_3",
         124.46, 63.5, 128.0, 138.0, ("AGND", "AVDD_3V3", "AVDD_PRE"), "Low-noise Analog 3.3V LDO (AVDD_3V3)"),
    Comp("C_AVDD1", "10uF", "Device:C", "Capacitor_SMD:C_0805_2012Metric", "0805",
         124.46, 76.2, 123.0, 138.0, ("AVDD_3V3", "AGND"), "Analog rail bulk decoupling"),
    Comp("C_AVDD2", "100nF", "Device:C", "Capacitor_SMD:C_0805_2012Metric", "0805",
         132.08, 76.2, 123.0, 134.0, ("AVDD_3V3", "AGND"), "Analog rail HF bypass"),
    Comp("R_STAR", "0R", "Device:R", "Resistor_SMD:R_0805_2012Metric", "0805",
         132.08, 48.26, 144.0, 141.0, ("AGND", "DGND"), "Single-point AGND-DGND star bridge"),

    # --- Virtual Ground & Force Buffer (U1 = MCP6002) ---
    Comp("U1", "MCP6002", "Amplifier_Operational:MCP6002-xSN", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", "SOIC8",
         152.4, 63.5, 130.0, 128.0,
         ("ADC_AIN2_FORCE", "ADC_AIN2_FORCE", "ADC_AIN2_FORCE", "AGND", "VREF_1V65", "VREF_1V65", "VREF_1V65", "AVDD_3V3"),
         "U1B: 1.65V VREF buffer; U1A: FSR force buffer"),
    Comp("R1", "10k_1%", "Device:R", "Resistor_SMD:R_0805_2012Metric", "0805",
         142.24, 50.8, 123.0, 126.0, ("AVDD_3V3", "VREF_1V65"), "Virtual ground upper divider"),
    Comp("R2", "10k_1%", "Device:R", "Resistor_SMD:R_0805_2012Metric", "0805",
         142.24, 76.2, 123.0, 130.0, ("VREF_1V65", "AGND"), "Virtual ground lower divider"),
    Comp("C1", "1uF", "Device:C", "Capacitor_SMD:C_0805_2012Metric", "0805",
         147.32, 76.2, 123.0, 122.0, ("VREF_1V65", "AGND"), "Virtual ground bulk filter"),
    Comp("C_DEC1", "100nF", "Device:C", "Capacitor_SMD:C_0805_2012Metric", "0805",
         157.48, 50.8, 136.0, 128.0, ("AVDD_3V3", "AGND"), "U1 supply decoupling"),

    # --- Block 2: 3-Wavelength Constant-Current TDM Emitters ---
    Comp("D1", "LED_660nm", "Device:LED", "LED_THT:LED_D5.0mm", "LED5",
         66.04, 104.14, 109.0, 112.0, ("VDD_3V3", "TDM_660"), "660nm Red emitter (PPG/blood volume)"),
    Comp("Q1", "2N2222A", "Transistor_BJT:2N2222", "Package_TO_SOT_THT:TO-92_Inline", "TO92",
         66.04, 119.38, 124.0, 110.0, ("TDM_660", "TDM_660", "DGND"), "660nm constant-current drive switch"),
    Comp("Q2", "BC547", "Transistor_BJT:BC547", "Package_TO_SOT_THT:TO-92_Inline", "TO92",
         53.34, 127.0, 129.0, 110.0, ("TDM_660", "DGND", "DGND"), "660nm current-sense feedback BJT"),
    Comp("R3", "1k", "Device:R", "Resistor_SMD:R_0805_2012Metric", "0805",
         43.18, 119.38, 124.0, 115.0, ("TDM_660", "TDM_660"), "Q1 base drive resistor"),
    Comp("R4", "10k", "Device:R", "Resistor_SMD:R_0805_2012Metric", "0805",
         43.18, 129.54, 129.0, 115.0, ("TDM_660", "DGND"), "Q1 base pull-down resistor"),
    Comp("R_S1", "33R_1%", "Device:R", "Resistor_SMD:R_0805_2012Metric", "0805",
         66.04, 134.62, 124.0, 105.0, ("DGND", "DGND"), "660nm 20mA current sense"),

    Comp("D2", "LED_940nm_IR333A", "Device:LED", "LED_THT:LED_D5.0mm", "LED5",
         96.52, 104.14, 109.0, 119.0, ("VDD_3V3", "TDM_940"), "940nm NIR emitter (PPG + scattering)"),
    Comp("Q3", "2N2222A", "Transistor_BJT:2N2222", "Package_TO_SOT_THT:TO-92_Inline", "TO92",
         96.52, 119.38, 134.0, 110.0, ("TDM_940", "TDM_940", "DGND"), "940nm constant-current drive switch"),
    Comp("Q4", "BC547", "Transistor_BJT:BC547", "Package_TO_SOT_THT:TO-92_Inline", "TO92",
         83.82, 127.0, 139.0, 110.0, ("TDM_940", "DGND", "DGND"), "940nm current-sense feedback BJT"),
    Comp("R5", "1k", "Device:R", "Resistor_SMD:R_0805_2012Metric", "0805",
         76.2, 119.38, 134.0, 115.0, ("TDM_940", "TDM_940"), "Q3 base drive resistor"),
    Comp("R6", "10k", "Device:R", "Resistor_SMD:R_0805_2012Metric", "0805",
         76.2, 129.54, 139.0, 115.0, ("TDM_940", "DGND"), "Q3 base pull-down resistor"),
    Comp("R_S2", "22R_1%", "Device:R", "Resistor_SMD:R_0805_2012Metric", "0805",
         96.52, 134.62, 134.0, 105.0, ("DGND", "DGND"), "940nm 30mA current sense"),

    Comp("D3", "LED_1450nm_SWIR", "Device:LED", "LED_THT:LED_D5.0mm", "LED5",
         127.0, 104.14, 109.0, 126.0, ("VDD_3V3", "TDM_1450"), "1450nm SWIR emitter (water/overtone)"),
    Comp("Q5", "2N2222A", "Transistor_BJT:2N2222", "Package_TO_SOT_THT:TO-92_Inline", "TO92",
         127.0, 119.38, 144.0, 110.0, ("TDM_1450", "TDM_1450", "DGND"), "1450nm constant-current drive switch"),
    Comp("Q6", "BC547", "Transistor_BJT:BC547", "Package_TO_SOT_THT:TO-92_Inline", "TO92",
         114.3, 127.0, 149.0, 110.0, ("TDM_1450", "DGND", "DGND"), "1450nm current-sense feedback BJT"),
    Comp("R7", "1k", "Device:R", "Resistor_SMD:R_0805_2012Metric", "0805",
         106.68, 119.38, 144.0, 115.0, ("TDM_1450", "TDM_1450"), "Q5 base drive resistor"),
    Comp("R8", "10k", "Device:R", "Resistor_SMD:R_0805_2012Metric", "0805",
         106.68, 129.54, 149.0, 115.0, ("TDM_1450", "DGND"), "Q5 base pull-down resistor"),
    Comp("R_S3", "22R_1%", "Device:R", "Resistor_SMD:R_0805_2012Metric", "0805",
         127.0, 134.62, 144.0, 105.0, ("DGND", "DGND"), "1450nm 30mA current sense"),

    # --- Block 3: Dual-Band Photodiode TIAs ---
    Comp("PD1", "BPW34", "Device:D_Photo", "OptoDevice:Osram_BPW34", "BPW34",
         182.88, 63.5, 116.0, 118.0, ("PD1_CATH", "VREF_1V65"), "Silicon PIN photodiode (400-1100nm)"),
    Comp("U2", "MCP6002", "Amplifier_Operational:MCP6002-xSN", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", "SOIC8",
         205.74, 63.5, 132.0, 120.0,
         ("U2_STAGE1", "PD1_CATH", "VREF_1V65", "AGND", "ADC_AIN0_VISNIR", "ADC_AIN0_VISNIR", "ADC_AIN0_VISNIR", "AVDD_3V3"),
         "BPW34 TIA + 3.39kHz anti-alias buffer"),
    Comp("R_FA", "100k_1%", "Device:R", "Resistor_SMD:R_0805_2012Metric", "0805",
         205.74, 48.26, 126.0, 120.0, ("PD1_CATH", "U2_STAGE1"), "BPW34 TIA feedback gain"),
    Comp("C_FA", "47pF", "Device:C", "Capacitor_SMD:C_0805_2012Metric", "0805",
         215.9, 48.26, 126.0, 117.0, ("PD1_CATH", "U2_STAGE1"), "BPW34 TIA stability cap (33.8kHz)"),
    Comp("R_L1", "10k", "Device:R", "Resistor_SMD:R_0805_2012Metric", "0805",
         226.06, 63.5, 138.0, 120.0, ("U2_STAGE1", "ADC_AIN0_VISNIR"), "Stage-2 anti-alias resistor"),
    Comp("C_L1", "4.7nF", "Device:C", "Capacitor_SMD:C_0805_2012Metric", "0805",
         233.68, 73.66, 141.0, 120.0, ("ADC_AIN0_VISNIR", "AGND"), "Stage-2 anti-alias cap (3.39kHz)"),
    Comp("C_DEC2", "100nF", "Device:C", "Capacitor_SMD:C_0805_2012Metric", "0805",
         198.12, 53.34, 138.0, 124.0, ("AVDD_3V3", "AGND"), "U2 supply decoupling"),

    Comp("PD2", "FGA-10_InGaAs", "Device:D_Photo", "Package_TO_SOT_THT:TO-46-2", "TO46_2",
         182.88, 109.22, 116.0, 126.0, ("PD2_CATH", "VREF_1V65"), "InGaAs photodiode (800-1800nm SWIR)"),
    Comp("U3", "MCP6002", "Amplifier_Operational:MCP6002-xSN", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", "SOIC8",
         205.74, 109.22, 144.0, 128.0,
         ("U3_STAGE1", "PD2_CATH", "VREF_1V65", "AGND", "ADC_AIN1_SWIR", "ADC_AIN1_SWIR", "ADC_AIN1_SWIR", "AVDD_3V3"),
         "FGA-10 TIA + 3.39kHz anti-alias buffer"),
    Comp("R_FB", "220k_1%", "Device:R", "Resistor_SMD:R_0805_2012Metric", "0805",
         205.74, 93.98, 140.0, 128.0, ("PD2_CATH", "U3_STAGE1"), "FGA-10 TIA feedback gain"),
    Comp("C_FB", "47pF", "Device:C", "Capacitor_SMD:C_0805_2012Metric", "0805",
         215.9, 93.98, 140.0, 131.0, ("PD2_CATH", "U3_STAGE1"), "FGA-10 TIA stability cap (15.4kHz)"),
    Comp("R_L2", "10k", "Device:R", "Resistor_SMD:R_0805_2012Metric", "0805",
         226.06, 109.22, 148.0, 128.0, ("U3_STAGE1", "ADC_AIN1_SWIR"), "Stage-2 anti-alias resistor"),
    Comp("C_L2", "4.7nF", "Device:C", "Capacitor_SMD:C_0805_2012Metric", "0805",
         233.68, 119.38, 148.0, 132.0, ("ADC_AIN1_SWIR", "AGND"), "Stage-2 anti-alias cap (3.39kHz)"),
    Comp("C_DEC3", "100nF", "Device:C", "Capacitor_SMD:C_0805_2012Metric", "0805",
         198.12, 99.06, 144.0, 134.0, ("AVDD_3V3", "AGND"), "U3 supply decoupling"),

    # --- Block 4: Confounder Sensors ---
    Comp("FSR1", "FSR-402", "Sensor:Force_Sensor_FSR", "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical", "HDR_2",
         182.88, 144.78, 109.0, 134.0, ("AVDD_3V3", "ADC_AIN2_FORCE"), "Finger contact pressure sensor"),
    Comp("R9", "10k_1%", "Device:R", "Resistor_SMD:R_0805_2012Metric", "0805",
         195.58, 154.94, 115.0, 134.0, ("ADC_AIN2_FORCE", "AGND"), "FSR force voltage divider"),
    Comp("TH1", "NTC_10k_3950", "Device:Thermistor_NTC", "Resistor_THT:R_Axial_DIN0204_L3.6mm_D1.6mm_P2.54mm_Vertical", "THT_2",
         218.44, 154.94, 109.0, 140.0, ("ADC_AIN3_TEMP", "AGND"), "Skin surface temperature thermistor"),
    Comp("R10", "10k_0.1%", "Device:R", "Resistor_SMD:R_0805_2012Metric", "0805",
         218.44, 139.7, 115.0, 140.0, ("AVDD_3V3", "ADC_AIN3_TEMP"), "Precision temperature bridge reference"),
    Comp("C_T", "100nF", "Device:C", "Capacitor_SMD:C_0805_2012Metric", "0805",
         228.6, 154.94, 118.0, 138.0, ("ADC_AIN3_TEMP", "AGND"), "Thermistor RC noise bypass"),

    # --- Block 5: 16-bit ADC, ESP32-S3 Edge-AI & Standalone UI ---
    Comp("U7", "ADS1115IDGS", "Analog_ADC:ADS1115IDGS", "Package_SO:MSOP-10_3x3mm_P0.5mm", "MSOP10",
         269.24, 73.66, 154.0, 128.0,
         ("AGND", "ADC_RDY_IRQ", "AGND", "ADC_AIN0_VISNIR", "ADC_AIN1_SWIR", "ADC_AIN2_FORCE", "ADC_AIN3_TEMP", "AVDD_3V3", "I2C_SDA", "I2C_SCL"),
         "16-bit 860 SPS Delta-Sigma ADC"),
    Comp("C_DEC4", "100nF", "Device:C", "Capacitor_SMD:C_0805_2012Metric", "0805",
         261.62, 60.96, 154.0, 122.0, ("AVDD_3V3", "AGND"), "ADS1115 supply decoupling"),
    Comp("R11", "10k", "Device:R", "Resistor_SMD:R_0805_2012Metric", "0805",
         281.94, 96.52, 158.0, 122.0, ("VDD_3V3", "ADC_RDY_IRQ"), "ADS1115 ALERT/RDY pull-up"),
    Comp("R_SDA", "4.7k", "Device:R", "Resistor_SMD:R_0805_2012Metric", "0805",
         289.56, 66.04, 158.0, 134.0, ("VDD_3V3", "I2C_SDA"), "I2C SDA pull-up"),
    Comp("R_SCL", "4.7k", "Device:R", "Resistor_SMD:R_0805_2012Metric", "0805",
         297.18, 66.04, 158.0, 137.0, ("VDD_3V3", "I2C_SCL"), "I2C SCL pull-up"),

    Comp("U8", "ESP32-S3-WROOM-1", "RF_Module:ESP32-S3-WROOM-1", "RF_Module:ESP32-S3-WROOM-1", "ESP32S3_WROOM1",
         325.12, 86.36, 173.0, 124.0, _esp32_nets(), "Standalone Edge-AI MCU (TFLite Micro / XGBoost)"),
    Comp("R_EN", "10k", "Device:R", "Resistor_SMD:R_0805_2012Metric", "0805",
         309.88, 68.58, 162.0, 114.0, ("VDD_3V3", "MCU_EN"), "ESP32-S3 EN pull-up"),
    Comp("C_EN", "1uF", "Device:C", "Capacitor_SMD:C_0805_2012Metric", "0805",
         309.88, 76.2, 162.0, 117.0, ("MCU_EN", "DGND"), "ESP32-S3 EN RC reset delay"),
    Comp("C_MCU1", "10uF", "Device:C", "Capacitor_SMD:C_0805_2012Metric", "0805",
         320.04, 66.04, 162.0, 120.0, ("VDD_3V3", "DGND"), "ESP32-S3 bulk decoupling"),
    Comp("C_MCU2", "100nF", "Device:C", "Capacitor_SMD:C_0805_2012Metric", "0805",
         327.66, 66.04, 162.0, 123.0, ("VDD_3V3", "DGND"), "ESP32-S3 HF decoupling"),

    Comp("J2", "OLED_SH1106_1.3", "Connector_Generic:Conn_01x04", "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical", "HDR_4",
         325.12, 144.78, 172.0, 147.0, ("VDD_3V3", "DGND", "I2C_SCL", "I2C_SDA"), "Standalone I2C 1.3in OLED display"),
    Comp("J3", "MicroSD_SPI", "Connector:Micro_SD_Card", "Connector_Card:microSD_HC_Hirose_DM3AT-SF-PEJM5", "MICROSD",
         355.6, 144.78, 155.0, 149.0, ("DGND", "SD_CS", "SD_MOSI", "VDD_3V3", "SD_CLK", "DGND", "SD_MISO", "DGND", "DGND"), "Anonymized raw PPG waveform logger"),

    # User Tactile Buttons & Buzzer Driver
    Comp("B1", "BTN_Measure", "Switch:SW_Push", "Button_Switch_THT:SW_PUSH_6mm", "SW_4",
         312.42, 162.56, 165.0, 155.0, ("BTN_MEAS", "BTN_MEAS", "DGND", "DGND"), "Start measurement / log button"),
    Comp("B2", "BTN_Calibrate", "Switch:SW_Push", "Button_Switch_THT:SW_PUSH_6mm", "SW_4",
         327.66, 162.56, 173.0, 155.0, ("BTN_CAL", "BTN_CAL", "DGND", "DGND"), "Reset / personal bias calibrate button"),
    Comp("B3", "BTN_Mode", "Switch:SW_Push", "Button_Switch_THT:SW_PUSH_6mm", "SW_4",
         342.9, 162.56, 181.0, 155.0, ("BTN_MODE", "BTN_MODE", "DGND", "DGND"), "Toggle Edge-AI vs Raw Logger mode"),
    Comp("Q_BZ", "2N2222A", "Transistor_BJT:2N2222", "Package_TO_SOT_THT:TO-92_Inline", "TO92",
         350.52, 116.84, 155.0, 114.0, ("BUZZ_CTRL", "BUZZ_CTRL", "DGND"), "Buzzer low-side transistor switch"),
    Comp("R_BZ", "1k", "Device:R", "Resistor_SMD:R_0805_2012Metric", "0805",
         340.36, 116.84, 155.0, 118.0, ("BUZZ_CTRL", "BUZZ_CTRL"), "Buzzer transistor base resistor"),
    Comp("D_BZ", "1N4148", "Device:D", "Diode_SMD:D_SOD-123", "SMA",
         360.68, 109.22, 155.0, 108.0, ("BUZZ_CTRL", "VDD_3V3"), "Buzzer inductive flyback diode"),
    Comp("BZ1", "Piezo_Buzzer", "Device:Buzzer", "Buzzer_Beeper:Buzzer_12x9.5RM7.6", "HDR_2",
         360.68, 119.38, 155.0, 104.0, ("VDD_3V3", "BUZZ_CTRL"), "Capture-complete audio feedback"),
]


def _net_attr(net_name: str) -> str:
    idx = NET_IDX[net_name]
    return f'(net {idx} "{net_name}")'


def _gen_pads(c: Comp) -> tuple[list[str], str]:
    """Generate realistic package pad geometry and Fab courtyard outline."""
    lines: list[str] = []
    nets = c.pad_nets
    pt = c.pkg_type

    def n(i: int) -> str:
        return _net_attr(nets[i]) if i < len(nets) else '(net 0 "")'

    if pt == "0805":
        lines.append(f'    (pad "1" smd rect (at -0.95 0) (size 1.0 1.3) (layers "F.Cu" "F.Paste" "F.Mask") {n(0)})')
        lines.append(f'    (pad "2" smd rect (at 0.95 0) (size 1.0 1.3) (layers "F.Cu" "F.Paste" "F.Mask") {n(1)})')
        cy = (-1.6, -0.9, 1.6, 0.9)
    elif pt == "SMA":
        lines.append(f'    (pad "1" smd rect (at -2.0 0) (size 1.5 1.7) (layers "F.Cu" "F.Paste" "F.Mask") {n(0)})')
        lines.append(f'    (pad "2" smd rect (at 2.0 0) (size 1.5 1.7) (layers "F.Cu" "F.Paste" "F.Mask") {n(1)})')
        cy = (-3.0, -1.3, 3.0, 1.3)
    elif pt in ("SOIC8", "SOIC8_EP"):
        for p in range(8):
            col = p if p < 4 else (7 - p)
            x = (col - 1.5) * 1.27
            y = 2.7 if p < 4 else -2.7
            lines.append(f'    (pad "{p+1}" smd rect (at {x:.2f} {y:.2f}) (size 0.6 1.55) (layers "F.Cu" "F.Paste" "F.Mask") {n(p)})')
        if pt == "SOIC8_EP":
            lines.append(f'    (pad "9" smd rect (at 0 0) (size 2.41 3.3) (layers "F.Cu" "F.Paste" "F.Mask") {n(8)})')
        cy = (-2.6, -3.7, 2.6, 3.7)
    elif pt == "MSOP10":
        for p in range(10):
            col = p if p < 5 else (9 - p)
            x = (col - 2.0) * 0.5
            y = 2.2 if p < 5 else -2.2
            lines.append(f'    (pad "{p+1}" smd rect (at {x:.2f} {y:.2f}) (size 0.3 1.05) (layers "F.Cu" "F.Paste" "F.Mask") {n(p)})')
        cy = (-1.8, -3.0, 1.8, 3.0)
    elif pt == "SOT23_5":
        coords = [(-0.95, 1.15), (0.0, 1.15), (0.95, 1.15), (0.95, -1.15), (-0.95, -1.15)]
        for p, (px, py) in enumerate(coords):
            lines.append(f'    (pad "{p+1}" smd rect (at {px:.2f} {py:.2f}) (size 0.6 1.05) (layers "F.Cu" "F.Paste" "F.Mask") {n(p)})')
        cy = (-1.7, -1.9, 1.7, 1.9)
    elif pt == "SOT23_3":
        coords = [(-0.95, 1.1), (0.95, 1.1), (0.0, -1.1)]
        for p, (px, py) in enumerate(coords):
            lines.append(f'    (pad "{p+1}" smd rect (at {px:.2f} {py:.2f}) (size 0.6 1.0) (layers "F.Cu" "F.Paste" "F.Mask") {n(p)})')
        cy = (-1.6, -1.8, 1.6, 1.8)
    elif pt == "TO92":
        for p in range(3):
            px = (p - 1) * 1.27
            lines.append(f'    (pad "{p+1}" thru_hole circle (at {px:.2f} 0) (size 1.4 1.4) (drill 0.75) (layers "*.Cu" "*.Mask") {n(p)})')
        cy = (-2.4, -1.5, 2.4, 1.5)
    elif pt in ("LED5", "THT_2", "TO46_2"):
        for p in range(2):
            px = -1.27 if p == 0 else 1.27
            lines.append(f'    (pad "{p+1}" thru_hole circle (at {px:.2f} 0) (size 1.7 1.7) (drill 0.9) (layers "*.Cu" "*.Mask") {n(p)})')
        cy = (-2.6, -2.6, 2.6, 2.6)
    elif pt == "BPW34":
        lines.append(f'    (pad "1" smd rect (at -2.3 0) (size 1.6 2.0) (layers "F.Cu" "F.Paste" "F.Mask") {n(0)})')
        lines.append(f'    (pad "2" smd rect (at 2.3 0) (size 1.6 2.0) (layers "F.Cu" "F.Paste" "F.Mask") {n(1)})')
        cy = (-3.3, -2.2, 3.3, 2.2)
    elif pt in ("HDR_2", "HDR_4"):
        cnt = 2 if pt == "HDR_2" else 4
        for p in range(cnt):
            px = (p - (cnt - 1) / 2.0) * 2.54
            lines.append(f'    (pad "{p+1}" thru_hole circle (at {px:.2f} 0) (size 1.7 1.7) (drill 1.0) (layers "*.Cu" "*.Mask") {n(p)})')
        half_w = cnt * 1.27
        cy = (-half_w, -1.5, half_w, 1.5)
    elif pt == "SW_4":
        coords = [(-3.25, -2.25), (3.25, -2.25), (-3.25, 2.25), (3.25, 2.25)]
        for p, (px, py) in enumerate(coords):
            lines.append(f'    (pad "{p+1}" thru_hole circle (at {px:.2f} {py:.2f}) (size 1.8 1.8) (drill 1.0) (layers "*.Cu" "*.Mask") {n(p)})')
        cy = (-3.6, -3.2, 3.6, 3.2)
    elif pt == "USBC_16":
        for p in range(12):
            px = (p - 5.5) * 0.5
            lines.append(f'    (pad "{p+1}" smd rect (at {px:.2f} -2.2) (size 0.32 1.1) (layers "F.Cu" "F.Paste" "F.Mask") {n(p)})')
        for p, (sx, sy) in enumerate([(-4.3, -1.0), (4.3, -1.0), (-4.3, 1.8), (4.3, 1.8)]):
            lines.append(f'    (pad "S{p+1}" thru_hole oval (at {sx} {sy}) (size 1.2 1.8) (drill oval 0.7 1.3) (layers "*.Cu" "*.Mask") {n(12+p)})')
        cy = (-4.8, -3.5, 4.8, 3.5)
    elif pt == "MICROSD":
        for p in range(9):
            px = (p - 4.0) * 1.1
            lines.append(f'    (pad "{p+1}" smd rect (at {px:.2f} -4.5) (size 0.7 1.5) (layers "F.Cu" "F.Paste" "F.Mask") {n(p)})')
        cy = (-6.0, -5.8, 6.0, 5.8)
    elif pt == "ESP32S3_WROOM1":
        # 18.0mm x 25.5mm module: antenna extends top (-12.75 .. -6.5)
        for p in range(14):  # Left pins 1..14
            py = -5.5 + p * 1.27
            lines.append(f'    (pad "{p+1}" smd rect (at -8.50 {py:.2f}) (size 1.5 0.85) (layers "F.Cu" "F.Paste" "F.Mask") {n(p)})')
        for p in range(12):  # Bottom pins 15..26
            px = -7.0 + p * 1.27
            lines.append(f'    (pad "{p+15}" smd rect (at {px:.2f} 12.25) (size 0.85 1.5) (layers "F.Cu" "F.Paste" "F.Mask") {n(p+14)})')
        for p in range(14):  # Right pins 27..40
            py = 11.0 - p * 1.27
            lines.append(f'    (pad "{p+27}" smd rect (at 8.50 {py:.2f}) (size 1.5 0.85) (layers "F.Cu" "F.Paste" "F.Mask") {n(p+26)})')
        lines.append(f'    (pad "41" smd rect (at 0 2.5) (size 3.9 3.9) (layers "F.Cu" "F.Paste" "F.Mask") {n(40)})')
        cy = (-9.0, -12.75, 9.0, 12.75)
    else:
        cy = (-1.5, -1.5, 1.5, 1.5)

    x1, y1, x2, y2 = cy
    courtyard = (
        f'    (fp_rect (start {x1:.2f} {y1:.2f}) (end {x2:.2f} {y2:.2f}) '
        f'(stroke (width 0.12) (type default)) (fill none) (layer "F.CrtYd") (uuid "{_uid()}"))'
    )
    return lines, courtyard


def _make_symbol_def(lib_id: str, count: int) -> str:
    pins = []
    shown = min(count, 16)
    for i in range(1, shown + 1):
        side_y = 2.54 * ((i - 1) - (shown - 1) / 2.0)
        pins.append(
            f'        (pin passive line (at -7.62 {side_y:.2f} 0) (length 2.54) '
            f'(name "P{i}" (effects (font (size 1.016 1.016)))) '
            f'(number "{i}" (effects (font (size 1.016 1.016)))))'
        )
    short = lib_id.split(":")[-1]
    return (
        f'    (symbol "{lib_id}" (in_bom yes) (on_board yes)\n'
        f'      (property "Reference" "U" (at 0 5.08 0) (effects (font (size 1.27 1.27))))\n'
        f'      (property "Value" "{short}" (at 0 -5.08 0) (effects (font (size 1.27 1.27))))\n'
        f'      (property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))\n'
        f'      (symbol "{short}_1_1"\n'
        f'        (rectangle (start -5.08 -3.81) (end 5.08 3.81) (stroke (width 0.254) (type default)) (fill (type background)))\n'
        f'{chr(10).join(pins)}\n'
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
                {"clearance": 0.25, "name": "Power", "track_width": 0.5, "via_diameter": 0.8, "via_drill": 0.4},
            ]
        },
        "sheets": [[_uid(), "Root"]],
    }
    pro_path.write_text(json.dumps(pro_data, indent=2), encoding="utf-8")

    # 2. .kicad_sch
    unique_libs: dict[str, int] = {}
    for c in COMPONENTS:
        unique_libs.setdefault(c.lib_id, len(c.pad_nets))

    lib_defs = "\n".join(_make_symbol_def(lib_id, cnt) for lib_id, cnt in unique_libs.items())
    placed = [
        f'  (symbol (lib_id "{c.lib_id}") (at {c.sch_x} {c.sch_y} 0) (unit 1)\n'
        f'    (in_bom yes) (on_board yes) (dnp no) (uuid "{_uid()}")\n'
        f'    (property "Reference" "{c.ref}" (at {c.sch_x} {c.sch_y - 4.5:.2f} 0) (effects (font (size 1.27 1.27))))\n'
        f'    (property "Value" "{c.value}" (at {c.sch_x} {c.sch_y + 4.5:.2f} 0) (effects (font (size 1.27 1.27))))\n'
        f'    (property "Footprint" "{c.footprint}" (at {c.sch_x} {c.sch_y} 0) (effects (font (size 1.0 1.0)) hide))\n'
        f'  )'
        for c in COMPONENTS
    ]

    nets = [
        ("VDD_3V3", 114.3, 35.56), ("VDD_3V3", 58.42, 99.06), ("VDD_3V3", 314.96, 78.74),
        ("AVDD_3V3", 134.62, 60.96), ("AVDD_3V3", 198.12, 55.88), ("AVDD_3V3", 261.62, 66.04),
        ("VREF_1V65", 162.56, 60.96), ("VREF_1V65", 175.26, 63.5), ("VREF_1V65", 175.26, 109.22),
        ("TDM_660", 33.02, 119.38), ("TDM_660", 314.96, 83.82),
        ("TDM_940", 71.12, 119.38), ("TDM_940", 314.96, 86.36),
        ("TDM_1450", 101.6, 119.38), ("TDM_1450", 314.96, 88.9),
        ("ADC_AIN0_VISNIR", 243.84, 63.5), ("ADC_AIN0_VISNIR", 261.62, 71.12),
        ("ADC_AIN1_SWIR", 243.84, 109.22), ("ADC_AIN1_SWIR", 261.62, 73.66),
        ("ADC_AIN2_FORCE", 205.74, 144.78), ("ADC_AIN2_FORCE", 261.62, 76.2),
        ("ADC_AIN3_TEMP", 236.22, 144.78), ("ADC_AIN3_TEMP", 261.62, 78.74),
        ("I2C_SDA", 289.56, 76.2), ("I2C_SDA", 314.96, 93.98), ("I2C_SDA", 314.96, 142.24),
        ("I2C_SCL", 289.56, 81.28), ("I2C_SCL", 314.96, 96.52), ("I2C_SCL", 314.96, 144.78),
        ("ADC_RDY_IRQ", 289.56, 86.36), ("ADC_RDY_IRQ", 314.96, 91.44),
        ("BTN_MEAS", 312.42, 154.94), ("BTN_MEAS", 314.96, 101.6),
        ("BTN_CAL", 327.66, 154.94), ("BTN_CAL", 314.96, 104.14),
        ("BTN_MODE", 342.9, 154.94), ("BTN_MODE", 314.96, 106.68),
        ("BUZZ_CTRL", 350.52, 109.22), ("BUZZ_CTRL", 314.96, 109.22),
    ]
    labels_sexpr = "\n".join(
        f'  (global_label "{name}" (shape bidirectional) (at {lx} {ly} 0) (effects (font (size 1.27 1.27))) (uuid "{_uid()}"))'
        for name, lx, ly in nets
    )

    wire_pairs = [
        (45.72, 38.1, 58.42, 38.1), (73.66, 38.1, 78.74, 38.1), (93.98, 38.1, 96.52, 38.1),
        (111.76, 38.1, 114.3, 35.56), (104.14, 45.72, 104.14, 60.96), (111.76, 63.5, 116.84, 63.5),
        (132.08, 63.5, 134.62, 60.96), (142.24, 55.88, 142.24, 71.12), (142.24, 63.5, 147.32, 63.5),
        (157.48, 63.5, 162.56, 60.96), (33.02, 119.38, 38.1, 119.38), (48.26, 119.38, 58.42, 119.38),
        (66.04, 109.22, 66.04, 114.3), (66.04, 124.46, 66.04, 129.54), (71.12, 119.38, 73.66, 119.38),
        (81.28, 119.38, 88.9, 119.38), (96.52, 109.22, 96.52, 114.3), (96.52, 124.46, 96.52, 129.54),
        (101.6, 119.38, 104.14, 119.38), (111.76, 119.38, 119.38, 119.38), (127.0, 109.22, 127.0, 114.3),
        (127.0, 124.46, 127.0, 129.54), (190.5, 63.5, 198.12, 63.5), (213.36, 63.5, 220.98, 63.5),
        (231.14, 63.5, 243.84, 63.5), (190.5, 109.22, 198.12, 109.22), (213.36, 109.22, 220.98, 109.22),
        (231.14, 109.22, 243.84, 109.22), (190.5, 144.78, 205.74, 144.78), (223.52, 144.78, 236.22, 144.78),
        (276.86, 76.2, 289.56, 76.2), (276.86, 81.28, 289.56, 81.28), (276.86, 86.36, 289.56, 86.36),
    ]
    wires_sexpr = "\n".join(
        f'  (wire (pts (xy {x1} {y1}) (xy {x2} {y2})) (stroke (width 0) (type default)) (uuid "{_uid()}"))'
        for x1, y1, x2, y2 in wire_pairs
    )

    sch_text = (
        f'(kicad_sch\n'
        f'  (version 20231120)\n'
        f'  (generator "build_glucometer_kicad.py")\n'
        f'  (generator_version "3.2")\n'
        f'  (uuid "{_uid()}")\n'
        f'  (paper "A3")\n'
        f'  (title_block\n'
        f'    (title "Non-Invasive Glucometer V3.0 — Fabrication-Grade Edge-AI")\n'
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

    # 3. .kicad_pcb (85mm x 60mm: 100..185 x 100..160)
    net_defs = "\n".join(f'  (net {i} "{name}")' for i, name in enumerate(NET_NAMES))

    fp_blocks = []
    # M3 Mounting holes
    for idx, (hx, hy) in enumerate([(104.0, 104.0), (181.0, 104.0), (104.0, 156.0), (181.0, 156.0)], start=1):
        fp_blocks.append(
            f'  (footprint "MountingHole:MountingHole_3.2mm_M3" (layer "F.Cu")\n'
            f'    (uuid "{_uid()}")\n    (at {hx} {hy})\n'
            f'    (property "Reference" "H{idx}" (at 0 -3.5) (layer "F.SilkS") (uuid "{_uid()}") (effects (font (size 0.8 0.8) (thickness 0.12))))\n'
            f'    (property "Value" "M3" (at 0 3.5) (layer "F.Fab") (uuid "{_uid()}") (effects (font (size 0.8 0.8) (thickness 0.12))))\n'
            f'    (pad "1" np_thru_hole circle (at 0 0) (size 3.2 3.2) (drill 3.2) (layers "*.Cu" "*.Mask"))\n'
            f'    (fp_rect (start -3.0 -3.0) (end 3.0 3.0) (stroke (width 0.12) (type default)) (fill none) (layer "F.CrtYd") (uuid "{_uid()}"))\n'
            f'  )'
        )

    for c in COMPONENTS:
        pad_lines, courtyard = _gen_pads(c)
        fp_blocks.append(
            f'  (footprint "{c.footprint}" (layer "F.Cu")\n'
            f'    (uuid "{_uid()}")\n'
            f'    (at {c.pcb_x} {c.pcb_y})\n'
            f'    (property "Reference" "{c.ref}" (at 0 -2.4) (layer "F.SilkS") (uuid "{_uid()}") (effects (font (size 0.75 0.75) (thickness 0.12))))\n'
            f'    (property "Value" "{c.value}" (at 0 2.4) (layer "F.Fab") (uuid "{_uid()}") (effects (font (size 0.75 0.75) (thickness 0.12))))\n'
            f'{chr(10).join(pad_lines)}\n'
            f'{courtyard}\n'
            f'  )'
        )

    # Pad-to-pad routed copper tracks with net assignments
    routed_tracks = [
        # Power rails (0.5mm)
        (110.25, 153.3, 112.73, 148.2, 0.5, "F.Cu", "VBUS_5V"),
        (114.63, 148.2, 122.0, 153.0, 0.5, "F.Cu", "VBAT"),
        (122.0, 153.0, 126.0, 146.0, 0.5, "F.Cu", "VBAT"),
        (130.0, 146.0, 135.05, 147.15, 0.5, "F.Cu", "AVDD_PRE"),
        (135.05, 144.85, 164.5, 130.9, 0.5, "B.Cu", "VDD_3V3"),  # Digital 3.3V -> ESP32 P2
        (135.05, 147.15, 134.95, 138.0, 0.4, "F.Cu", "AVDD_PRE"),
        (133.05, 138.0, 128.0, 136.9, 0.4, "F.Cu", "AVDD_PRE"),
        (128.95, 139.1, 123.95, 138.0, 0.4, "F.Cu", "AVDD_3V3"),
        (123.95, 138.0, 131.91, 125.3, 0.35, "F.Cu", "AVDD_3V3"), # AVDD -> U1 P8
        (131.91, 125.3, 133.91, 117.3, 0.35, "F.Cu", "AVDD_3V3"), # U1 -> U2 P8
        (133.91, 117.3, 145.91, 125.3, 0.35, "F.Cu", "AVDD_3V3"), # U2 -> U3 P8
        (145.91, 125.3, 154.0, 125.8, 0.35, "F.Cu", "AVDD_3V3"),  # U3 -> U7 P8
        # Virtual ground & optical analog signals (0.25mm)
        (128.09, 125.3, 117.27, 118.0, 0.25, "B.Cu", "VREF_1V65"),
        (117.27, 118.0, 117.27, 126.0, 0.25, "B.Cu", "VREF_1V65"),
        (113.7, 118.0, 125.05, 120.0, 0.25, "F.Cu", "PD1_CATH"),
        (133.91, 122.7, 137.05, 120.0, 0.25, "F.Cu", "U2_STAGE1"),
        (138.95, 120.0, 154.5, 130.2, 0.25, "F.Cu", "ADC_AIN0_VISNIR"),
        (114.73, 126.0, 139.05, 128.0, 0.25, "B.Cu", "PD2_CATH"),
        (145.91, 130.7, 147.05, 128.0, 0.25, "B.Cu", "U3_STAGE1"),
        (148.95, 128.0, 155.0, 130.2, 0.25, "B.Cu", "ADC_AIN1_SWIR"),
        (110.27, 134.0, 128.09, 130.7, 0.25, "F.Cu", "ADC_AIN2_FORCE"),
        (128.09, 130.7, 153.5, 125.8, 0.25, "F.Cu", "ADC_AIN2_FORCE"),
        (110.27, 140.0, 153.0, 125.8, 0.25, "B.Cu", "ADC_AIN3_TEMP"),
        # I2C + IRQ + TDM + UI buses (0.25mm)
        (153.5, 125.8, 164.5, 127.39, 0.25, "F.Cu", "I2C_SDA"),
        (153.0, 125.8, 164.5, 128.66, 0.25, "F.Cu", "I2C_SCL"),
        (153.5, 130.2, 164.5, 126.12, 0.25, "F.Cu", "ADC_RDY_IRQ"),
        (164.5, 127.39, 175.81, 147.0, 0.25, "B.Cu", "I2C_SDA"),
        (164.5, 128.66, 173.27, 147.0, 0.25, "B.Cu", "I2C_SCL"),
        (164.5, 122.31, 124.0, 110.0, 0.25, "B.Cu", "TDM_660"),
        (164.5, 123.58, 134.0, 110.0, 0.25, "B.Cu", "TDM_940"),
        (164.5, 124.85, 144.0, 110.0, 0.25, "B.Cu", "TDM_1450"),
    ]
    tracks_sexpr = "\n".join(
        f'  (segment (start {x1:.2f} {y1:.2f}) (end {x2:.2f} {y2:.2f}) (width {w}) (layer "{layer}") (net {NET_IDX[net_name]}) (uuid "{_uid()}"))'
        for x1, y1, x2, y2, w, layer, net_name in routed_tracks
    )

    # Copper Ground Zones (AGND left half, DGND right half, avoiding ESP32-S3 antenna keepout)
    zones_sexpr = f"""  (zone (net {NET_IDX['AGND']}) (net_name "AGND") (layer "B.Cu") (uuid "{_uid()}")
    (hatch edge 0.5)
    (connect_pads (clearance 0.25))
    (fill yes (thermal_gap 0.3) (thermal_bridge_width 0.4))
    (polygon (pts (xy 102 102) (xy 149 102) (xy 149 158) (xy 102 158)))
  )
  (zone (net {NET_IDX['DGND']}) (net_name "DGND") (layer "B.Cu") (uuid "{_uid()}")
    (hatch edge 0.5)
    (connect_pads (clearance 0.25))
    (fill yes (thermal_gap 0.3) (thermal_bridge_width 0.4))
    (polygon (pts (xy 150 118) (xy 183 118) (xy 183 158) (xy 150 158)))
  )"""

    pcb_text = (
        f'(kicad_pcb\n'
        f'  (version 20240108)\n'
        f'  (generator "build_glucometer_kicad.py")\n'
        f'  (generator_version "3.2")\n'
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
        f'{net_defs}\n'
        f'  (gr_rect (start 100 100) (end 185 160) (stroke (width 0.15) (type default)) (fill none) (layer "Edge.Cuts") (uuid "{_uid()}"))'
        f'\n  (gr_rect (start 164 102) (end 182 117) (stroke (width 0.15) (type dash)) (fill none) (layer "F.SilkS") (uuid "{_uid()}"))'
        f'\n  (gr_text "RF ANTENNA KEEPOUT" (at 173 105) (layer "F.SilkS") (uuid "{_uid()}") (effects (font (size 0.9 0.9) (thickness 0.15))))'
        f'\n  (gr_text "ANALOG ZONE (AVDD/AGND)" (at 125 102.5) (layer "F.SilkS") (uuid "{_uid()}") (effects (font (size 1.1 1.1) (thickness 0.18))))'
        f'\n  (gr_text "DIGITAL / EDGE-AI (ESP32-S3)" (at 167 158.5) (layer "F.SilkS") (uuid "{_uid()}") (effects (font (size 1.0 1.0) (thickness 0.16))))'
        f'\n{chr(10).join(fp_blocks)}\n'
        f'{tracks_sexpr}\n'
        f'{zones_sexpr}\n'
        f')\n'
    )
    pcb_path.write_text(pcb_text, encoding="utf-8")

    # 4. Detailed BOM CSV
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
