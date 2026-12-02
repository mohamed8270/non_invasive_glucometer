"""Lightweight Python FastMCP server for KiCad EDA without requiring full KiCad install.

Supports both optional `kicad-cli` execution (if installed) and pure-Python
zero-install workflows (project creation, S-expression inspection, electrical
connectivity validation, BOM CSV export, and lightweight SVG schematic/PCB preview).
"""

from __future__ import annotations

import csv
import json
import os
import re
import shutil
import subprocess
import uuid
from pathlib import Path
from typing import Any

try:
    from mcp.server.mcpserver import MCPServer as FastMCP
except ImportError:
    try:
        from mcp.server.fastmcp import FastMCP  # type: ignore[no-redef]
    except ImportError:
        from fastmcp import FastMCP  # type: ignore[no-redef]

mcp = FastMCP("kicad-fastmcp")


def _find_kicad_cli() -> str | None:
    """Locate kicad-cli executable if installed locally."""
    env_path = os.environ.get("KICAD_CLI_PATH")
    if env_path and Path(env_path).is_file():
        return env_path

    which_path = shutil.which("kicad-cli")
    if which_path:
        return which_path

    candidates = [
        r"C:\Program Files\KiCad\9.0\bin\kicad-cli.exe",
        r"C:\Program Files\KiCad\8.0\bin\kicad-cli.exe",
        r"C:\Program Files\KiCad\7.0\bin\kicad-cli.exe",
        "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli",
        "/usr/bin/kicad-cli",
    ]
    for candidate in candidates:
        if Path(candidate).is_file():
            return candidate
    return None


