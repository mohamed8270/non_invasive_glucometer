"""External Leave-One-Subject-Out (LOSO) training & ESP32-S3 Edge-AI header exporter.

Prevents shortcut learning by strictly grouping splits by anonymized `subject_id`.
Runs in pure Python stdlib (zero heavy dependencies required for baseline Ridge/Huber),
and uses scikit-learn / numpy if installed for extended comparisons.
"""

from __future__ import annotations

import csv
import json
import math
import random
from dataclasses import dataclass
from pathlib import Path

from clarke_error_grid import evaluate_predictions, save_clarke_svg

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "ml_pipeline" / "data"
REPORTS_DIR = ROOT / "ml_pipeline" / "reports"
MODEL_HEADER_PATH = ROOT / "firmware" / "glucometer_v3_edge" / "model_weights.h"

FEATURE_NAMES = [
    "ln_dc_660_940",
    "ln_dc_1450_940",
    "pi_660",
    "pi_940",
    "pi_1450",
    "ac_ratio_660_940",
    "skin_temp_c",
    "contact_force_v",
]


@dataclass
class SubjectSample:
    subject_id: str
    features: list[float]
    ref_mg_dl: float


def generate_physics_synthetic_dataset(
    num_subjects: int = 18,
    readings_per_subject: int = 8,
    seed: int = 42,
) -> list[SubjectSample]:
    """Physics-informed Beer-Lambert + confounder synthetic dataset for pipeline verification.

    Models inter-subject skin melanin/thickness baseline offsets, skin temperature drift,
    finger contact force variance, and hydration shifts across 660nm, 940nm, and 1450nm.
    """
    rng = random.Random(seed)
    samples: list[SubjectSample] = []

    for s_idx in range(1, num_subjects + 1):
        subj_id = f"synth_{s_idx:03d}"
        # Subject-specific skin tone/thickness offset (confounder that causes shortcut learning if leaked!)
        skin_offset = rng.uniform(-0.35, 0.35)
        hydration_base = rng.uniform(-0.18, 0.18)
        base_temp = rng.uniform(29.5, 35.0)

        for r_idx in range(readings_per_subject):
            glucose = rng.uniform(70.0, 260.0)
            g_norm = (glucose - 110.0) / 50.0
            temp = base_temp + rng.uniform(-0.8, 0.8)
            force = rng.uniform(0.7, 2.0)
            hydration = hydration_base + rng.uniform(-0.04, 0.04)

            # Physical optical observables + realistic measurement noise
            ln_660_940 = 0.25 * g_norm + 0.65 * skin_offset + 0.08 * (force - 1.2) + rng.gauss(0.0, 0.035)
            ln_1450_940 = -0.32 * g_norm + 0.85 * hydration - 0.02 * (temp - 32.0) + rng.gauss(0.0, 0.030)
            pi_660 = 0.015 + 0.0025 * g_norm + 0.0012 * (temp - 32.0) - 0.002 * (force - 1.2) + rng.gauss(0.0, 0.0012)
            pi_940 = 0.020 + 0.0040 * g_norm + 0.0015 * (temp - 32.0) - 0.002 * (force - 1.2) + rng.gauss(0.0, 0.0012)
            pi_1450 = 0.011 - 0.0022 * g_norm + 0.0020 * hydration + rng.gauss(0.0, 0.0010)
            ac_ratio = (pi_660 / max(pi_940, 1e-4)) + rng.gauss(0.0, 0.02)

            feats = [
                ln_660_940,
                ln_1450_940,
                pi_660,
                pi_940,
                pi_1450,
                ac_ratio,
                temp,
                force,
            ]
            samples.append(SubjectSample(subj_id, feats, glucose))
    return samples


def load_window_dataset_csv(csv_path: Path) -> list[SubjectSample]:
    """Load pre-aggregated window features CSV with columns: subject_id,<8 features>,ref_mg_dl."""
    rows: list[SubjectSample] = []
    with csv_path.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            feats = [float(row[name]) for name in FEATURE_NAMES]
            rows.append(SubjectSample(row["subject_id"], feats, float(row["ref_mg_dl"])))
    return rows


def _solve_linear_system(a: list[list[float]], b: list[float]) -> list[float]:
    """Gaussian elimination with partial pivoting (pure Python)."""
    n = len(b)
    mat = [row[:] + [b[i]] for i, row in enumerate(a)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(mat[r][col]))
        mat[col], mat[pivot] = mat[pivot], mat[col]
        denom = mat[col][col] if abs(mat[col][col]) > 1e-12 else 1e-12
        for j in range(col, n + 1):
            mat[col][j] /= denom
        for r in range(n):
            if r == col:
                continue
            factor = mat[r][col]
            for j in range(col, n + 1):
                mat[r][j] -= factor * mat[col][j]
    return [mat[i][n] for i in range(n)]


def fit_ridge_standardized(
    train: list[SubjectSample],
    l2_alpha: float = 2.0,
) -> tuple[list[float], list[float], list[float], float]:
    """Fit z-score standardized Ridge regression: y = bias + sum(w_i * (x_i - mean_i)/std_i)."""
    d = len(FEATURE_NAMES)
    m = len(train)
    means = [sum(s.features[j] for s in train) / m for j in range(d)]
    stds = []
    for j in range(d):
        var = sum((s.features[j] - means[j]) ** 2 for s in train) / max(m, 1)
        stds.append(max(math.sqrt(var), 1e-6))

    y_mean = sum(s.ref_mg_dl for s in train) / m
    z_rows = [[(s.features[j] - means[j]) / stds[j] for j in range(d)] for s in train]
    y_centered = [s.ref_mg_dl - y_mean for s in train]

    xtx = [[0.0] * d for _ in range(d)]
    xty = [0.0] * d
    for z, y in zip(z_rows, y_centered):
        for i in range(d):
            xty[i] += z[i] * y
            for j in range(d):
                xtx[i][j] += z[i] * z[j]
    for i in range(d):
        xtx[i][i] += l2_alpha

    weights = _solve_linear_system(xtx, xty)
    return means, stds, weights, y_mean


