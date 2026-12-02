"""Clarke Error Grid (CEGA), MARD, RMSE, and ISO 15197:2015 clinical evaluation module.

Pure-Python stdlib implementation (zero heavy dependencies) with SVG plot export.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Iterable


def clarke_zone(ref: float, pred: float) -> str:
    """Classify a single (reference_mg_dl, predicted_mg_dl) pair into Clarke Zone A-E."""
    if (ref <= 70.0 and pred <= 70.0) or (0.8 * ref <= pred <= 1.2 * ref):
        return "A"
    if (ref >= 180.0 and pred <= 70.0) or (ref <= 70.0 and pred >= 180.0):
        return "E"
    if (
        (70.0 <= ref <= 290.0 and pred >= ref + 110.0)
        or (130.0 <= ref <= 180.0 and pred <= (7.0 / 5.0) * ref - 182.0)
    ):
        return "C"
    if (
        (ref >= 240.0 and 70.0 <= pred <= 180.0)
        or (ref <= 175.0 / 3.0 and 70.0 <= pred <= 180.0)
        or (175.0 / 3.0 <= ref <= 70.0 and pred >= (6.0 / 5.0) * ref)
    ):
        return "D"
    return "B"


def evaluate_predictions(
    refs: Iterable[float],
    preds: Iterable[float],
) -> dict[str, object]:
    """Compute MARD, MAD, RMSE, ISO 15197:2015 pass rate, and Clarke Error Grid zones."""
    ref_list = list(refs)
    pred_list = list(preds)
    n = len(ref_list)
    if n == 0 or n != len(pred_list):
        raise ValueError("refs and preds must be non-empty lists of equal length")

    zones = {"A": 0, "B": 0, "C": 0, "D": 0, "E": 0}
    abs_diffs: list[float] = []
    rel_diffs: list[float] = []
    sq_diffs: list[float] = []
    iso_pass = 0

    for r, p in zip(ref_list, pred_list):
        err = abs(p - r)
        abs_diffs.append(err)
        sq_diffs.append(err * err)
        rel_diffs.append(100.0 * err / max(r, 1e-6))
        zones[clarke_zone(r, p)] += 1

        if (r < 100.0 and err <= 15.0) or (r >= 100.0 and err <= 0.15 * r):
            iso_pass += 1

    zone_pct = {k: round(100.0 * v / n, 2) for k, v in zones.items()}
    return {
        "n": n,
        "mad_mg_dl": round(sum(abs_diffs) / n, 2),
        "mard_pct": round(sum(rel_diffs) / n, 2),
        "rmse_mg_dl": round(math.sqrt(sum(sq_diffs) / n), 2),
        "iso_15197_pct": round(100.0 * iso_pass / n, 2),
        "clarke_counts": zones,
        "clarke_pct": zone_pct,
        "zone_ab_pct": round(zone_pct["A"] + zone_pct["B"], 2),
    }


def save_clarke_svg(
    refs: Iterable[float],
    preds: Iterable[float],
    output_svg: Path,
    title: str = "Clarke Error Grid (LOSO Validation)",
) -> Path:
    """Render a clean vector Clarke Error Grid plot without matplotlib."""
    ref_list = list(refs)
    pred_list = list(preds)
    max_val = 400.0
    pad_l, pad_t, size = 70.0, 50.0, 520.0
    w, h = 660.0, 640.0

    def sx(v: float) -> float:
        return pad_l + min(max(v, 0.0), max_val) / max_val * size

    def sy(v: float) -> float:
        return pad_t + size - min(max(v, 0.0), max_val) / max_val * size

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {int(w)} {int(h)}" width="{int(w)}" height="{int(h)}" font-family="Consolas, monospace">',
        f'<rect x="0" y="0" width="{int(w)}" height="{int(h)}" fill="#ffffff"/>',
        f'<text x="{pad_l}" y="30" font-size="15" font-weight="bold" fill="#0f172a">{title}</text>',
        f'<rect x="{pad_l}" y="{pad_t}" width="{size}" height="{size}" fill="#f8fafc" stroke="#0f172a" stroke-width="1.8"/>',
    ]

    # Grid & tick labels
    for tick in range(0, 401, 50):
        tx, ty = sx(tick), sy(tick)
        parts.append(f'<line x1="{tx}" y1="{pad_t}" x2="{tx}" y2="{pad_t+size}" stroke="#e2e8f0" stroke-width="1"/>')
        parts.append(f'<line x1="{pad_l}" y1="{ty}" x2="{pad_l+size}" y2="{ty}" stroke="#e2e8f0" stroke-width="1"/>')
        parts.append(f'<text x="{tx}" y="{pad_t+size+18}" text-anchor="middle" font-size="10" fill="#475569">{tick}</text>')
        parts.append(f'<text x="{pad_l-8}" y="{ty+4}" text-anchor="end" font-size="10" fill="#475569">{tick}</text>')

    # Diagonal & Zone A +/-20% lines
    parts.append(f'<line x1="{sx(0)}" y1="{sy(0)}" x2="{sx(400)}" y2="{sy(400)}" stroke="#94a3b8" stroke-dasharray="5,4" stroke-width="1.5"/>')
    parts.append(f'<polyline points="{sx(0)},{sy(70)} {sx(58.3)},{sy(70)} {sx(333.3)},{sy(400)}" fill="none" stroke="#16a34a" stroke-width="1.5"/>')
    parts.append(f'<polyline points="{sx(70)},{sy(0)} {sx(70)},{sy(56)} {sx(400)},{sy(320)}" fill="none" stroke="#16a34a" stroke-width="1.5"/>')

    # Zone E boxes & D boundaries
    parts.append(f'<rect x="{sx(0)}" y="{sy(400)}" width="{sx(70)-sx(0)}" height="{sy(180)-sy(400)}" fill="none" stroke="#dc2626" stroke-width="1.3"/>')
    parts.append(f'<rect x="{sx(180)}" y="{sy(70)}" width="{sx(400)-sx(180)}" height="{sy(0)-sy(70)}" fill="none" stroke="#dc2626" stroke-width="1.3"/>')

    zone_colors = {"A": "#16a34a", "B": "#2563eb", "C": "#d97706", "D": "#9333ea", "E": "#dc2626"}
    for r, p in zip(ref_list, pred_list):
        z = clarke_zone(r, p)
        parts.append(f'<circle cx="{sx(r):.1f}" cy="{sy(p):.1f}" r="4.2" fill="{zone_colors[z]}" fill-opacity="0.8"/>')

    parts.append(f'<text x="{pad_l+size/2}" y="{pad_t+size+42}" text-anchor="middle" font-size="12" fill="#0f172a">Reference Blood Glucose (mg/dL)</text>')
    parts.append(f'<text x="20" y="{pad_t+size/2}" text-anchor="middle" font-size="12" fill="#0f172a" transform="rotate(-90 20 {pad_t+size/2})">Predicted Glucose (mg/dL)</text>')
    parts.append("</svg>")

    output_svg.parent.mkdir(parents=True, exist_ok=True)
    output_svg.write_text("\n".join(parts), encoding="utf-8")
    return output_svg
