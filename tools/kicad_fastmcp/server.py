"""Lightweight Python FastMCP server for KiCad EDA schematic, PCB, ERC/DRC, and 3D export."""

from __future__ import annotations

import json
import os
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
    """Locate kicad-cli executable from env, PATH, or standard Windows/Linux/macOS paths."""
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
    """Execute kicad-cli with arguments and return structured output."""
    cli = _find_kicad_cli()
    if not cli:
        return {
            "ok": False,
            "error": (
                "kicad-cli not found. Install KiCad 8/9 or set KICAD_CLI_PATH "
                "(e.g., C:\\Program Files\\KiCad\\8.0\\bin\\kicad-cli.exe)."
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


@mcp.tool()
def check_kicad_env() -> dict[str, Any]:
    """Check installed kicad-cli version, library paths, and optional Python EDA packages."""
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

    lib_dirs = [
        p
        for p in (
            r"C:\Program Files\KiCad\9.0\share\kicad\symbols",
            r"C:\Program Files\KiCad\8.0\share\kicad\symbols",
            r"C:\Program Files\KiCad\9.0\share\kicad\footprints",
            r"C:\Program Files\KiCad\8.0\share\kicad\footprints",
        )
        if Path(p).exists()
    ]
    return {
        "kicad_cli_found": cli is not None,
        "kicad_cli_path": cli,
        "kicad_version": version,
        "detected_library_dirs": lib_dirs,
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
        f'  (generator_version "1.0")\n'
        f'  (uuid "{sch_uuid}")\n'
        f'  (paper "A3")\n'
        f'  (title_block\n'
        f'    (title "{_esc(project_name)}")\n'
        f'    (comment 1 "Generated by kicad-fastmcp")\n'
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
        f'  (generator_version "1.0")\n'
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
        f'  (gr_rect (start 100 100) (end 180 155) (stroke (width 0.1) (type default)) (fill none) (layer "Edge.Cuts") (uuid "{pcb_uuid}"))\n'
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
    """Write a complete KiCad .kicad_sch or .kicad_pcb S-expression file safely."""
    target = Path(file_path)
    if target.suffix not in (".kicad_sch", ".kicad_pcb", ".kicad_sym", ".kicad_mod", ".kicad_pro"):
        return {"ok": False, "error": f"Unsupported KiCad extension: {target.suffix}"}
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(s_expression_content, encoding="utf-8")
    return {"ok": True, "path": str(target), "bytes": target.stat().st_size}


@mcp.tool()
def inspect_kicad_schematic(sch_path: str) -> dict[str, Any]:
    """Summarize symbols, values, footprints, and labels in a .kicad_sch file."""
    path = Path(sch_path)
    if not path.is_file():
        return {"ok": False, "error": f"File not found: {sch_path}"}
    text = path.read_text(encoding="utf-8", errors="replace")
    refs: list[str] = []
    labels: list[str] = []
    for line in text.splitlines():
        s = line.strip()
        if s.startswith('(property "Reference"'):
            parts = s.split('"')
            if len(parts) >= 4:
                refs.append(parts[3])
        elif s.startswith("(label ") or s.startswith("(global_label "):
            parts = s.split('"')
            if len(parts) >= 2:
                labels.append(parts[1])
    return {
        "ok": True,
        "path": str(path),
        "size_bytes": len(text),
        "symbol_references": refs,
        "net_labels": sorted(set(labels)),
    }


@mcp.tool()
def run_erc(sch_path: str, output_json_path: str | None = None) -> dict[str, Any]:
    """Run KiCad Electrical Rules Check (ERC) headlessly on a .kicad_sch file."""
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
    """Run KiCad Design Rules Check (DRC) headlessly on a .kicad_pcb file."""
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
    """Export schematic to SVG or PDF via kicad-cli so the circuit can be viewed."""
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
    """Export PCB SVG, 3D STEP model, and Gerber fabrication files via kicad-cli."""
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = Path(pcb_path).stem

    svg_res = _run_cli(
        ["pcb", "export", "svg", "--layers", "F.Cu,B.Cu,F.SilkS,Edge.Cuts", "--output", str(out_dir / f"{stem}_pcb.svg"), pcb_path]
    )
    step_res = _run_cli(
        ["pcb", "export", "step", "--subst-models", "--output", str(out_dir / f"{stem}.step"), pcb_path]
    )
    gerber_dir = out_dir / "gerbers"
    gerber_dir.mkdir(exist_ok=True)
    gerber_res = _run_cli(
        ["pcb", "export", "gerbers", "--output", str(gerber_dir), pcb_path]
    )
    return {
        "svg": svg_res,
        "step_3d": step_res,
        "gerbers": gerber_res,
    }


if __name__ == "__main__":
    mcp.run()