def _run_cli(args: list[str], cwd: str | None = None) -> dict[str, Any]:
    """Execute kicad-cli if available; otherwise instruct caller to use *_py tools."""
    cli = _find_kicad_cli()
    if not cli:
        return {
            "ok": False,
            "error": (
                "kicad-cli is not installed (zero-KiCad lightweight mode active). "
                "Use validate_kicad_schematic_py, export_bom_csv_py, "
                "render_schematic_svg_py, and render_pcb_svg_py instead."
            ),
        }
    proc = subprocess.run(
        [cli, *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )
    return {
        "ok": proc.returncode == 0,
        "returncode": proc.returncode,
        "cli": cli,
        "stdout": proc.stdout.strip(),
        "stderr": proc.stderr.strip(),
    }


def _esc(val: str) -> str:
    """Escape a string for KiCad S-expression quoted literals."""
    return val.replace("\\", "\\\\").replace('"', '\\"')


def _extract_sexpr_blocks(text: str, head: str) -> list[str]:
    """Extract top-level or nested S-expression blocks starting with `(<head> ` using balanced parens."""
    blocks: list[str] = []
    idx = 0
    needle = f"({head}"
    n = len(text)
    while idx < n:
        pos = text.find(needle, idx)
        if pos == -1:
            break
        # Ensure token boundary after head
        end_head = pos + len(needle)
        if end_head < n and text[end_head] not in (" ", "\t", "\n", "\r"):
            idx = end_head
            continue
        depth = 0
        in_str = False
        esc = False
        j = pos
        while j < n:
            ch = text[j]
            if esc:
                esc = False
            elif ch == "\\" and in_str:
                esc = True
            elif ch == '"':
                in_str = not in_str
            elif not in_str:
                if ch == "(":
                    depth += 1
                elif ch == ")":
                    depth -= 1
                    if depth == 0:
                        blocks.append(text[pos : j + 1])
                        idx = j + 1
                        break
            j += 1
        else:
            break
    return blocks


def _strip_lib_symbols(text: str) -> str:
    """Remove the `(lib_symbols ...)` block cleanly using balanced parentheses."""
    blocks = _extract_sexpr_blocks(text, "lib_symbols")
    out = text
    for b in blocks:
        out = out.replace(b, "", 1)
    return out


def _parse_sch_symbols(text: str) -> list[dict[str, str]]:
    """Extract placed component instances (Reference, Value, Footprint, LibId) from .kicad_sch."""
    body = _strip_lib_symbols(text)
    symbols: list[dict[str, str]] = []
    for block in _extract_sexpr_blocks(body, "symbol"):
        lib_m = re.search(r'\(lib_id\s+"([^"]+)"\)', block)
        at_m = re.search(r'\(at\s+([-\d.]+)\s+([-\d.]+)', block)
        if not (lib_m and at_m):
            continue
        ref_m = re.search(r'\(property\s+"Reference"\s+"([^"]*)"', block)
        val_m = re.search(r'\(property\s+"Value"\s+"([^"]*)"', block)
        fp_m = re.search(r'\(property\s+"Footprint"\s+"([^"]*)"', block)
        symbols.append(
            {
                "lib_id": lib_m.group(1),
                "x": at_m.group(1),
                "y": at_m.group(2),
                "reference": ref_m.group(1) if ref_m else "",
                "value": val_m.group(1) if val_m else "",
                "footprint": fp_m.group(1) if fp_m else "",
            }
        )
    return symbols


@mcp.tool()
def check_kicad_env() -> dict[str, Any]:
    """Check runtime mode (pure-Python lightweight mode vs optional kicad-cli)."""
    cli = _find_kicad_cli()
    version = None
    if cli:
        res = subprocess.run([cli, "--version"], capture_output=True, text=True, check=False)
        version = res.stdout.strip() or res.stderr.strip()

    optional_libs = {}
    for mod in ("kiutils", "pcbnew"):
        try:
            __import__(mod)
            optional_libs[mod] = True
        except ImportError:
            optional_libs[mod] = False

    return {
        "mode": "kicad-cli + python" if cli else "pure-python-lightweight (no KiCad install required)",
        "kicad_cli_found": cli is not None,
        "kicad_cli_path": cli,
        "kicad_version": version,
        "python_modules": optional_libs,
    }


@mcp.tool()
def create_kicad_project(project_dir: str, project_name: str) -> dict[str, Any]:
    """Create a starter KiCad 8/9 project (.kicad_pro, .kicad_sch, .kicad_pcb)."""
    base = Path(project_dir)
    base.mkdir(parents=True, exist_ok=True)

    pro_path = base / f"{project_name}.kicad_pro"
    sch_path = base / f"{project_name}.kicad_sch"
    pcb_path = base / f"{project_name}.kicad_pcb"

    pro_data = {
        "board": {
            "3dviewports": [],
            "design_settings": {
                "defaults": {"board_outline_line_width": 0.1, "copper_line_width": 0.25},
                "rules": {"min_clearance": 0.2, "min_track_width": 0.2},
            },
            "layer_presets": [],
        },
        "meta": {"filename": pro_path.name, "version": 1},
        "net_settings": {
            "classes": [
                {
                    "clearance": 0.2,
                    "name": "Default",
                    "track_width": 0.25,
                    "via_diameter": 0.6,
                    "via_drill": 0.3,
                },
                {
                    "clearance": 0.25,
                    "name": "Power",
                    "track_width": 0.6,
                    "via_diameter": 0.8,
                    "via_drill": 0.4,
                },
            ]
        },
        "schematic": {"legacy_lib_dir": "", "legacy_lib_list": []},
        "sheets": [[str(uuid.uuid4()), "Root"]],
    }
    pro_path.write_text(json.dumps(pro_data, indent=2), encoding="utf-8")

    sch_uuid = str(uuid.uuid4())
    sch_text = (
        f'(kicad_sch\n'
        f'  (version 20231120)\n'
        f'  (generator "kicad_fastmcp")\n'
        f'  (generator_version "1.1")\n'
        f'  (uuid "{sch_uuid}")\n'
        f'  (paper "A3")\n'
        f'  (title_block\n'
        f'    (title "{_esc(project_name)}")\n'
        f'    (comment 1 "Generated by kicad-fastmcp (lightweight mode)")\n'
        f'  )\n'
        f'  (lib_symbols)\n'
        f'  (sheet_instances\n'
        f'    (path "/"\n'
        f'      (page "1")\n'
        f'    )\n'
        f'  )\n'
        f')\n'
    )
    sch_path.write_text(sch_text, encoding="utf-8")

    pcb_uuid = str(uuid.uuid4())
    pcb_text = (
        f'(kicad_pcb\n'
        f'  (version 20240108)\n'
        f'  (generator "kicad_fastmcp")\n'
        f'  (generator_version "1.1")\n'
        f'  (general\n'
        f'    (thickness 1.6)\n'
        f'    (legacy_teardrops no)\n'
        f'  )\n'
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
        f'  (setup\n'
        f'    (pad_to_mask_clearance 0.05)\n'
        f'  )\n'
        f'  (net 0 "")\n'
        f'  (gr_rect (start 100 100) (end 178 156) (stroke (width 0.1) (type default)) (fill none) (layer "Edge.Cuts") (uuid "{pcb_uuid}"))\n'
        f')\n'
    )
    pcb_path.write_text(pcb_text, encoding="utf-8")

    return {
        "ok": True,
        "project": str(pro_path),
        "schematic": str(sch_path),
        "pcb": str(pcb_path),
    }


@mcp.tool()
def write_raw_kicad_file(file_path: str, s_expression_content: str) -> dict[str, Any]:
    """Write a complete KiCad .kicad_sch, .kicad_pcb, .kicad_sym, .kicad_mod, or .kicad_pro file."""
    target = Path(file_path)
    if target.suffix not in (".kicad_sch", ".kicad_pcb", ".kicad_sym", ".kicad_mod", ".kicad_pro"):
        return {"ok": False, "error": f"Unsupported KiCad extension: {target.suffix}"}
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(s_expression_content, encoding="utf-8")
    return {"ok": True, "path": str(target), "bytes": target.stat().st_size}


@mcp.tool()
def inspect_kicad_schematic(sch_path: str) -> dict[str, Any]:
    """Summarize symbols, values, footprints, wires, and labels in a .kicad_sch file."""
    path = Path(sch_path)
    if not path.is_file():
        return {"ok": False, "error": f"File not found: {sch_path}"}
    text = path.read_text(encoding="utf-8", errors="replace")
    symbols = _parse_sch_symbols(text)
    labels = sorted(set(re.findall(r'\((?:global_)?label\s+"([^"]+)"', text)))
    wire_count = len(re.findall(r'\(wire\s+\(pts', text))
    return {
        "ok": True,
        "path": str(path),
        "size_bytes": len(text),
        "symbol_count": len(symbols),
        "wire_count": wire_count,
        "net_labels": labels,
        "symbols": symbols,
    }


@mcp.tool()
def validate_kicad_schematic_py(sch_path: str) -> dict[str, Any]:
    """Pure-Python schematic check (no KiCad install needed): verifies syntax, refs, footprints, and labels."""
    path = Path(sch_path)
    if not path.is_file():
        return {"ok": False, "error": f"File not found: {sch_path}"}
    text = path.read_text(encoding="utf-8", errors="replace")

    # 1. S-expression balanced parentheses check
    depth = 0
    in_str = False
    escape = False
    for ch in text:
        if escape:
            escape = False
            continue
        if ch == "\\" and in_str:
            escape = True
        elif ch == '"':
            in_str = not in_str
        elif not in_str:
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth < 0:
                    break

    symbols = _parse_sch_symbols(text)
    seen_refs: dict[str, int] = {}
    missing_fp: list[str] = []
    unannotated: list[str] = []
    for sym in symbols:
        ref = sym["reference"]
        if not ref.startswith("#"):
            seen_refs[ref] = seen_refs.get(ref, 0) + 1
        if "?" in ref or not ref:
            unannotated.append(f"{sym['lib_id']}@{sym['x']},{sym['y']}")
        if not ref.startswith("#") and not sym["footprint"]:
            missing_fp.append(ref or sym["lib_id"])

    duplicate_refs = [r for r, c in seen_refs.items() if c > 1]
    labels = re.findall(r'\((?:global_)?label\s+"([^"]+)"', text)
    single_ended_labels = sorted([lbl for lbl in set(labels) if labels.count(lbl) == 1])

    errors = []
    if depth != 0:
        errors.append(f"Unbalanced S-expression parentheses (net depth={depth})")
    if duplicate_refs:
        errors.append(f"Duplicate reference designators: {duplicate_refs}")
    if unannotated:
        errors.append(f"Unannotated symbols: {unannotated}")

    warnings = []
    if missing_fp:
        warnings.append(f"Missing PCB footprint on: {missing_fp}")
    if single_ended_labels:
        warnings.append(f"Net labels appearing only once (check connection): {single_ended_labels}")

    return {
        "ok": len(errors) == 0,
        "symbol_count": len(symbols),
        "errors": errors,
        "warnings": warnings,
    }


@mcp.tool()
def export_bom_csv_py(sch_path: str, output_csv_path: str | None = None) -> dict[str, Any]:
    """Pure-Python BOM CSV exporter from a .kicad_sch file (groups identical Value+Footprint)."""
    path = Path(sch_path)
    if not path.is_file():
        return {"ok": False, "error": f"File not found: {sch_path}"}
    text = path.read_text(encoding="utf-8", errors="replace")
    symbols = [s for s in _parse_sch_symbols(text) if s["reference"] and not s["reference"].startswith("#")]

    grouped: dict[tuple[str, str, str], list[str]] = {}
    for sym in symbols:
        key = (sym["value"], sym["footprint"], sym["lib_id"])
        grouped.setdefault(key, []).append(sym["reference"])

    out_path = Path(output_csv_path) if output_csv_path else path.with_name(f"{path.stem}_bom.csv")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["Qty", "Designators", "Value", "Footprint", "Lib_Symbol"])
        for (val, fp, lib_id), refs in sorted(grouped.items(), key=lambda item: item[1][0]):
            writer.writerow([len(refs), ", ".join(sorted(refs)), val, fp, lib_id])

    return {"ok": True, "bom_csv": str(out_path), "unique_parts": len(grouped), "total_parts": len(symbols)}


