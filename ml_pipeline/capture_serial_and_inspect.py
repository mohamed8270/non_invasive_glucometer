#!/usr/bin/env python3
"""
Bench Waveform Capture & Signal-Quality Inspector (Pure Python)
===============================================================
Reads CSV frames emitted by `glucometer_v3_bringup.ino`:
  ms,dark_v,v660_delta,v940_delta,v1450_delta,force_v,temp_c

Features:
- Zero required third-party dependencies for `--simulate` or `--input-csv`.
- Optional `pyserial` support for live USB capture (`--port COM4 --baud 115200`).
- Computes DC baseline, AC peak-to-peak, Perfusion Index (PI = AC_rms / DC),
  heart rate (BPM via autocorrelation), 50/60 Hz ambient residual, and SQI.
- Appends anonymized feature windows (`subj_001`) to `ml_pipeline/data/window_dataset.csv`
  (gitignored) compatible with `ml_pipeline/train_loso_and_export.py`.

SAFETY NOTICE:
Experimental biomedical R&D tool ONLY. Not for clinical diagnosis or insulin dosing.
"""

from __future__ import annotations

import argparse
import csv
import math
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT_CSV = ROOT / "ml_pipeline" / "data" / "window_dataset.csv"

WINDOW_COLUMNS = [
    "subject_id",
    "ln_dc_660_940",
    "ln_dc_1450_940",
    "pi_660",
    "pi_940",
    "pi_1450",
    "ac_ratio_660_940",
    "skin_temp_c",
    "contact_force_v",
    "ref_mg_dl",
]


def _generate_simulated_frames(n_frames: int = 500, fs_hz: float = 83.3) -> list[dict[str, float]]:
    """Generate a synthetic 6-second bench finger PPG capture for verification."""
    rows: list[dict[str, float]] = []
    bpm = 72.0
    hr_hz = bpm / 60.0
    for i in range(n_frames):
        t = i / fs_hz
        pulse = math.sin(2.0 * math.pi * hr_hz * t) + 0.35 * math.sin(4.0 * math.pi * hr_hz * t - 0.6)
        dark = 1.650 + 0.004 * math.sin(2.0 * math.pi * 50.0 * t)
        v660 = 0.820 + 0.014 * pulse
        v940 = 1.180 + 0.022 * pulse
        v1450 = 0.610 + 0.008 * pulse
        rows.append({
            "ms": t * 1000.0,
            "dark_v": dark,
            "v660_delta": v660,
            "v940_delta": v940,
            "v1450_delta": v1450,
            "force_v": 1.35,
            "temp_c": 33.4,
        })
    return rows


def _band_stats(samples: list[float]) -> tuple[float, float, float]:
    """Return (dc_mean, ac_pp, pi) where pi = ac_rms / max(dc_mean, 1e-4)."""
    if len(samples) < 4:
        return (0.0, 0.0, 0.0)
    dc = sum(samples) / len(samples)
    ac = [s - dc for s in samples]
    ac_pp = max(ac) - min(ac)
    ac_rms = math.sqrt(sum(v * v for v in ac) / len(ac))
    pi = ac_rms / max(abs(dc), 1e-4)
    return (dc, ac_pp, pi)