def predict_ridge(
    sample: SubjectSample,
    means: list[float],
    stds: list[float],
    weights: list[float],
    bias: float,
) -> float:
    val = bias + sum(
        weights[j] * ((sample.features[j] - means[j]) / stds[j])
        for j in range(len(weights))
    )
    return min(max(val, 40.0), 500.0)


def run_loso_validation(
    samples: list[SubjectSample],
    l2_alpha: float = 2.0,
    one_point_calib: bool = True,
) -> dict[str, object]:
    """Strict Leave-One-Subject-Out evaluation (zero data leakage across subjects)."""
    subjects = sorted({s.subject_id for s in samples})
    refs_zero, preds_zero = [], []
    refs_cal, preds_cal = [], []

    for held_out in subjects:
        train = [s for s in samples if s.subject_id != held_out]
        test = [s for s in samples if s.subject_id == held_out]
        means, stds, weights, bias = fit_ridge_standardized(train, l2_alpha=l2_alpha)

        raw_preds = [predict_ridge(s, means, stds, weights, bias) for s in test]
        for s, p in zip(test, raw_preds):
            refs_zero.append(s.ref_mg_dl)
            preds_zero.append(p)

        if one_point_calib and len(test) >= 2:
            # 1-point few-shot personal bias calibration on first reading; evaluate remaining readings
            personal_bias = test[0].ref_mg_dl - raw_preds[0]
            for s, p in zip(test[1:], raw_preds[1:]):
                refs_cal.append(s.ref_mg_dl)
                preds_cal.append(min(max(p + personal_bias, 40.0), 500.0))

    zero_metrics = evaluate_predictions(refs_zero, preds_zero)
    cal_metrics = evaluate_predictions(refs_cal, preds_cal) if refs_cal else None

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    save_clarke_svg(
        refs_zero,
        preds_zero,
        REPORTS_DIR / "clarke_loso_zero_calib.svg",
        title="Clarke Error Grid — Zero-Calibration LOSO",
    )
    if refs_cal:
        save_clarke_svg(
            refs_cal,
            preds_cal,
            REPORTS_DIR / "clarke_loso_1pt_calib.svg",
            title="Clarke Error Grid — 1-Point Personal Calibration LOSO",
        )

    return {
        "subjects": len(subjects),
        "samples": len(samples),
        "zero_calibration_loso": zero_metrics,
        "one_point_personal_calibration_loso": cal_metrics,
    }


def export_c_header(
    samples: list[SubjectSample],
    header_path: Path = MODEL_HEADER_PATH,
    l2_alpha: float = 2.0,
) -> Path:
    """Train on full dataset and export weights directly to ESP32-S3 model_weights.h."""
    means, stds, weights, bias = fit_ridge_standardized(samples, l2_alpha=l2_alpha)
    mean_str = ", ".join(f"{v:.6f}f" for v in means)
    std_str = ", ".join(f"{v:.6f}f" for v in stds)
    w_str = ", ".join(f"{v:.6f}f" for v in weights)

    content = f"""#pragma once
/*
 * Auto-generated by ml_pipeline/train_loso_and_export.py
 * Trained samples: {len(samples)} | Model: Standardized Ridge (L2={l2_alpha})
 */

constexpr int EDGE_NUM_FEATURES = {len(FEATURE_NAMES)};

constexpr float EDGE_FEAT_MEAN[EDGE_NUM_FEATURES] = {{
    {mean_str}
}};
constexpr float EDGE_FEAT_STD[EDGE_NUM_FEATURES] = {{
    {std_str}
}};
constexpr float EDGE_LINEAR_WEIGHTS[EDGE_NUM_FEATURES] = {{
    {w_str}
}};
constexpr float EDGE_LINEAR_BIAS = {bias:.6f}f;

#define EDGE_USE_MLP 0
"""
    header_path.parent.mkdir(parents=True, exist_ok=True)
    header_path.write_text(content, encoding="utf-8")
    return header_path


def main() -> None:
    real_csv = DATA_DIR / "window_dataset.csv"
    if real_csv.is_file():
        print(f"Loading real anonymized dataset: {real_csv}")
        samples = load_window_dataset_csv(real_csv)
        source_mode = "real_dataset"
    else:
        print("No real dataset found at ml_pipeline/data/window_dataset.csv; running physics digital-twin verification.")
        samples = generate_physics_synthetic_dataset()
        source_mode = "synthetic_digital_twin"

    report = run_loso_validation(samples, l2_alpha=2.0, one_point_calib=True)
    report["data_source"] = source_mode

    if source_mode == "real_dataset":
        exported = export_c_header(samples)
        report["exported_header"] = str(exported)
    else:
        # Export to a separate preview header so real/baseline firmware weights remain clean
        exported = export_c_header(samples, REPORTS_DIR / "synthetic_model_weights_preview.h")
        report["exported_header_preview"] = str(exported)

    report_path = REPORTS_DIR / "loso_validation_report.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