@mcp.tool()
def render_schematic_svg_py(sch_path: str, output_svg_path: str | None = None) -> dict[str, Any]:
    """Pure-Python lightweight SVG preview renderer for .kicad_sch (no KiCad install needed)."""
    path = Path(sch_path)
    if not path.is_file():
        return {"ok": False, "error": f"File not found: {sch_path}"}
    text = path.read_text(encoding="utf-8", errors="replace")

    symbols = _parse_sch_symbols(text)
    wires = re.findall(r'\(wire\s+\(pts\s+\(xy\s+([-\d.]+)\s+([-\d.]+)\)\s+\(xy\s+([-\d.]+)\s+([-\d.]+)\)', text)
    labels = re.findall(r'\((?:global_)?label\s+"([^"]+)"\s+\(shape\s+\w+\)\s+\(at\s+([-\d.]+)\s+([-\d.]+)', text)
    if not labels:
        labels = re.findall(r'\((?:global_)?label\s+"([^"]+)"[^)]*\(at\s+([-\d.]+)\s+([-\d.]+)', text)

    scale = 4.0
    svg_parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1680 1188" width="1680" height="1188" font-family="Consolas, monospace">',
        '<rect x="0" y="0" width="1680" height="1188" fill="#ffffff"/>',
        f'<text x="24" y="30" font-size="16" font-weight="bold" fill="#0f172a">KiCad Schematic Preview: {path.name}</text>',
    ]
    for x1, y1, x2, y2 in wires:
        svg_parts.append(
            f'<line x1="{float(x1)*scale}" y1="{float(y1)*scale}" x2="{float(x2)*scale}" y2="{float(y2)*scale}" stroke="#16a34a" stroke-width="2"/>'
        )
    for sym in symbols:
        cx, cy = float(sym["x"]) * scale, float(sym["y"]) * scale
        svg_parts.append(
            f'<rect x="{cx-34}" y="{cy-18}" width="68" height="36" rx="4" fill="#fefce8" stroke="#b91c1c" stroke-width="1.8"/>'
        )
        svg_parts.append(
            f'<text x="{cx}" y="{cy-2}" text-anchor="middle" font-size="10" font-weight="bold" fill="#1e293b">{sym["reference"]}</text>'
        )
        svg_parts.append(
            f'<text x="{cx}" y="{cy+11}" text-anchor="middle" font-size="9" fill="#0369a1">{sym["value"][:14]}</text>'
        )
    for lbl, lx, ly in labels:
        px, py = float(lx) * scale, float(ly) * scale
        svg_parts.append(
            f'<text x="{px+3}" y="{py-3}" font-size="10" font-weight="bold" fill="#2563eb">{lbl}</text>'
        )
    svg_parts.append("</svg>")

    out_path = Path(output_svg_path) if output_svg_path else path.with_suffix(".preview.svg")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(svg_parts), encoding="utf-8")
    return {"ok": True, "svg_path": str(out_path), "symbols_rendered": len(symbols), "wires_rendered": len(wires)}


