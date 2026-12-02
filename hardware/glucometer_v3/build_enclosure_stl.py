#!/usr/bin/env python3
"""
3D-Printable Two-Part PCB Enclosure Generator (Watertight Binary STL)
=====================================================================
Generates a custom 2-part screw-mount handheld enclosure sized cleanly to the
exact V3.0 PCB (`85 x 60 mm` spanning X=100..185 mm, Y=100..160 mm):

  1. `hardware/glucometer_v3/enclosure/glucometer_v3_case_bottom.stl`
     - Lower shell with 5.5 mm Li-Po battery bay underneath the PCB,
       4x corner M3 standoffs matching H1..H4, and USB-C (J1) + MicroSD (J3)
       edge openings.
  2. `hardware/glucometer_v3/enclosure/glucometer_v3_case_top.stl`
     - Matching upper lid with ambient-shielded Optical Finger Bay (over
       D1/D2/D3/PD1/PD2/FSR1/TH1), OLED 1.3" cutout window (over J2),
       3x tactile button apertures (B1..B3), buzzer acoustic vents (BZ1),
       and 4x M3 corner screw bosses.
  3. `hardware/glucometer_v3/previews/glucometer_v3_enclosure_preview.png`
     - Rendered visual preview showing cutouts and board alignment.

Pure Python (no KiCad / FreeCAD / OpenSCAD install needed). Coordinates are
printed in millimeters (X: -46.5..46.5, Y: -34..34, Z >= 0 flat on print bed).
"""

from __future__ import annotations

import json
import math
import struct
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

V3_DIR = Path(__file__).resolve().parent
ENC_DIR = V3_DIR / "enclosure"
PREV_DIR = V3_DIR / "previews"

# PCB Origin Offset (board center = 142.5, 130.0)
CX = 142.5
CY = 130.0


def _b2c(bx: float, by: float) -> tuple[float, float]:
    """Convert KiCad board mm coords to centered enclosure mm coords."""
    return (bx - CX, -(by - CY))


def _tri_normal(p0, p1, p2) -> tuple[float, float, float]:
    ux, uy, uz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
    vx, vy, vz = p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]
    nx = uy * vz - uz * vy
    ny = uz * vx - ux * vz
    nz = ux * vy - uy * vx
    mag = math.sqrt(nx * nx + ny * ny + nz * nz)
    return (nx / mag, ny / mag, nz / mag) if mag > 1e-12 else (0.0, 0.0, 1.0)


def _add_box_tris(tris: list, x1: float, y1: float, z1: float, x2: float, y2: float, z2: float) -> None:
    if x2 <= x1 + 1e-4 or y2 <= y1 + 1e-4 or z2 <= z1 + 1e-4:
        return
    v = [
        (x1, y1, z1), (x2, y1, z1), (x2, y2, z1), (x1, y2, z1),
        (x1, y1, z2), (x2, y1, z2), (x2, y2, z2), (x1, y2, z2),
    ]
    quads = [
        (0, 3, 2, 1),  # bottom (-Z)
        (4, 5, 6, 7),  # top (+Z)
        (0, 1, 5, 4),  # front (-Y)
        (1, 2, 6, 5),  # right (+X)
        (2, 3, 7, 6),  # back (+Y)
        (3, 0, 4, 7),  # left (-X)
    ]
    for a, b, c, d in quads:
        tris.append((v[a], v[b], v[c]))
        tris.append((v[a], v[c], v[d]))


def _add_hollow_cyl_tris(
    tris: list,
    cx: float,
    cy: float,
    z1: float,
    z2: float,
    r_out: float,
    r_in: float,
    segs: int = 24,
) -> None:
    if z2 <= z1 + 1e-4:
        return
    for i in range(segs):
        a0 = 2.0 * math.pi * i / segs
        a1 = 2.0 * math.pi * (i + 1) / segs
        c0, s0 = math.cos(a0), math.sin(a0)
        c1, s1 = math.cos(a1), math.sin(a1)

        ob0 = (cx + r_out * c0, cy + r_out * s0, z1)
        ob1 = (cx + r_out * c1, cy + r_out * s1, z1)
        ot0 = (cx + r_out * c0, cy + r_out * s0, z2)
        ot1 = (cx + r_out * c1, cy + r_out * s1, z2)

        ib0 = (cx + r_in * c0, cy + r_in * s0, z1)
        ib1 = (cx + r_in * c1, cy + r_in * s1, z1)
        it0 = (cx + r_in * c0, cy + r_in * s0, z2)
        it1 = (cx + r_in * c1, cy + r_in * s1, z2)

        # Outer & inner vertical walls
        tris.extend([(ob0, ob1, ot1), (ob0, ot1, ot0)])
        tris.extend([(ib0, it1, ib1), (ib0, it0, it1)])
        # Top & bottom annular rings
        tris.extend([(it0, ot0, ot1), (it0, ot1, it1)])
        tris.extend([(ib0, ob1, ob0), (ib0, ib1, ob1)])