def _estimate_bpm(samples: list[float], fs_hz: float) -> float:
    """Estimate heart rate (45..180 BPM) via normalized autocorrelation of AC."""
    n = len(samples)
    if n < 30 or fs_hz <= 1.0:
        return 0.0
    mean_v = sum(samples) / n
    ac = [x - mean_v for x in samples]
    denom = sum(v * v for v in ac)
    if denom < 1e-10:
        return 0.0

    min_lag = max(2, int(fs_hz * 60.0 / 180.0))
    max_lag = min(n // 2, int(fs_hz * 60.0 / 45.0))
    best_lag = 0
    best_r = -1.0
    for lag in range(min_lag, max_lag + 1):
        num = sum(ac[i] * ac[i + lag] for i in range(n - lag))
        r = num / denom
        if r > best_r:
            best_r = r
            best_lag = lag
    return (60.0 * fs_hz / best_lag) if best_lag > 0 and best_r > 0.20 else 0.0


def analyze_window(frames: list[dict[str, float]]) -> dict[str, float]:
    """Compute optical PPG features and signal-quality metrics for one capture window."""
    if len(frames) < 20:
        raise ValueError(f"Need at least 20 valid frames, got {len(frames)}.")

    dt_s = max((frames[-1]["ms"] - frames[0]["ms"]) / 1000.0, 0.1)
    fs_hz = (len(frames) - 1) / dt_s

    dark = [f["dark_v"] for f in frames]
    s660 = [f["v660_delta"] for f in frames]
    s940 = [f["v940_delta"] for f in frames]
    s1450 = [f["v1450_delta"] for f in frames]

    dc_dark = sum(dark) / len(dark)
    dark_pp = max(dark) - min(dark)
    dc660, pp660, pi660 = _band_stats(s660)
    dc940, pp940, pi940 = _band_stats(s940)
    dc1450, pp1450, pi1450 = _band_stats(s1450)

    bpm = _estimate_bpm(s940 if max(s940) > 1e-4 else s660, fs_hz)
    mean_force = statistics.fmean(f["force_v"] for f in frames)
    mean_temp = statistics.fmean(f["temp_c"] for f in frames)

    # Quality heuristic: non-clipped V_dark in [1.1, 2.2] V, healthy PI, physiological BPM
    v_ok = 1.0 <= dc_dark <= 2.2
    pi_ok = 0.002 <= max(pi660, pi940) <= 0.15
    hr_ok = 45.0 <= bpm <= 160.0
    sqi = (0.35 if v_ok else 0.0) + (0.35 if pi_ok else 0.0) + (0.30 if hr_ok else 0.0)

    eps = 1e-5
    ln_dc_660_940 = math.log(max(abs(dc660), eps) / max(abs(dc940), eps))
    ln_dc_1450_940 = math.log(max(abs(dc1450), eps) / max(abs(dc940), eps)) if abs(dc1450) > 1e-3 else 0.0
    ac_ratio = (pp660 / max(dc660, eps)) / max(pp940 / max(dc940, eps), eps) if abs(dc940) > eps else 1.0

    return {
        "frames": float(len(frames)),
        "fs_hz": fs_hz,
        "dc_dark_v": dc_dark,
        "dark_pp_v": dark_pp,
        "dc660_v": dc660,
        "dc940_v": dc940,
        "dc1450_v": dc1450,
        "pp940_mv": pp940 * 1000.0,
        "pi_660": pi660,
        "pi_940": pi940,
        "pi_1450": pi1450,
        "bpm": bpm,
        "sqi": sqi,
        "ln_dc_660_940": ln_dc_660_940,
        "ln_dc_1450_940": ln_dc_1450_940,
        "ac_ratio_660_940": ac_ratio,
        "skin_temp_c": mean_temp,
        "contact_force_v": mean_force,
    }


def _parse_csv_lines(lines: list[str], max_frames: int) -> list[dict[str, float]]:
    frames: list[dict[str, float]] = []
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("ms,"):
            continue
        parts = line.split(",")
        if len(parts) < 7:
            continue
        try:
            frames.append({
                "ms": float(parts[0]),
                "dark_v": float(parts[1]),
                "v660_delta": float(parts[2]),
                "v940_delta": float(parts[3]),
                "v1450_delta": float(parts[4]),
                "force_v": float(parts[5]),
                "temp_c": float(parts[6]),
            })
        except ValueError:
            continue
        if len(frames) >= max_frames:
            break
    return frames


def append_dataset_row(out_csv: Path, subject_id: str, ref_mg_dl: float, metrics: dict[str, float]) -> None:
    if not subject_id.startswith("subj_"):
        raise ValueError(f"Privacy rule: subject_id must start with 'subj_', got '{subject_id}'.")
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    write_header = not out_csv.is_file()
    with out_csv.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=WINDOW_COLUMNS)
        if write_header:
            writer.writeheader()
        writer.writerow({
            "subject_id": subject_id,
            "ln_dc_660_940": f"{metrics['ln_dc_660_940']:.6f}",
            "ln_dc_1450_940": f"{metrics['ln_dc_1450_940']:.6f}",
            "pi_660": f"{metrics['pi_660']:.6f}",
            "pi_940": f"{metrics['pi_940']:.6f}",
            "pi_1450": f"{metrics['pi_1450']:.6f}",
            "ac_ratio_660_940": f"{metrics['ac_ratio_660_940']:.6f}",
            "skin_temp_c": f"{metrics['skin_temp_c']:.2f}",
            "contact_force_v": f"{metrics['contact_force_v']:.4f}",
            "ref_mg_dl": f"{ref_mg_dl:.1f}",
        })