@mcp.tool()
def render_pcb_svg_py(pcb_path: str, output_svg_path: str | None = None) -> dict[str, Any]:
    """Pure-Python lightweight SVG preview renderer for .kicad_pcb (board edge, zones, true pads, courtyards, tracks)."""
    path = Path(pcb_path)
    if not path.is_file():
        return {"ok": False, "error": f"File not found: {pcb_path}"}
    text = path.read_text(encoding="utf-8", errors="replace")

    rect_blocks = [b for b in _extract_sexpr_blocks(text, "gr_rect") if 'layer "Edge.Cuts"' in b]
    silk_rects = [b for b in _extract_sexpr_blocks(text, "gr_rect") if 'layer "F.SilkS"' in b]
    silk_texts = _extract_sexpr_blocks(text, "gr_text")
    zone_blocks = _extract_sexpr_blocks(text, "zone")
    fp_blocks = _extract_sexpr_blocks(text, "footprint")
    seg_blocks = _extract_sexpr_blocks(text, "segment")

    ox, oy, scale = 94.0, 94.0, 11.0
    svg_parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1120 820" width="1120" height="820" font-family="Consolas, monospace">',
        '<rect x="0" y="0" width="1120" height="820" fill="#0f172a"/>',
        f'<text x="20" y="26" font-size="15" font-weight="bold" fill="#f8fafc">KiCad Fabrication-Grade PCB Preview: {path.name}</text>',
    ]
    for b in rect_blocks:
        m = re.search(r'\(start\s+([-\d.]+)\s+([-\d.]+)\)\s+\(end\s+([-\d.]+)\s+([-\d.]+)\)', b)
        if not m:
            continue
        x1, y1, x2, y2 = map(float, m.groups())
        rx, ry = (x1 - ox) * scale, (y1 - oy) * scale
        rw, rh = (x2 - x1) * scale, (y2 - y1) * scale
        svg_parts.append(f'<rect x="{rx:.1f}" y="{ry:.1f}" width="{rw:.1f}" height="{rh:.1f}" fill="#064e3b" stroke="#facc15" stroke-width="2.5"/>')

    # Render B.Cu ground zones
    for zb in zone_blocks:
        pts_m = re.findall(r'\(xy\s+([-\d.]+)\s+([-\d.]+)\)', zb)
        if not pts_m:
            continue
        pts_str = " ".join(f"{(float(px)-ox)*scale:.1f},{(float(py)-oy)*scale:.1f}" for px, py in pts_m)
        is_agnd = 'net_name "AGND"' in zb
        z_fill = "rgba(16, 185, 129, 0.16)" if is_agnd else "rgba(59, 130, 246, 0.16)"
        z_stroke = "#10b981" if is_agnd else "#3b82f6"
        svg_parts.append(f'<polygon points="{pts_str}" fill="{z_fill}" stroke="{z_stroke}" stroke-dasharray="4,3" stroke-width="1.2"/>')

    # Render silkscreen keepouts & labels
    for sb in silk_rects:
        m = re.search(r'\(start\s+([-\d.]+)\s+([-\d.]+)\)\s+\(end\s+([-\d.]+)\s+([-\d.]+)\)', sb)
        if m:
            x1, y1, x2, y2 = map(float, m.groups())
            svg_parts.append(
                f'<rect x="{(x1-ox)*scale:.1f}" y="{(y1-oy)*scale:.1f}" width="{(x2-x1)*scale:.1f}" height="{(y2-y1)*scale:.1f}" fill="rgba(244,63,94,0.12)" stroke="#fb7185" stroke-dasharray="5,3" stroke-width="1.4"/>'
            )
    for tb in silk_texts:
        tm = re.search(r'\(gr_text\s+"([^"]+)"\s+\(at\s+([-\d.]+)\s+([-\d.]+)', tb)
        if tm:
            txt, tx, ty = tm.group(1), float(tm.group(2)), float(tm.group(3))
            svg_parts.append(f'<text x="{(tx-ox)*scale:.1f}" y="{(ty-oy)*scale:.1f}" text-anchor="middle" font-size="10" font-weight="bold" fill="#e2e8f0">{txt}</text>')

    # Render copper tracks
    track_count = 0
    for b in seg_blocks:
        m = re.search(r'\(start\s+([-\d.]+)\s+([-\d.]+)\)\s+\(end\s+([-\d.]+)\s+([-\d.]+)\)', b)
        wm = re.search(r'\(width\s+([-\d.]+)\)', b)
        lm = re.search(r'\(layer\s+"([^"]+)"\)', b)
        if not m:
            continue
        track_count += 1
        x1, y1, x2, y2 = map(float, m.groups())
        tw = float(wm.group(1)) * scale if wm else 2.0
        layer = lm.group(1) if lm else "F.Cu"
        color = "#ef4444" if layer == "F.Cu" else "#60a5fa"
        svg_parts.append(
            f'<line x1="{(x1-ox)*scale:.1f}" y1="{(y1-oy)*scale:.1f}" x2="{(x2-ox)*scale:.1f}" y2="{(y2-oy)*scale:.1f}" stroke="{color}" stroke-width="{max(tw, 1.5):.1f}" stroke-linecap="round"/>'
        )

    # Render footprints, true courtyards & individual pads
    fp_count = 0
    pad_count = 0
    for b in fp_blocks:
        fm = re.search(r'\(footprint\s+"([^"]+)"', b)
        am = re.search(r'\(at\s+([-\d.]+)\s+([-\d.]+)', b)
        rm = re.search(r'\(property\s+"Reference"\s+"([^"]*)"', b)
        if not (fm and am):
            continue
        fp_count += 1
        fx, fy = float(am.group(1)), float(am.group(2))
        label = rm.group(1) if rm else fm.group(1).split(":")[-1][:10]

        cy_m = re.search(r'\(fp_rect\s+\(start\s+([-\d.]+)\s+([-\d.]+)\)\s+\(end\s+([-\d.]+)\s+([-\d.]+)\)', b)
        if cy_m:
            x1, y1, x2, y2 = map(float, cy_m.groups())
            svg_parts.append(
                f'<rect x="{(fx+x1-ox)*scale:.1f}" y="{(fy+y1-oy)*scale:.1f}" width="{(x2-x1)*scale:.1f}" height="{(y2-y1)*scale:.1f}" fill="rgba(148,163,184,0.08)" stroke="#94a3b8" stroke-width="1"/>'
            )

        for pb in _extract_sexpr_blocks(b, "pad"):
            pm = re.search(r'\(pad\s+"[^"]+"\s+(\w+)\s+(\w+)\s+\(at\s+([-\d.]+)\s+([-\d.]+)\)\s+\(size\s+([-\d.]+)\s+([-\d.]+)\)', pb)
            if not pm:
                continue
            pad_count += 1
            ptype, pshape = pm.group(1), pm.group(2)
            px, py, pw, ph = map(float, pm.groups()[2:])
            cx, cy = (fx + px - ox) * scale, (fy + py - oy) * scale
            sw, sh = pw * scale, ph * scale
            if ptype == "np_thru_hole":
                svg_parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{sw/2:.1f}" fill="#0f172a" stroke="#facc15" stroke-width="1.5"/>')
            elif pshape == "circle":
                svg_parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{sw/2:.1f}" fill="#eab308"/>')
                svg_parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{sw/4:.1f}" fill="#0f172a"/>')
            else:
                svg_parts.append(f'<rect x="{cx-sw/2:.1f}" y="{cy-sh/2:.1f}" width="{sw:.1f}" height="{sh:.1f}" rx="1" fill="#f59e0b"/>')

        svg_parts.append(
            f'<text x="{(fx-ox)*scale:.1f}" y="{(fy-oy)*scale - 4:.1f}" text-anchor="middle" font-size="8" font-weight="bold" fill="#f8fafc">{label}</text>'
        )

    svg_parts.append('<text x="20" y="795" font-size="11" fill="#cbd5e1">Legend: Red=F.Cu | Blue=B.Cu | Gold=Pads | Green Zone=AGND | Blue Zone=DGND | Yellow=Edge.Cuts &amp; M3 Holes</text>')
    svg_parts.append("</svg>")
    out_path = Path(output_svg_path) if output_svg_path else path.with_suffix(".pcb_preview.svg")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(svg_parts), encoding="utf-8")
    return {"ok": True, "svg_path": str(out_path), "footprints": fp_count, "pads": pad_count, "tracks": track_count}