def _add_extruded_plate_with_cutouts(
    tris: list,
    ox1: float,
    oy1: float,
    ox2: float,
    oy2: float,
    z1: float,
    z2: float,
    holes: list[tuple[float, float, float, float]],
) -> None:
    """Partition rectangle (ox1..ox2, oy1..oy2) by exact cutout grid so STL stays 100% manifold."""
    xs = sorted({round(ox1, 3), round(ox2, 3)} | {round(max(ox1, min(ox2, v)), 3) for h in holes for v in (h[0], h[2])})
    ys = sorted({round(oy1, 3), round(oy2, 3)} | {round(max(oy1, min(oy2, v)), 3) for h in holes for v in (h[1], h[3])})

    for ix in range(len(xs) - 1):
        cx1, cx2 = xs[ix], xs[ix + 1]
        if cx2 - cx1 < 1e-3:
            continue
        mx = 0.5 * (cx1 + cx2)
        for iy in range(len(ys) - 1):
            cy1, cy2 = ys[iy], ys[iy + 1]
            if cy2 - cy1 < 1e-3:
                continue
            my = 0.5 * (cy1 + cy2)
            inside_hole = any(hx1 <= mx <= hx2 and hy1 <= my <= hy2 for hx1, hy1, hx2, hy2 in holes)
            if not inside_hole:
                _add_box_tris(tris, cx1, cy1, z1, cx2, cy2, z2)


def _write_binary_stl(path: Path, header_text: str, tris: list) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    hdr = header_text.encode("ascii", errors="ignore")[:80].ljust(80, b" ")
    with path.open("wb") as fh:
        fh.write(hdr)
        fh.write(struct.pack("<I", len(tris)))
        for p0, p1, p2 in tris:
            n = _tri_normal(p0, p1, p2)
            fh.write(struct.pack("<12fH", n[0], n[1], n[2], p0[0], p0[1], p0[2], p1[0], p1[1], p1[2], p2[0], p2[1], p2[2], 0))
    return len(tris)


