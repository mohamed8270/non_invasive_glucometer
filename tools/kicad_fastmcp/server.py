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

    via_count = 0
    for vb in _extract_sexpr_blocks(text, "via"):
        vm = re.search(r"\(at\s+([-\d.]+)\s+([-\d.]+)", vb)
        if not vm:
            continue
        vx, vy = float(vm.group(1)), float(vm.group(2))
        sm = re.search(r"\(size\s+([-\d.]+)\)", vb)
        dm = re.search(r"\(drill\s+([-\d.]+)\)", vb)
        v_r = (float(sm.group(1)) if sm else 0.6) * scale * 0.5
        d_r = (float(dm.group(1)) if dm else 0.3) * scale * 0.5
        svg_parts.append(
            f'<circle cx="{(vx-ox)*scale:.1f}" cy="{(vy-oy)*scale:.1f}" r="{max(v_r, 1.5):.1f}" fill="#cbd5e1" stroke="#facc15" stroke-width="0.6" />'
            f'<circle cx="{(vx-ox)*scale:.1f}" cy="{(vy-oy)*scale:.1f}" r="{max(d_r, 0.7):.1f}" fill="#0f172a" />'
        )
        via_count += 1

    svg_parts.append('<text x="20" y="795" font-size="11" fill="#cbd5e1">Legend: Red=F.Cu | Blue=B.Cu | Gold=Pads | Silver=Vias | Green Zone=AGND | Blue Zone=DGND | Yellow=Edge.Cuts &amp; M3 Holes</text>')
    svg_parts.append("</svg>")
    out_path = Path(output_svg_path) if output_svg_path else path.with_suffix(".pcb_preview.svg")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(svg_parts), encoding="utf-8")
    return {"ok": True, "svg_path": str(out_path), "footprints": fp_count, "pads": pad_count, "tracks": track_count, "vias": via_count}