def main() -> int:
    parser = argparse.ArgumentParser(description="Capture & inspect optical glucometer bench waveforms.")
    parser.add_argument("--port", help="Serial port (e.g., COM4 or /dev/ttyUSB0).")
    parser.add_argument("--baud", type=int, default=115200, help="Serial baud rate.")
    parser.add_argument("--input-csv", type=Path, help="Read recorded serial CSV file instead of COM port.")
    parser.add_argument("--simulate", action="store_true", help="Run self-test with synthetic 72 BPM finger data.")
    parser.add_argument("--frames", type=int, default=500, help="Frames per capture window (default: 500).")
    parser.add_argument("--subject-id", default="subj_001", help="Anonymized subject ID (must start with subj_).")
    parser.add_argument("--ref-mg-dl", type=float, default=None, help="Finger-prick reference glucose (mg/dL) to log.")
    parser.add_argument("--out-csv", type=Path, default=DEFAULT_OUT_CSV, help="Output dataset CSV path.")
    args = parser.parse_args()

    if args.simulate:
        frames = _generate_simulated_frames(n_frames=args.frames)
    elif args.input_csv:
        lines = args.input_csv.read_text(encoding="utf-8").splitlines()
        frames = _parse_csv_lines(lines, args.frames)
    elif args.port:
        try:
            import serial  # type: ignore
        except ImportError:
            print("ERROR: pyserial is required for --port capture (`pip install pyserial`).")
            return 1
        captured: list[str] = []
        with serial.Serial(args.port, args.baud, timeout=2) as ser:
            print(f"Listening on {args.port} @ {args.baud} baud for {args.frames} frames...")
            while len(captured) < args.frames + 15:
                line = ser.readline().decode("utf-8", errors="ignore").strip()
                if line and not line.startswith("#") and not line.startswith("ms,"):
                    captured.append(line)
                    if len(captured) >= args.frames:
                        break
        frames = _parse_csv_lines(captured, args.frames)
    else:
        parser.error("Specify one of --port, --input-csv, or --simulate.")
        return 2

    metrics = analyze_window(frames)
    print("\n=== Bench Optical Waveform Inspection ===")
    print(f"Frames: {int(metrics['frames'])} | Rate: {metrics['fs_hz']:.1f} Hz")
    print(f"Dark Baseline (Virtual Ground): {metrics['dc_dark_v']:.3f} V (pk-pk {metrics['dark_pp_v']*1000:.1f} mV)")
    print(f"660 nm DC: {metrics['dc660_v']:.3f} V | PI: {metrics['pi_660']*100:.2f}%")
    print(f"940 nm DC: {metrics['dc940_v']:.3f} V | AC pk-pk: {metrics['pp940_mv']:.1f} mV | PI: {metrics['pi_940']*100:.2f}%")
    print(f"1450 nm DC: {metrics['dc1450_v']:.3f} V | PI: {metrics['pi_1450']*100:.2f}%")
    print(f"Estimated HR: {metrics['bpm']:.1f} BPM | Force: {metrics['contact_force_v']:.2f} V | Temp: {metrics['skin_temp_c']:.1f} C")
    print(f"Signal Quality Index (SQI): {metrics['sqi']:.2f} / 1.00")

    if args.ref_mg_dl is not None:
        append_dataset_row(args.out_csv, args.subject_id, args.ref_mg_dl, metrics)
        print(f"Appended window for {args.subject_id} (ref={args.ref_mg_dl:.1f} mg/dL) -> {args.out_csv}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