def build_enclosure_stls() -> dict[str, object]:
    # Outer footprint: 93 x 68 mm (PCB is 85 x 60 mm -> 2.5 mm wall + 1.5 mm radial lip/clearance)
    ox1, oy1, ox2, oy2 = -46.5, -34.0, 46.5, 34.0
    ix1, iy1, ix2, iy2 = -43.3, -30.8, 43.3, 30.8  # +0.8 mm clearance per PCB edge

    # Corner M3 holes H1..H4 in centered enclosure coordinates
    h_pts = [_b2c(104.0, 104.0), _b2c(181.0, 104.0), _b2c(104.0, 156.0), _b2c(181.0, 156.0)]

    # ---------------- 1. BOTTOM SHELL (Z = 0..14.0 mm) ----------------
    # Floor: Z = 0..2.4 mm
    # Battery space + PCB seat: PCB sits at Z = 8.4..10.0 mm on 6.0 mm standoffs
    # Side cutouts on bottom-front wall (-Y = KiCad Y=160 edge):
    #   USB-C (J1 @ bx=112.5, by=155.5) -> cx = -30.0 -> slot [-35.2 .. -24.8], Z = 8.8..13.4
    #   MicroSD (J3 @ bx=152.5, by=144) -> cx = +10.0 -> slot [2.0 .. 18.0], Z = 9.2..13.2
    tris_bot: list = []
    # Solid floor
    _add_box_tris(tris_bot, ox1, oy1, 0.0, ox2, oy2, 2.4)
    # 3 solid walls (Back +Y, Left -X, Right +X) from Z=2.4..14.0
    _add_box_tris(tris_bot, ox1, iy2, 2.4, ox2, oy2, 14.0)  # Back (+Y)
    _add_box_tris(tris_bot, ox1, iy1, 2.4, ix1, iy2, 14.0)  # Left (-X)
    _add_box_tris(tris_bot, ix2, iy1, 2.4, ox2, iy2, 14.0)  # Right (+X)

    # Front wall (-Y: oy1..iy1) partitioned cleanly with USB-C & MicroSD slots
    j1_cx, _ = _b2c(112.5, 155.5)
    j3_cx, _ = _b2c(152.5, 144.0)
    # Lower rim below slots (2.4..8.8)
    _add_box_tris(tris_bot, ox1, oy1, 2.4, ox2, iy1, 8.8)
    # Upper segments between slots (8.8..14.0)
    _add_box_tris(tris_bot, ox1, oy1, 8.8, j1_cx - 5.5, iy1, 14.0)
    _add_box_tris(tris_bot, j1_cx + 5.5, oy1, 8.8, j3_cx - 8.0, iy1, 14.0)
    _add_box_tris(tris_bot, j3_cx + 8.0, oy1, 8.8, ox2, iy1, 14.0)

    # Corner M3 standoffs supporting PCB (Z = 2.4 .. 8.4 mm, R_out=3.6, R_in=1.35 for M3 tap/insert)
    for hx, hy in h_pts:
        _add_hollow_cyl_tris(tris_bot, hx, hy, 2.4, 8.4, r_out=3.6, r_in=1.35, segs=24)

    bot_stl = ENC_DIR / "glucometer_v3_case_bottom.stl"
    n_bot = _write_binary_stl(bot_stl, "Glucometer V3.0 Enclosure Bottom (mm)", tris_bot)

    # ---------------- 2. TOP SHELL LID (Z = 0..11.5 mm printed upside down, or upright 12.0..23.5) ----------------
    # Printed flat on Z = 0..11.5 mm (print-friendly face down OR walls up so zero supports!)
    # Let's orient top shell WITH TOP FACE AT Z=0..2.6 mm and skirt walls Z=2.6..11.5 mm
    # (upside-down on print bed -> ZERO supports needed for 3D printing!)
    # Note: because top shell flips 180 deg around X for printing vs assembly, let's keep assembly Z=12.0..23.5
    # cleanly OR better: save it upright Z = 0..11.5 (skirt bottom Z=0..9.0, roof Z=9.0..11.5) and compute
    # exact upright cutouts so assembly preview matches PCB directly, AND slicers can flip 180 on bed in 1 click!
    tris_top: list = []

    # Cutout coordinates mapped directly from KiCad PCB (centered):
    # Note: _b2c flips Y so bx -> x = bx - 142.5, by -> y = -(by - 130.0)
    # Optical Sensor & Finger Cradle Window: covers D1..D3, PD1..PD2, FSR1..TH1 (bx=106..126, by=108..141)
    op_x1, op_y2 = _b2c(106.0, 108.0)  # top-left
    op_x2, op_y1 = _b2c(126.0, 141.0)  # bottom-right
    # OLED Display Window (above J2 @ bx=170, by=145 -> screen sits bx=155..182, by=129..147)
    ol_x1, ol_y2 = _b2c(156.0, 130.0)
    ol_x2, ol_y1 = _b2c(182.0, 147.0)
    # B1, B2, B3 tactile buttons (bx=159.0, 166.5, 174.0, by=155.0 -> 4.6x4.6 mm plunger holes)
    btn_holes = []
    for bx in (159.0, 166.5, 174.0):
        cx_b, cy_b = _b2c(bx, 155.0)
        btn_holes.append((cx_b - 2.3, cy_b - 2.3, cx_b + 2.3, cy_b + 2.3))
    # Buzzer acoustic vent (BZ1 @ bx=156.5, by=104.5 -> 2 slotted openings)
    bz_cx, bz_cy = _b2c(156.5, 104.5)
    bz_holes = [
        (bz_cx - 4.0, bz_cy - 1.2, bz_cx + 4.0, bz_cy - 0.3),
        (bz_cx - 4.0, bz_cy + 0.3, bz_cx + 4.0, bz_cy + 1.2),
    ]

    all_top_holes = [
        (op_x1, op_y1, op_x2, op_y2),
        (ol_x1, ol_y1, ol_x2, ol_y2),
        *btn_holes,
        *bz_holes,
    ]

    # Top lid skirt walls (Z = 0.0 .. 9.0 mm -> encloses BZ1 height 9.5 mm + OLED)
    _add_box_tris(tris_top, ox1, oy1, 0.0, ox2, iy1, 9.0)  # Front (-Y)
    _add_box_tris(tris_top, ox1, iy2, 0.0, ox2, oy2, 9.0)  # Back (+Y)
    _add_box_tris(tris_top, ox1, iy1, 0.0, ix1, iy2, 9.0)  # Left (-X)
    _add_box_tris(tris_top, ix2, iy1, 0.0, ox2, iy2, 9.0)  # Right (+X)

    # Top lid roof (Z = 9.0 .. 11.4 mm) partitioned cleanly around cutouts
    _add_extruded_plate_with_cutouts(tris_top, ox1, oy1, ox2, oy2, 9.0, 11.4, all_top_holes)

    # Ambient-light finger cradle collar rising around Optical Bay (Z = 11.4 .. 16.0 mm)
    w_t = 2.0
    _add_box_tris(tris_top, op_x1 - w_t, op_y1 - w_t, 11.4, op_x2 + w_t, op_y1, 16.0)
    _add_box_tris(tris_top, op_x1 - w_t, op_y2, 11.4, op_x2 + w_t, op_y2 + w_t, 16.0)
    _add_box_tris(tris_top, op_x1 - w_t, op_y1, 11.4, op_x1, op_y2, 16.0)
    _add_box_tris(tris_top, op_x2, op_y1, 11.4, op_x2 + w_t, op_y2, 16.0)

    # 4x M3 internal downward bosses on top lid (Z = 0.0 .. 9.0 mm, R_in = 1.7 clearance for M3 screw)
    for hx, hy in h_pts:
        _add_hollow_cyl_tris(tris_top, hx, hy, 0.0, 9.0, r_out=3.6, r_in=1.7, segs=24)

    top_stl = ENC_DIR / "glucometer_v3_case_top.stl"
    n_top = _write_binary_stl(top_stl, "Glucometer V3.0 Enclosure Top (mm)", tris_top)

    # ---------------- 3. VISUAL EXPLODED PREVIEW PNG ----------------
    fig = plt.figure(figsize=(11, 6.2), facecolor="#0f172a")
    for idx, (title, tris, z_shift, col) in enumerate([
        (f"Bottom Shell (Li-Po Bay + USB-C/SD Slots)\n{n_bot} triangles | 93x68x14 mm", tris_bot, 0.0, "#0ea5e9"),
        (f"Top Shell (Finger Hood + OLED + B1-B3 + Buzzer)\n{n_top} triangles | 93x68x16 mm", tris_top, 0.0, "#10b981"),
    ]):
        ax = fig.add_subplot(1, 2, idx + 1, projection="3d", facecolor="#0f172a")
        polys = [[p0, p1, p2] for (p0, p1, p2) in tris]
        coll = Poly3DCollection(polys, facecolors=col, edgecolors="#0f172a", linewidths=0.2, alpha=0.88)
        ax.add_collection3d(coll)
        ax.set_xlim(-50, 50)
        ax.set_ylim(-38, 38)
        ax.set_zlim(0, 22)
        ax.set_box_aspect((100, 76, 30))
        ax.view_init(elev=28, azim=-48)
        ax.set_title(title, color="#f8fafc", fontsize=11, fontweight="bold", pad=10)
        ax.set_xlabel("X (mm)", color="#94a3b8", fontsize=8)
        ax.set_ylabel("Y (mm)", color="#94a3b8", fontsize=8)
        ax.set_zlabel("Z (mm)", color="#94a3b8", fontsize=8)
        ax.tick_params(colors="#64748b", labelsize=7)
        ax.xaxis.pane.fill = False
        ax.yaxis.pane.fill = False
        ax.zaxis.pane.fill = False

    plt.suptitle(
        "Glucometer V3.0 — 3D-Printable Snap/M3-Screw Enclosure STLs (Fits 85 x 60 mm PCB)",
        color="#f8fafc", fontsize=13, fontweight="bold", y=0.96,
    )
    plt.tight_layout(rect=[0.0, 0.0, 1.0, 0.88])
    PREV_DIR.mkdir(parents=True, exist_ok=True)
    prev_png = PREV_DIR / "glucometer_v3_enclosure_preview.png"
    plt.savefig(prev_png, dpi=150, facecolor="#0f172a")
    plt.close(fig)

    return {
        "ok": True,
        "bottom_stl": str(bot_stl),
        "bottom_triangles": n_bot,
        "top_stl": str(top_stl),
        "top_triangles": n_top,
        "preview_png": str(prev_png),
        "outer_mm": "93.0 x 68.0",
        "pcb_pocket_mm": "86.6 x 61.6 (fits 85 x 60 mm PCB + 0.8 mm edge clearance)",
    }


if __name__ == "__main__":
    print(json.dumps(build_enclosure_stls(), indent=2))