@mcp.tool()
def validate_kicad_pcb_py(pcb_path: str) -> dict[str, Any]:
    """Pure-Python KiCad PCB sanity & Gerber-readiness DRC (no KiCad install required).

    Checks:
    1. Balanced S-expression parentheses across the .kicad_pcb file.
    2. Pairwise footprint courtyard (F.CrtYd / B.CrtYd) overlaps.
    3. ESP32-S3 RF antenna keep-out zone (164..182 mm, 102..117 mm) clearance for tracks, vias, and copper zones.
    4. Net routing completeness & topological pad-to-pad connectivity via tracks/vias (and copper zones for AGND/DGND).
    """
    path = Path(pcb_path)
    if not path.is_file():
        return {"ok": False, "error": f"PCB file not found: {pcb_path}"}
    text = path.read_text(encoding="utf-8")

    # 1. Balanced parentheses check (respecting quoted strings)
    depth = 0
    in_str = False
    escaped = False
    paren_ok = True
    for ch in text:
        if escaped:
            escaped = False
            continue
        if ch == "\\" and in_str:
            escaped = True
            continue
        if ch == '"':
            in_str = not in_str
            continue
        if not in_str:
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth < 0:
                    paren_ok = False
                    break
    if depth != 0 or in_str:
        paren_ok = False

    errors: list[str] = []
    warnings: list[str] = []
    if not paren_ok:
        errors.append(f"Unbalanced S-expression parentheses in {path.name} (final depth={depth}).")

    import math

    def _rot_pt(lx: float, ly: float, fx: float, fy: float, deg: float) -> tuple[float, float]:
        if abs(deg) < 1e-6:
            return (fx + lx, fy + ly)
        rad = math.radians(deg)
        c, s = math.cos(rad), math.sin(rad)
        # KiCad footprint rotation is counter-clockwise in Y-up, clockwise or inverted depending on convention;
        # standard 2D transform for KiCad board coords (Y-down with CCW angle):
        return (fx + lx * c + ly * s, fy - lx * s + ly * c)

    # 2. Extract footprints, courtyards, and pads
    courtyards: list[tuple[str, float, float, float, float]] = []
    net_pads: dict[int, list[tuple[str, float, float]]] = {}
    net_names: dict[int, str] = {}

    for nm in re.finditer(r'^\s*\(net\s+(\d+)\s+"([^"]*)"\)', text, re.MULTILINE):
        net_names[int(nm.group(1))] = nm.group(2)

    for fb in _extract_sexpr_blocks(text, "footprint"):
        rm = re.search(r'\(property\s+"Reference"\s+"([^"]+)"', fb) or re.search(r'\(fp_text\s+reference\s+"?([^"\s]+)"?', fb)
        ref = rm.group(1) if rm else "?"
        am = re.search(r"\n\s*\(at\s+([-\d.]+)\s+([-\d.]+)(?:\s+([-\d.]+))?\)", fb)
        if not am:
            am = re.search(r"\(at\s+([-\d.]+)\s+([-\d.]+)(?:\s+([-\d.]+))?\)", fb)
        fx = float(am.group(1)) if am else 0.0
        fy = float(am.group(2)) if am else 0.0
        frot = float(am.group(3)) if (am and am.group(3)) else 0.0

        # Courtyards
        for rb in _extract_sexpr_blocks(fb, "fp_rect"):
            if "CrtYd" not in rb:
                continue
            sm = re.search(r"\(start\s+([-\d.]+)\s+([-\d.]+)\)", rb)
            em = re.search(r"\(end\s+([-\d.]+)\s+([-\d.]+)\)", rb)
            if sm and em:
                pts = [
                    _rot_pt(float(sm.group(1)), float(sm.group(2)), fx, fy, frot),
                    _rot_pt(float(em.group(1)), float(sm.group(2)), fx, fy, frot),
                    _rot_pt(float(sm.group(1)), float(em.group(2)), fx, fy, frot),
                    _rot_pt(float(em.group(1)), float(em.group(2)), fx, fy, frot),
                ]
                courtyards.append((
                    ref,
                    min(p[0] for p in pts),
                    min(p[1] for p in pts),
                    max(p[0] for p in pts),
                    max(p[1] for p in pts),
                ))

        # Pads
        for pb in _extract_sexpr_blocks(fb, "pad"):
            pm_num = re.match(r'\(pad\s+"([^"]*)"', pb)
            pnum = pm_num.group(1) if pm_num else "?"
            pam = re.search(r"\(at\s+([-\d.]+)\s+([-\d.]+)", pb)
            pnm = re.search(r'\(net\s+(\d+)\s+"([^"]*)"\)', pb)
            if pam and pnm:
                nid = int(pnm.group(1))
                net_names.setdefault(nid, pnm.group(2))
                if nid > 0:
                    ax, ay = _rot_pt(float(pam.group(1)), float(pam.group(2)), fx, fy, frot)
                    net_pads.setdefault(nid, []).append((f"{ref}.{pnum}", ax, ay))

    overlaps: list[dict[str, Any]] = []
    for i in range(len(courtyards)):
        r1, ax1, ay1, ax2, ay2 = courtyards[i]
        for j in range(i + 1, len(courtyards)):
            r2, bx1, by1, bx2, by2 = courtyards[j]
            ix = min(ax2, bx2) - max(ax1, bx1)
            iy = min(ay2, by2) - max(ay1, by1)
            if ix > 0.05 and iy > 0.05:
                overlaps.append({"ref_a": r1, "ref_b": r2, "overlap_x_mm": round(ix, 2), "overlap_y_mm": round(iy, 2)})
                errors.append(f"Courtyard overlap between {r1} and {r2} ({ix:.2f} x {iy:.2f} mm).")

    # 3. RF Antenna Keep-Out & Extract Copper Pads/Segments/Vias
    ko_x1, ko_y1, ko_x2, ko_y2 = 164.0, 102.0, 182.0, 117.0

    def _in_ko(px: float, py: float) -> bool:
        return ko_x1 <= px <= ko_x2 and ko_y1 <= py <= ko_y2

    def _seg_hits_ko(x1: float, y1: float, x2: float, y2: float) -> bool:
        for k in range(11):
            t = k / 10.0
            if _in_ko(x1 + t * (x2 - x1), y1 + t * (y2 - y1)):
                return True
        return False

    # Collect pad copper boxes for clearance checking: (nid, ref.pad, layer_mask, x1, y1, x2, y2)
    pad_boxes: list[tuple[int, str, str, float, float, float, float]] = []
    for fb in _extract_sexpr_blocks(text, "footprint"):
        rm = re.search(r'\(property\s+"Reference"\s+"([^"]+)"', fb)
        ref = rm.group(1) if rm else "?"
        am = re.search(r"\n\s*\(at\s+([-\d.]+)\s+([-\d.]+)(?:\s+([-\d.]+))?\)", fb) or re.search(
            r"\(at\s+([-\d.]+)\s+([-\d.]+)(?:\s+([-\d.]+))?\)", fb
        )
        fx = float(am.group(1)) if am else 0.0
        fy = float(am.group(2)) if am else 0.0
        frot = float(am.group(3)) if (am and am.group(3)) else 0.0
        for pb in _extract_sexpr_blocks(fb, "pad"):
            pm_num = re.match(r'\(pad\s+"([^"]*)"', pb)
            pnum = pm_num.group(1) if pm_num else "?"
            pam = re.search(r"\(at\s+([-\d.]+)\s+([-\d.]+)", pb)
            psm = re.search(r"\(size\s+([-\d.]+)\s+([-\d.]+)", pb)
            plm = re.search(r"\(layers\s+([^)]+)\)", pb)
            pnm = re.search(r'\(net\s+(\d+)\s+"([^"]*)"\)', pb)
            nid = int(pnm.group(1)) if pnm else 0
            if pam and psm:
                ax, ay = _rot_pt(float(pam.group(1)), float(pam.group(2)), fx, fy, frot)
                pw, ph = float(psm.group(1)) * 0.5, float(psm.group(2)) * 0.5
                if abs(frot) in (90.0, 270.0):
                    pw, ph = ph, pw
                lay_str = plm.group(1) if plm else "F.Cu"
                pad_boxes.append((nid, f"{ref}.{pnum}", lay_str, ax - pw, ay - ph, ax + pw, ay + ph))

    keepout_violations: list[str] = []
    net_segments: dict[int, list[tuple[float, float, float, float]]] = {}
    all_segs: list[tuple[int, str, float, float, float, float, float]] = []
    for sb in _extract_sexpr_blocks(text, "segment"):
        m = re.search(
            r'\(start\s+([-\d.]+)\s+([-\d.]+)\).*?\(end\s+([-\d.]+)\s+([-\d.]+)\).*?\(width\s+([-\d.]+)\).*?\(layer\s+"([^"]+)"\).*?\(net\s+(\d+)\)',
            sb,
            re.DOTALL,
        )
        if not m:
            continue
        sx1, sy1, sx2, sy2 = float(m.group(1)), float(m.group(2)), float(m.group(3)), float(m.group(4))
        sw, slay, nid = float(m.group(5)), m.group(6), int(m.group(7))
        net_segments.setdefault(nid, []).append((sx1, sy1, sx2, sy2))
        all_segs.append((nid, slay, sw, sx1, sy1, sx2, sy2))
        if _seg_hits_ko(sx1, sy1, sx2, sy2):
            keepout_violations.append(f"Track net {net_names.get(nid, nid)} ({sx1:.1f},{sy1:.1f})->({sx2:.1f},{sy2:.1f}) enters RF keep-out")

    net_vias: dict[int, list[tuple[float, float]]] = {}
    all_vias: list[tuple[int, float, float, float]] = []
    for vb in _extract_sexpr_blocks(text, "via"):
        vm = re.search(r"\(at\s+([-\d.]+)\s+([-\d.]+)\).*?\(size\s+([-\d.]+)\).*?\(net\s+(\d+)\)", vb, re.DOTALL)
        if not vm:
            continue
        vx, vy, vsize, nid = float(vm.group(1)), float(vm.group(2)), float(vm.group(3)), int(vm.group(4))
        net_vias.setdefault(nid, []).append((vx, vy))
        all_vias.append((nid, vx, vy, vsize))
        if _in_ko(vx, vy):
            keepout_violations.append(f"Via net {net_names.get(nid, nid)} at ({vx:.1f},{vy:.1f}) inside RF keep-out")

    # Geometry distance helpers for copper clearance checking
    def _pt_seg_dist2(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> float:
        dx, dy = x2 - x1, y2 - y1
        l2 = dx * dx + dy * dy
        if l2 < 1e-12:
            return (px - x1) ** 2 + (py - y1) ** 2
        t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l2))
        qx, qy = x1 + t * dx, y1 + t * dy
        return (px - qx) ** 2 + (py - qy) ** 2

    def _seg_seg_dist(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
        ax1, ay1, ax2, ay2 = a
        bx1, by1, bx2, by2 = b
        def _ccw(p1, p2, p3):
            return (p3[1] - p1[1]) * (p2[0] - p1[0]) > (p2[1] - p1[1]) * (p3[0] - p1[0])
        if _ccw((ax1, ay1), (bx1, by1), (bx2, by2)) != _ccw((ax2, ay2), (bx1, by1), (bx2, by2)) and _ccw((ax1, ay1), (ax2, ay2), (bx1, by1)) != _ccw((ax1, ay1), (ax2, ay2), (bx2, by2)):
            return 0.0
        d2 = min(
            _pt_seg_dist2(ax1, ay1, bx1, by1, bx2, by2),
            _pt_seg_dist2(ax2, ay2, bx1, by1, bx2, by2),
            _pt_seg_dist2(bx1, by1, ax1, ay1, ax2, ay2),
            _pt_seg_dist2(bx2, by2, ax1, ay1, ax2, ay2),
        )
        return math.sqrt(d2)

    def _seg_rect_dist(sx1: float, sy1: float, sx2: float, sy2: float, rx1: float, ry1: float, rx2: float, ry2: float) -> float:
        # Check if segment intersects box or distance to 4 corners/edges
        min_d2 = float("inf")
        steps = max(4, int(math.hypot(sx2 - sx1, sy2 - sy1) / 0.1) + 1)
        for k in range(steps + 1):
            t = k / steps
            px, py = sx1 + t * (sx2 - sx1), sy1 + t * (sy2 - sy1)
            cx = max(rx1, min(px, rx2))
            cy = max(ry1, min(py, ry2))
            d2 = (px - cx) ** 2 + (py - cy) ** 2
            if d2 < min_d2:
                min_d2 = d2
                if min_d2 == 0.0:
                    return 0.0
        return math.sqrt(min_d2)

    min_clr = 0.20  # 0.20 mm copper-edge clearance floor (matches KiCad 9 default DRC rule)
    copper_clearance_errors: list[str] = []

    for i in range(len(all_segs)):
        n1, l1, w1, ax1, ay1, ax2, ay2 = all_segs[i]
        for j in range(i + 1, len(all_segs)):
            n2, l2, w2, bx1, by1, bx2, by2 = all_segs[j]
            if n1 == n2 or l1 != l2:
                continue
            req = 0.5 * (w1 + w2) + min_clr
            if max(ax1, ax2) + req < min(bx1, bx2) or max(bx1, bx2) + req < min(ax1, ax2):
                continue
            if max(ay1, ay2) + req < min(by1, by2) or max(by1, by2) + req < min(ay1, ay2):
                continue
            d = _seg_seg_dist((ax1, ay1, ax2, ay2), (bx1, by1, bx2, by2))
            gap = d - 0.5 * (w1 + w2)
            if gap < min_clr:
                copper_clearance_errors.append(
                    f"Track clearance ({gap:.2f} mm) between {net_names.get(n1, n1)} & {net_names.get(n2, n2)} on {l1}"
                )

    for n_seg, slay, sw, sx1, sy1, sx2, sy2 in all_segs:
        half_w = 0.5 * sw
        for n_pad, plbl, play, rx1, ry1, rx2, ry2 in pad_boxes:
            if n_pad == n_seg or n_pad == 0:
                continue
            if ("*.Cu" not in play) and (slay not in play):
                continue
            req = half_w + min_clr
            if max(sx1, sx2) + req < rx1 or min(sx1, sx2) - req > rx2:
                continue
            if max(sy1, sy2) + req < ry1 or min(sy1, sy2) - req > ry2:
                continue
            d = _seg_rect_dist(sx1, sy1, sx2, sy2, rx1, ry1, rx2, ry2) - half_w
            if d < min_clr:
                copper_clearance_errors.append(
                    f"Track-to-pad clearance ({d:.2f} mm): net {net_names.get(n_seg, n_seg)} too close to {plbl} ({net_names.get(n_pad, n_pad)}) on {slay}"
                )

    for n_via, vx, vy, vsize in all_vias:
        vr = 0.5 * vsize
        for n_pad, plbl, _play, rx1, ry1, rx2, ry2 in pad_boxes:
            if n_pad == n_via or n_pad == 0:
                continue
            cx = max(rx1, min(vx, rx2))
            cy = max(ry1, min(vy, ry2))
            d = math.hypot(vx - cx, vy - cy) - vr
            if d < min_clr:
                copper_clearance_errors.append(
                    f"Via-to-pad clearance ({d:.2f} mm): net {net_names.get(n_via, n_via)} via at ({vx:.1f},{vy:.1f}) too close to {plbl}"
                )

    for ce in copper_clearance_errors[:30]:
        errors.append(ce)
    if len(copper_clearance_errors) > 30:
        errors.append(f"... and {len(copper_clearance_errors) - 30} more copper clearance errors.")

    zone_nets: set[str] = set()
    for zb in _extract_sexpr_blocks(text, "zone"):
        if "rule_areas" in zb or "keepout" in zb:
            continue
        znm = re.search(r'\(net_name\s+"([^"]*)"\)', zb)
        if znm:
            zone_nets.add(znm.group(1))
        for xm in re.finditer(r"\(xy\s+([-\d.]+)\s+([-\d.]+)\)", zb):
            zx, zy = float(xm.group(1)), float(xm.group(2))
            if ko_x1 + 0.1 < zx < ko_x2 - 0.1 and ko_y1 + 0.1 < zy < ko_y2 - 0.1:
                keepout_violations.append(f"Copper zone vertex ({zx:.1f},{zy:.1f}) inside RF keep-out")

    for kv in keepout_violations:
        errors.append(kv)

    # 4. Net completeness & topological pad-to-pad connectivity
    unrouted_nets: list[str] = []
    disconnected_nets: list[str] = []
    routed_signal_nets = 0

    for nid, pads in sorted(net_pads.items()):
        nname = net_names.get(nid, f"net_{nid}")
        uniq_pts: list[tuple[str, float, float]] = []
        seen_keys: set[tuple[int, int]] = set()
        for label, px, py in pads:
            key = (round(px * 20), round(py * 20))  # 0.05 mm snap
            if key not in seen_keys:
                seen_keys.add(key)
                uniq_pts.append((label, px, py))

        if nname in ("AGND", "DGND"):
            if nname not in zone_nets:
                errors.append(f"Ground net {nname} has no copper pour zone.")
            continue

        if len(uniq_pts) < 2:
            continue

        segs = net_segments.get(nid, [])
        if len(segs) < len(uniq_pts) - 1:
            msg = f"{nname}: {len(segs)} segments for {len(uniq_pts)} pads"
            unrouted_nets.append(msg)
            errors.append(f"Under-routed net {msg}.")
            continue

        # Topological union-find across pad coordinates & segment endpoints (0.05 mm snap)
        parent: dict[tuple[int, int], tuple[int, int]] = {}

        def _snap(x: float, y: float) -> tuple[int, int]:
            return (round(x * 20), round(y * 20))

        def _find(a: tuple[int, int]) -> tuple[int, int]:
            parent.setdefault(a, a)
            while parent[a] != a:
                parent[a] = parent[parent[a]]
                a = parent[a]
            return a

        def _union(a: tuple[int, int], b: tuple[int, int]) -> None:
            ra, rb = _find(a), _find(b)
            if ra != rb:
                parent[rb] = ra

        for _, px, py in uniq_pts:
            _find(_snap(px, py))
        for sx1, sy1, sx2, sy2 in segs:
            _union(_snap(sx1, sy1), _snap(sx2, sy2))

        roots = {_find(_snap(px, py)) for _, px, py in uniq_pts}
        if len(roots) > 1:
            msg = f"{nname}: {len(roots)} disconnected islands across {len(uniq_pts)} pads"
            disconnected_nets.append(msg)
            errors.append(f"Disconnected net {msg}.")
        else:
            routed_signal_nets += 1

    return {
        "ok": len(errors) == 0,
        "scope": "pure-python S-expression, courtyard overlap, RF keep-out, and pad-to-pad net connectivity DRC (not a substitute for KiCad pcbnew/kicad-cli sign-off DRC)",
        "footprints_checked": len(courtyards),
        "signal_nets_verified": routed_signal_nets,
        "zone_nets": sorted(zone_nets),
        "courtyard_overlaps": overlaps,
        "keepout_violations": keepout_violations,
        "unrouted_nets": unrouted_nets,
        "disconnected_nets": disconnected_nets,
        "copper_clearance_error_count": len(copper_clearance_errors),
        "copper_clearance_errors": copper_clearance_errors[:30],
        "error_count": len(errors),
        "errors": errors,
        "warnings": warnings,
    }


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
def render_pcb_3d_py(pcb_path: str, output_dir: str | None = None) -> dict[str, Any]:
    """Generate a realistic multi-part 3D CAD assembly (.obj + .mtl) and isometric 3D SVG preview purely in Python."""
    import math

    path = Path(pcb_path)
    if not path.is_file():
        return {"ok": False, "error": f"PCB file not found: {pcb_path}"}
    text = path.read_text(encoding="utf-8")
    out_dir = Path(output_dir) if output_dir else path.parent / "previews"
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = path.stem

    bx1, by1, bx2, by2 = 100.0, 100.0, 185.0, 160.0
    em = re.search(
        r'\(gr_rect\s+\(start\s+([-\d.]+)\s+([-\d.]+)\)\s+\(end\s+([-\d.]+)\s+([-\d.]+)\).*?\(layer\s+"Edge\.Cuts"\)',
        text,
        re.DOTALL,
    )
    if em:
        bx1, by1 = float(em.group(1)), float(em.group(2))
        bx2, by2 = float(em.group(3)), float(em.group(4))
        if bx1 > bx2:
            bx1, bx2 = bx2, bx1
        if by1 > by2:
            by1, by2 = by2, by1

    pcb_t = 1.6
    # Primitive tuples:
    # ("box", group, x1, y1, z1, x2, y2, z2, mat, rgb, label)
    # ("cyl", group, cx, cy, z1, r, z2, mat, rgb, label)
    prims: list[tuple[Any, ...]] = []
    prims.append(("box", "PCB_FR4", bx1, by1, 0.0, bx2, by2, pcb_t, "pcb_green", (0.04, 0.34, 0.21), ""))

    # Extract copper segments & pads for board surface realism
    cu_segs: list[tuple[float, float, float, float, str]] = []
    for sb in _extract_sexpr_blocks(text, "segment"):
        m = re.search(
            r'\(start\s+([-\d.]+)\s+([-\d.]+)\).*?\(end\s+([-\d.]+)\s+([-\d.]+)\).*?\(layer\s+"([^"]+)"\)',
            sb,
            re.DOTALL,
        )
        if m and m.group(5) == "F.Cu":
            cu_segs.append((float(m.group(1)), float(m.group(2)), float(m.group(3)), float(m.group(4)), "F.Cu"))

    gold_pads: list[tuple[float, float, float, float]] = []
    silver_rgb = (0.80, 0.83, 0.87)
    gold_rgb = (0.88, 0.71, 0.22)
    black_ic = (0.12, 0.14, 0.17)
    dark_hole = (0.05, 0.07, 0.10)

    def _add_box(grp: str, x1: float, y1: float, z1: float, x2: float, y2: float, z2: float, mat: str, rgb: tuple[float, float, float], lbl: str = "") -> None:
        prims.append(("box", grp, min(x1, x2), min(y1, y2), z1, max(x1, x2), max(y1, y2), z2, mat, rgb, lbl))

    def _add_cyl(grp: str, cx: float, cy: float, z1: float, r: float, z2: float, mat: str, rgb: tuple[float, float, float], lbl: str = "") -> None:
        prims.append(("cyl", grp, cx, cy, z1, r, z2, mat, rgb, lbl))

    label_anchors: list[tuple[str, float, float, float]] = []

    for fb in _extract_sexpr_blocks(text, "footprint"):
        rm = re.search(r'\(property\s+"Reference"\s+"([^"]+)"', fb)
        vm = re.search(r'\(property\s+"Value"\s+"([^"]*)"', fb)
        ref = rm.group(1) if rm else "?"
        val = vm.group(1) if vm else ""
        am = re.search(r"\n\s*\(at\s+([-\d.]+)\s+([-\d.]+)(?:\s+([-\d.]+))?\)", fb) or re.search(
            r"\(at\s+([-\d.]+)\s+([-\d.]+)(?:\s+([-\d.]+))?\)", fb
        )
        if not am:
            continue
        fx, fy = float(am.group(1)), float(am.group(2))

        for pb in _extract_sexpr_blocks(fb, "pad"):
            pam = re.search(r"\(at\s+([-\d.]+)\s+([-\d.]+)", pb)
            psm = re.search(r"\(size\s+([-\d.]+)\s+([-\d.]+)", pb)
            if pam and psm:
                px, py = fx + float(pam.group(1)), fy + float(pam.group(2))
                pw, ph = float(psm.group(1)) * 0.5, float(psm.group(2)) * 0.5
                gold_pads.append((px - pw, py - ph, px + pw, py + ph))

        # Footprint bounding fallback from courtyard
        cx1, cy1, cx2, cy2 = fx - 1.0, fy - 0.6, fx + 1.0, fy + 0.6
        for rb in _extract_sexpr_blocks(fb, "fp_rect"):
            if "CrtYd" not in rb:
                continue
            sm = re.search(r"\(start\s+([-\d.]+)\s+([-\d.]+)\)", rb)
            em_r = re.search(r"\(end\s+([-\d.]+)\s+([-\d.]+)\)", rb)
            if sm and em_r:
                lx1, ly1 = float(sm.group(1)) * 0.84, float(sm.group(2)) * 0.84
                lx2, ly2 = float(em_r.group(1)) * 0.84, float(em_r.group(2)) * 0.84
                cx1, cx2 = fx + min(lx1, lx2), fx + max(lx1, lx2)
                cy1, cy2 = fy + min(ly1, ly2), fy + max(ly1, ly2)
                break

        u_ref = ref.upper()
        if u_ref.startswith("H"):
            _add_cyl(ref, fx, fy, pcb_t - 0.02, 2.9, pcb_t + 0.06, "gold_pad", gold_rgb)
            _add_cyl(f"{ref}_hole", fx, fy, pcb_t - 0.05, 1.6, pcb_t + 0.08, "hole", dark_hole)
            continue

        if u_ref == "U8" or "ESP32" in val.upper():
            # Carrier PCB + brushed RF shield + exposed antenna end + castellated pins
            _add_box(ref, cx1, cy1, pcb_t, cx2, cy2, pcb_t + 0.8, "esp_pcb", (0.08, 0.11, 0.14))
            _add_box(f"{ref}_shield", cx1 + 0.6, cy1 + 6.8, pcb_t + 0.8, cx2 - 0.6, cy2 - 0.5, pcb_t + 3.3, "rf_shield", (0.76, 0.80, 0.85))
            # Meander antenna trace on exposed top PCB band
            _add_box(f"{ref}_ant", fx - 5.5, cy1 + 1.5, pcb_t + 0.8, fx + 5.5, cy1 + 4.8, pcb_t + 0.92, "gold_pad", gold_rgb)
            for py_i in range(6):
                py_c = cy1 + 7.5 + py_i * 2.7
                _add_box(f"{ref}_pL{py_i}", cx1 - 0.2, py_c - 0.35, pcb_t, cx1 + 0.5, py_c + 0.35, pcb_t + 0.9, "silver", silver_rgb)
                _add_box(f"{ref}_pR{py_i}", cx2 - 0.5, py_c - 0.35, pcb_t, cx2 + 0.2, py_c + 0.35, pcb_t + 0.9, "silver", silver_rgb)
            label_anchors.append((ref, fx, fy + 3.0, pcb_t + 4.1))
            continue

        if u_ref == "BZ1":
            # Round 12 mm piezo buzzer with acoustic top recess & center hole
            _add_cyl(ref, fx, fy, pcb_t, 5.8, pcb_t + 8.6, "buzzer_body", (0.14, 0.16, 0.20))
            _add_cyl(f"{ref}_rim", fx, fy, pcb_t + 8.6, 4.9, pcb_t + 8.9, "buzzer_top", (0.20, 0.22, 0.27))
            _add_cyl(f"{ref}_hole", fx, fy, pcb_t + 8.9, 1.4, pcb_t + 9.0, "silver", silver_rgb)
            label_anchors.append((ref, fx, fy, pcb_t + 9.8))
            continue

        if u_ref in ("D1", "D2", "D3"):
            led_cols = {
                "D1": ("led_red", (0.92, 0.16, 0.18)),
                "D2": ("led_ir", (0.45, 0.20, 0.88)),
                "D3": ("led_swir", (0.90, 0.55, 0.12)),
            }
            mname, col = led_cols[u_ref]
            _add_cyl(f"{ref}_pin1", fx - 1.27, fy, pcb_t, 0.30, pcb_t + 1.8, "silver", silver_rgb)
            _add_cyl(f"{ref}_pin2", fx + 1.27, fy, pcb_t, 0.30, pcb_t + 1.8, "silver", silver_rgb)
            _add_cyl(f"{ref}_flange", fx, fy, pcb_t + 1.8, 2.85, pcb_t + 2.8, mname, col)
            _add_cyl(ref, fx, fy, pcb_t + 2.8, 2.45, pcb_t + 7.2, mname, col)
            # Multi-step spherical dome crown
            _add_cyl(f"{ref}_d1", fx, fy, pcb_t + 7.2, 2.0, pcb_t + 8.1, mname, col)
            _add_cyl(f"{ref}_d2", fx, fy, pcb_t + 8.1, 1.25, pcb_t + 8.7, mname, col)
            label_anchors.append((ref, fx, fy, pcb_t + 9.5))
            continue

        if u_ref == "PD2":
            # FGA-10 TO-46 cylindrical silver can + glass lens
            _add_cyl(f"{ref}_pin1", fx - 1.27, fy, pcb_t, 0.25, pcb_t + 0.8, "silver", silver_rgb)
            _add_cyl(f"{ref}_pin2", fx + 1.27, fy, pcb_t, 0.25, pcb_t + 0.8, "silver", silver_rgb)
            _add_cyl(f"{ref}_base", fx, fy, pcb_t + 0.8, 2.75, pcb_t + 1.6, "metal_shell", silver_rgb)
            _add_cyl(ref, fx, fy, pcb_t + 1.6, 2.35, pcb_t + 4.8, "metal_shell", silver_rgb)
            _add_cyl(f"{ref}_lens", fx, fy, pcb_t + 4.8, 1.45, pcb_t + 5.1, "glass_dark", (0.10, 0.25, 0.36))
            label_anchors.append((ref, fx, fy, pcb_t + 5.9))
            continue

        if u_ref == "PD1":
            # BPW34 rectangular resin sensor + dark silicon photo die window + leads
            _add_cyl(f"{ref}_p1", fx - 2.54, fy, pcb_t, 0.3, pcb_t + 0.6, "silver", silver_rgb)
            _add_cyl(f"{ref}_p2", fx + 2.54, fy, pcb_t, 0.3, pcb_t + 0.6, "silver", silver_rgb)
            _add_box(ref, fx - 2.6, fy - 2.1, pcb_t + 0.4, fx + 2.6, fy + 2.1, pcb_t + 2.0, "bpw_resin", (0.16, 0.19, 0.24))
            _add_box(f"{ref}_die", fx - 1.5, fy - 1.4, pcb_t + 2.0, fx + 1.5, fy + 1.4, pcb_t + 2.18, "bpw_die", (0.06, 0.20, 0.35))
            label_anchors.append((ref, fx, fy, pcb_t + 2.9))
            continue

        if u_ref.startswith("Q"):
            # TO-92 transistor cylindrical body + 3 silver pins
            for pi, dx in enumerate((-1.27, 0.0, 1.27)):
                _add_cyl(f"{ref}_p{pi}", fx + dx, fy, pcb_t, 0.22, pcb_t + 2.0, "silver", silver_rgb)
            _add_cyl(ref, fx, fy, pcb_t + 2.0, 2.1, pcb_t + 6.2, "ic_black", black_ic)
            continue

        if u_ref == "TH1":
            _add_cyl(f"{ref}_p1", fx - 1.27, fy, pcb_t, 0.22, pcb_t + 1.8, "silver", silver_rgb)
            _add_cyl(f"{ref}_p2", fx + 1.27, fy, pcb_t, 0.22, pcb_t + 1.8, "silver", silver_rgb)
            _add_cyl(ref, fx, fy, pcb_t + 1.8, 1.35, pcb_t + 3.8, "therm_blue", (0.14, 0.48, 0.72))
            continue

        if u_ref in ("B1", "B2", "B3", "B_BOOT", "B_RST") or (u_ref.startswith("B") and u_ref[1:].isdigit()):
            # 6 mm tactile push button with metal plate & cylindrical plunger
            _add_box(ref, fx - 3.0, fy - 3.0, pcb_t + 0.2, fx + 3.0, fy + 3.0, pcb_t + 2.5, "ic_black", black_ic)
            _add_box(f"{ref}_cap", fx - 2.6, fy - 2.6, pcb_t + 2.5, fx + 2.6, fy + 2.6, pcb_t + 2.8, "metal_shell", silver_rgb)
            btn_mat, btn_rgb = ("btn_boot", (0.75, 0.22, 0.22)) if u_ref in ("B_BOOT", "B_RST") else ("btn_dark", (0.20, 0.22, 0.26))
            _add_cyl(f"{ref}_btn", fx, fy, pcb_t + 2.8, 1.65, pcb_t + 4.3, btn_mat, btn_rgb)
            for lx in (-3.2, 3.2):
                for ly in (-2.2, 2.2):
                    _add_box(f"{ref}_lg", fx + lx - 0.3, fy + ly - 0.3, pcb_t, fx + lx + 0.3, fy + ly + 0.3, pcb_t + 0.8, "silver", silver_rgb)
            label_anchors.append((ref, fx, fy, pcb_t + 5.1))
            continue

        if u_ref == "J1":
            # USB-C stainless shell + recessed dark opening facing left edge (-X or bottom)
            _add_box(ref, cx1, cy1, pcb_t, cx2, cy2, pcb_t + 3.2, "metal_shell", (0.74, 0.77, 0.82))
            _add_box(f"{ref}_port", cx1 + 0.8, cy2 - 0.6, pcb_t + 0.5, cx2 - 0.8, cy2 + 0.05, pcb_t + 2.7, "hole", dark_hole)
            _add_box(f"{ref}_tongue", cx1 + 1.6, cy2 - 0.4, pcb_t + 1.4, cx2 - 1.6, cy2 + 0.02, pcb_t + 1.8, "pin_hdr", (0.20, 0.22, 0.26))
            label_anchors.append((ref, fx, fy, pcb_t + 4.0))
            continue

        if u_ref == "J_BAT":
            # White JST-PH housing + recessed cavity + 2 gold pins
            _add_box(ref, cx1, cy1, pcb_t, cx2, cy2, pcb_t + 5.5, "white_plastic", (0.91, 0.92, 0.95))
            _add_box(f"{ref}_cav", cx1 + 0.8, cy1 + 0.8, pcb_t + 2.5, cx2 - 0.8, cy2 - 0.8, pcb_t + 5.55, "pin_hdr", (0.68, 0.70, 0.75))
            _add_box(f"{ref}_g1", fx - 1.0 - 0.2, fy - 0.2, pcb_t + 1.0, fx - 1.0 + 0.2, fy + 0.2, pcb_t + 4.6, "gold_pad", gold_rgb)
            _add_box(f"{ref}_g2", fx + 1.0 - 0.2, fy - 0.2, pcb_t + 1.0, fx + 1.0 + 0.2, fy + 0.2, pcb_t + 4.6, "gold_pad", gold_rgb)
            label_anchors.append((ref, fx, fy, pcb_t + 6.3))
            continue

        if u_ref == "J3":
            # MicroSD metal cage + dark front card slot
            _add_box(ref, cx1, cy1, pcb_t, cx2, cy2, pcb_t + 1.9, "metal_shell", (0.72, 0.76, 0.82))
            _add_box(f"{ref}_slot", cx1 + 1.0, cy2 - 0.5, pcb_t + 0.3, cx2 - 1.0, cy2 + 0.05, pcb_t + 1.5, "hole", dark_hole)
            label_anchors.append((ref, fx, fy, pcb_t + 2.7))
            continue

        if u_ref in ("J2", "FSR1", "J_UART"):
            n_pins = 4 if u_ref in ("J2", "J_UART") else 2
            _add_box(ref, cx1, cy1, pcb_t, cx2, cy2, pcb_t + 2.5, "pin_hdr", (0.14, 0.16, 0.19))
            start_dx = -((n_pins - 1) * 2.54) * 0.5
            for pi in range(n_pins):
                px_c = fx + start_dx + pi * 2.54
                _add_box(f"{ref}_pin{pi}", px_c - 0.32, fy - 0.32, pcb_t + 2.5, px_c + 0.32, fy + 0.32, pcb_t + 8.5, "gold_pad", gold_rgb)
            label_anchors.append((ref, fx, fy, pcb_t + 9.3))
            continue

        if u_ref.startswith("U"):
            # SOIC / MSOP / SOT-23 epoxy package + Pin-1 dot + silver gull-wing pins
            _add_box(ref, cx1 + 0.6, cy1 + 0.2, pcb_t + 0.15, cx2 - 0.6, cy2 - 0.2, pcb_t + 1.65, "ic_black", black_ic)
            _add_cyl(f"{ref}_pin1dot", cx1 + 1.2, cy1 + 0.8, pcb_t + 1.65, 0.32, pcb_t + 1.70, "white_plastic", (0.90, 0.92, 0.95))
            n_side = 5 if u_ref == "U7" else (4 if u_ref in ("U1", "U2", "U3", "U4") else 3)
            span_y = max(1.5, (cy2 - cy1) - 1.2)
            for li in range(n_side):
                ly = cy1 + 0.6 + (li / max(1, n_side - 1)) * span_y
                _add_box(f"{ref}_lL{li}", cx1 - 0.1, ly - 0.22, pcb_t, cx1 + 0.65, ly + 0.22, pcb_t + 0.65, "silver", silver_rgb)
                _add_box(f"{ref}_lR{li}", cx2 - 0.65, ly - 0.22, pcb_t, cx2 + 0.1, ly + 0.22, pcb_t + 0.65, "silver", silver_rgb)
            label_anchors.append((ref, fx, fy, pcb_t + 2.4))
            continue

        # 0805 SMD / Diode passives with silver solder end-caps on left & right ends
        body_mat, body_rgb, bh = (
            ("cap_tan", (0.78, 0.56, 0.27), 1.15)
            if u_ref.startswith("C")
            else ("inductor", (0.36, 0.40, 0.46), 1.15)
            if u_ref.startswith("L")
            else ("res_dark", (0.16, 0.20, 0.27), 0.78)
        )
        w_tot = max(1.4, cx2 - cx1)
        cap_w = min(0.45, w_tot * 0.24)
        _add_box(f"{ref}_capL", cx1, cy1, pcb_t, cx1 + cap_w, cy2, pcb_t + bh, "silver", silver_rgb)
        _add_box(ref, cx1 + cap_w, cy1, pcb_t, cx2 - cap_w, cy2, pcb_t + bh, body_mat, body_rgb)
        _add_box(f"{ref}_capR", cx2 - cap_w, cy1, pcb_t, cx2, cy2, pcb_t + bh, "silver", silver_rgb)

    cx_off = 0.5 * (bx1 + bx2)
    cy_off = 0.5 * (by1 + by2)
    mtl_path = out_dir / f"{stem}_pcba.mtl"
    obj_path = out_dir / f"{stem}_pcba.obj"

    seen_mats: dict[str, tuple[float, float, float]] = {}
    for p in prims:
        if p[0] == "box":
            seen_mats[p[8]] = p[9]
        else:
            seen_mats[p[7]] = p[8]

    mtl_lines = ["# Realistic Parametric 3D Material Library for glucometer_v3"]
    for mname, (r, g, bl) in sorted(seen_mats.items()):
        mtl_lines += [f"newmtl {mname}", f"Kd {r:.3f} {g:.3f} {bl:.3f}", "Ka 0.16 0.16 0.16", "Ks 0.35 0.35 0.35", "Ns 64", ""]
    mtl_path.write_text("\n".join(mtl_lines), encoding="utf-8")

    obj_lines = [
        f"# Realistic Multi-Part 3D PCBA Model from {path.name} (pure-Python)",
        f"mtllib {mtl_path.name}",
    ]
    v_idx = 1
    face_defs = [(1, 2, 3, 4), (5, 8, 7, 6), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 8, 4), (4, 8, 5, 1)]
    cyl_sides = 18

    for p in prims:
        if p[0] == "box":
            _kind, grp, x1, y1, z1, x2, y2, z2, mat_name, _rgb, _lbl = p
            ax1, ay1 = x1 - cx_off, -(y1 - cy_off)
            ax2, ay2 = x2 - cx_off, -(y2 - cy_off)
            verts = [
                (ax1, ay2, z1), (ax2, ay2, z1), (ax2, ay1, z1), (ax1, ay1, z1),
                (ax1, ay2, z2), (ax2, ay2, z2), (ax2, ay1, z2), (ax1, ay1, z2),
            ]
            obj_lines += [f"o {grp}", f"usemtl {mat_name}"]
            for vx, vy, vz in verts:
                obj_lines.append(f"v {vx:.3f} {vy:.3f} {vz:.3f}")
            for a, b, c, d in face_defs:
                obj_lines.append(f"f {v_idx+a-1} {v_idx+b-1} {v_idx+c-1} {v_idx+d-1}")
            v_idx += 8
        else:
            _kind, grp, cx, cy, z1, rad, z2, mat_name, _rgb, _lbl = p
            acx, acy = cx - cx_off, -(cy - cy_off)
            obj_lines += [f"o {grp}", f"usemtl {mat_name}"]
            bot_center = v_idx
            top_center = v_idx + 1
            obj_lines.append(f"v {acx:.3f} {acy:.3f} {z1:.3f}")
            obj_lines.append(f"v {acx:.3f} {acy:.3f} {z2:.3f}")
            ring_start = v_idx + 2
            for si in range(cyl_sides):
                ang = 2.0 * math.pi * si / cyl_sides
                vx = acx + rad * math.cos(ang)
                vy = acy + rad * math.sin(ang)
                obj_lines.append(f"v {vx:.3f} {vy:.3f} {z1:.3f}")
                obj_lines.append(f"v {vx:.3f} {vy:.3f} {z2:.3f}")
            for si in range(cyl_sides):
                nxt = (si + 1) % cyl_sides
                b0, t0 = ring_start + 2 * si, ring_start + 2 * si + 1
                b1, t1 = ring_start + 2 * nxt, ring_start + 2 * nxt + 1
                obj_lines.append(f"f {b0} {b1} {t1} {t0}")
                obj_lines.append(f"f {bot_center} {b1} {b0}")
                obj_lines.append(f"f {top_center} {t0} {t1}")
            v_idx += 2 + 2 * cyl_sides

    obj_path.write_text("\n".join(obj_lines), encoding="utf-8")

    # Realistic Isometric 3D SVG preview
    ang_x = math.radians(32.0)
    scale = 7.4

    def _iso(px: float, py: float, pz: float) -> tuple[float, float]:
        rx = px - cx_off
        ry = py - cy_off
        sx = (rx - ry) * math.cos(ang_x) * scale + 560.0
        sy = ((rx + ry) * math.sin(ang_x) - pz * 1.15) * scale + 415.0
        return (sx, sy)

    def _hex(rgb: tuple[float, float, float], factor: float) -> str:
        r = max(0, min(255, int(rgb[0] * 255 * factor)))
        g = max(0, min(255, int(rgb[1] * 255 * factor)))
        b = max(0, min(255, int(rgb[2] * 255 * factor)))
        return f"#{r:02x}{g:02x}{b:02x}"

    svg_3d = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1120 760" width="1120" height="760" font-family="Consolas, monospace">',
        '<rect x="0" y="0" width="1120" height="760" fill="#0f172a"/>',
        f'<text x="24" y="34" font-size="18" font-weight="bold" fill="#f8fafc">3D Realistic PCBA Assembly Preview: {path.name} ({bx2-bx1:.0f} x {by2-by1:.0f} mm)</text>',
        '<text x="24" y="56" font-size="12" fill="#94a3b8">Multi-part cylinders, domes, gull-wing IC leads, 0805 end-caps, copper pads/traces &amp; .obj/.mtl CAD mesh</text>',
    ]

    # Separate board base, surface details, and 3D primitives sorted back-to-front
    board_prim = prims[0]
    p001 = _iso(board_prim[2], board_prim[3], board_prim[7])
    p101 = _iso(board_prim[5], board_prim[3], board_prim[7])
    p111 = _iso(board_prim[5], board_prim[6], board_prim[7])
    p011 = _iso(board_prim[2], board_prim[6], board_prim[7])
    p100 = _iso(board_prim[5], board_prim[3], board_prim[4])
    p110 = _iso(board_prim[5], board_prim[6], board_prim[4])
    p010 = _iso(board_prim[2], board_prim[6], board_prim[4])
    svg_3d.append(f'<polygon points="{p101[0]:.1f},{p101[1]:.1f} {p111[0]:.1f},{p111[1]:.1f} {p110[0]:.1f},{p110[1]:.1f} {p100[0]:.1f},{p100[1]:.1f}" fill="#073d26" stroke="#facc15" stroke-width="1.3"/>')
    svg_3d.append(f'<polygon points="{p011[0]:.1f},{p011[1]:.1f} {p111[0]:.1f},{p111[1]:.1f} {p110[0]:.1f},{p110[1]:.1f} {p010[0]:.1f},{p010[1]:.1f}" fill="#052e1d" stroke="#facc15" stroke-width="1.3"/>')
    svg_3d.append(f'<polygon points="{p001[0]:.1f},{p001[1]:.1f} {p101[0]:.1f},{p101[1]:.1f} {p111[0]:.1f},{p111[1]:.1f} {p011[0]:.1f},{p011[1]:.1f}" fill="#0b5737" stroke="#facc15" stroke-width="1.3"/>')

    # Subtle F.Cu copper traces & gold ENIG pads on board top face
    for sx1, sy1, sx2, sy2, _ly in cu_segs:
        a = _iso(sx1, sy1, pcb_t + 0.01)
        b = _iso(sx2, sy2, pcb_t + 0.01)
        svg_3d.append(f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{b[0]:.1f}" y2="{b[1]:.1f}" stroke="#15804f" stroke-width="1.5" stroke-linecap="round"/>')
    for gx1, gy1, gx2, gy2 in gold_pads:
        q1 = _iso(gx1, gy1, pcb_t + 0.02)
        q2 = _iso(gx2, gy1, pcb_t + 0.02)
        q3 = _iso(gx2, gy2, pcb_t + 0.02)
        q4 = _iso(gx1, gy2, pcb_t + 0.02)
        svg_3d.append(f'<polygon points="{q1[0]:.1f},{q1[1]:.1f} {q2[0]:.1f},{q2[1]:.1f} {q3[0]:.1f},{q3[1]:.1f} {q4[0]:.1f},{q4[1]:.1f}" fill="#d4af37"/>')

    def _sort_key(p: tuple[Any, ...]) -> tuple[float, float, float]:
        if p[0] == "box":
            return (0.5 * (p[2] + p[5]) + 0.5 * (p[3] + p[6]), p[4], 0.0)
        return (p[2] + p[3], p[4], 1.0)

    for p in sorted(prims[1:], key=_sort_key):
        if p[0] == "box":
            _kind, _grp, x1, y1, z1, x2, y2, z2, _mat, rgb, _lbl = p
            c001 = _iso(x1, y1, z2)
            c101 = _iso(x2, y1, z2)
            c111 = _iso(x2, y2, z2)
            c011 = _iso(x1, y2, z2)
            c100 = _iso(x2, y1, z1)
            c110 = _iso(x2, y2, z1)
            c010 = _iso(x1, y2, z1)
            fr = f"{c101[0]:.1f},{c101[1]:.1f} {c111[0]:.1f},{c111[1]:.1f} {c110[0]:.1f},{c110[1]:.1f} {c100[0]:.1f},{c100[1]:.1f}"
            ff = f"{c011[0]:.1f},{c011[1]:.1f} {c111[0]:.1f},{c111[1]:.1f} {c110[0]:.1f},{c110[1]:.1f} {c010[0]:.1f},{c010[1]:.1f}"
            ft = f"{c001[0]:.1f},{c001[1]:.1f} {c101[0]:.1f},{c101[1]:.1f} {c111[0]:.1f},{c111[1]:.1f} {c011[0]:.1f},{c011[1]:.1f}"
            svg_3d.append(f'<polygon points="{fr}" fill="{_hex(rgb, 0.72)}" stroke="#0f172a" stroke-width="0.5"/>')
            svg_3d.append(f'<polygon points="{ff}" fill="{_hex(rgb, 0.56)}" stroke="#0f172a" stroke-width="0.5"/>')
            svg_3d.append(f'<polygon points="{ft}" fill="{_hex(rgb, 1.00)}" stroke="#0f172a" stroke-width="0.5"/>')
        else:
            _kind, _grp, cx, cy, z1, rad, z2, _mat, rgb, _lbl = p
            # Isometric cylinder: shaded polygon strips around front-facing arc + elliptical top face
            n_seg = 16
            top_pts: list[tuple[float, float]] = []
            bot_pts: list[tuple[float, float]] = []
            for si in range(n_seg):
                ang = 2.0 * math.pi * si / n_seg
                px_r = cx + rad * math.cos(ang)
                py_r = cy + rad * math.sin(ang)
                top_pts.append(_iso(px_r, py_r, z2))
                bot_pts.append(_iso(px_r, py_r, z1))
            for si in range(n_seg):
                nxt = (si + 1) % n_seg
                mid_ang = 2.0 * math.pi * (si + 0.5) / n_seg
                # Front-facing half in isometric view (cos + sin > -0.2)
                if math.cos(mid_ang) + math.sin(mid_ang) > -0.15:
                    shade = 0.52 + 0.28 * max(0.0, math.cos(mid_ang - 0.5))
                    quad = (
                        f"{top_pts[si][0]:.1f},{top_pts[si][1]:.1f} "
                        f"{top_pts[nxt][0]:.1f},{top_pts[nxt][1]:.1f} "
                        f"{bot_pts[nxt][0]:.1f},{bot_pts[nxt][1]:.1f} "
                        f"{bot_pts[si][0]:.1f},{bot_pts[si][1]:.1f}"
                    )
                    svg_3d.append(f'<polygon points="{quad}" fill="{_hex(rgb, shade)}"/>')
            top_poly = " ".join(f"{pt[0]:.1f},{pt[1]:.1f}" for pt in top_pts)
            svg_3d.append(f'<polygon points="{top_poly}" fill="{_hex(rgb, 1.0)}" stroke="#0f172a" stroke-width="0.55"/>')

    for ref, lx, ly, lz in label_anchors:
        tx, ty = _iso(lx, ly, lz)
        bw = max(22.0, len(ref) * 7.2 + 8.0)
        svg_3d.append(
            f'<rect x="{tx - bw*0.5:.1f}" y="{ty - 10.5:.1f}" width="{bw:.1f}" height="14" rx="3" fill="rgba(15,23,42,0.82)"/>'
            f'<text x="{tx:.1f}" y="{ty:.1f}" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#f8fafc">{ref}</text>'
        )

    svg_3d.append('<text x="24" y="736" font-size="11.5" fill="#cbd5e1">Notice: Pure-Python multi-part 3D CAD assembly (open _pcba.obj in Windows 3D Viewer / Blender for orbit). Screening prototype only.</text>')
    svg_3d.append("</svg>")
    iso_svg_path = out_dir / f"{stem}_3d_iso.svg"
    iso_svg_path.write_text("\n".join(svg_3d), encoding="utf-8")

    return {
        "ok": True,
        "scope": "pure-python multi-part 3D Wavefront OBJ + isometric SVG generated from .kicad_pcb geometry (not a vendor-library STEP export)",
        "obj_path": str(obj_path),
        "mtl_path": str(mtl_path),
        "iso_svg_path": str(iso_svg_path),
        "primitives_exported": len(prims),
    }


@mcp.tool()
def export_pcb_models_and_fab(pcb_path: str, output_dir: str) -> dict[str, Any]:
    """Export PCB SVG (and 3D STEP/Gerbers when kicad-cli is installed, or pure-Python 3D OBJ/ISO otherwise)."""
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = Path(pcb_path).stem
    if not _find_kicad_cli():
        return {
            "mode": "pure-python-lightweight",
            "svg": render_pcb_svg_py(pcb_path, str(out_dir / f"{stem}_pcb_preview.svg")),
            "model_3d_py": render_pcb_3d_py(pcb_path, str(out_dir)),
            "note": "Parametric 3D OBJ/MTL + Isometric SVG generated in Python. Vendor STEP 3D & Gerber export require KiCad CLI or KiCanvas/JLCPCB.",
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