@mcp.tool()
def run_erc(sch_path: str, output_json_path: str | None = None) -> dict[str, Any]:
    """Run KiCad ERC (requires kicad-cli; falls back to guidance if KiCad is not installed)."""
    out = output_json_path or str(Path(sch_path).with_suffix(".erc.json"))
    res = _run_cli(["sch", "erc", "--format", "json", "--output", out, sch_path])
    if Path(out).is_file():
        try:
            res["report"] = json.loads(Path(out).read_text(encoding="utf-8"))
        except Exception:
            pass
    return res


@mcp.tool()
def run_drc(pcb_path: str, output_json_path: str | None = None) -> dict[str, Any]:
    """Run KiCad DRC (requires kicad-cli; falls back to guidance if KiCad is not installed)."""
    out = output_json_path or str(Path(pcb_path).with_suffix(".drc.json"))
    res = _run_cli(["pcb", "drc", "--format", "json", "--output", out, pcb_path])
    if Path(out).is_file():
        try:
            res["report"] = json.loads(Path(out).read_text(encoding="utf-8"))
        except Exception:
            pass
    return res


@mcp.tool()
def export_schematic_visual(sch_path: str, output_dir: str, fmt: str = "svg") -> dict[str, Any]:
    """Export schematic to SVG/PDF via kicad-cli, or auto-fallback to pure-Python SVG preview."""
    if not _find_kicad_cli() and fmt.lower() == "svg":
        out_svg = Path(output_dir) / (Path(sch_path).stem + ".preview.svg")
        return render_schematic_svg_py(sch_path, str(out_svg))
    fmt_clean = fmt.lower()
    if fmt_clean not in ("svg", "pdf"):
        return {"ok": False, "error": "fmt must be 'svg' or 'pdf'"}
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if fmt_clean == "svg":
        return _run_cli(["sch", "export", "svg", "--output", str(out_dir), sch_path])
    pdf_out = out_dir / (Path(sch_path).stem + ".pdf")
    return _run_cli(["sch", "export", "pdf", "--output", str(pdf_out), sch_path])


@mcp.tool()
def export_pcb_models_and_fab(pcb_path: str, output_dir: str) -> dict[str, Any]:
    """Export PCB SVG (and 3D STEP/Gerbers when kicad-cli is installed)."""
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = Path(pcb_path).stem
    if not _find_kicad_cli():
        return {
            "mode": "pure-python-lightweight",
            "svg": render_pcb_svg_py(pcb_path, str(out_dir / f"{stem}_pcb_preview.svg")),
            "note": "STEP 3D and Gerber export require kicad-cli or an online KiCad viewer (e.g., KiCanvas / JLCPCB).",
        }
    svg_res = _run_cli(
        ["pcb", "export", "svg", "--layers", "F.Cu,B.Cu,F.SilkS,Edge.Cuts", "--output", str(out_dir / f"{stem}_pcb.svg"), pcb_path]
    )
    step_res = _run_cli(
        ["pcb", "export", "step", "--subst-models", "--output", str(out_dir / f"{stem}.step"), pcb_path]
    )
    gerber_dir = out_dir / "gerbers"
    gerber_dir.mkdir(exist_ok=True)
    gerber_res = _run_cli(["pcb", "export", "gerbers", "--output", str(gerber_dir), pcb_path])
    return {"svg": svg_res, "step_3d": step_res, "gerbers": gerber_res}


if __name__ == "__main__":
    mcp.run()
