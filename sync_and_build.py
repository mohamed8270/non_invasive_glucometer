"""One-command V3.0 KiCad build, validation, preview export, and safe Git sync script.

Usage:
    python sync_and_build.py
    python sync_and_build.py "custom commit message"
    python sync_and_build.py --no-git
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BUILD_SCRIPT = ROOT / "hardware" / "glucometer_v3" / "build_glucometer_kicad.py"
KICAD_DIR = ROOT / "hardware" / "glucometer_v3"
PREVIEWS_DIR = KICAD_DIR / "previews"
SCH_PATH = KICAD_DIR / "glucometer_v3.kicad_sch"
PCB_PATH = KICAD_DIR / "glucometer_v3.kicad_pcb"
MCP_DIR = ROOT / "tools" / "kicad_fastmcp"

BLOCKED_PATTERNS = (
    "secrets.h",
    "secrets.ino",
    "iot_key.h",
    "datasheet_29_8_22.xlsx",
    "error.xlsx",
    "sugar_value.xlsx",
    "participant_card.pdf",
    "ml_pipeline/data",
    "custom_circuit_diagram.",
    "custom_circuit_components.txt",
)


def _run(cmd: list[str], cwd: Path = ROOT) -> subprocess.CompletedProcess[str]:
    print(f"\n> {' '.join(cmd)}")
    res = subprocess.run(cmd, cwd=str(cwd), text=True, capture_output=True, check=False)
    if res.stdout.strip():
        print(res.stdout.strip())
    if res.stderr.strip():
        print(res.stderr.strip(), file=sys.stderr)
    return res


def build_and_validate() -> bool:
    """Regenerate V3.0 KiCad files and run pure-Python validation + SVG previews."""
    if not BUILD_SCRIPT.is_file():
        print(f"Missing build script: {BUILD_SCRIPT}", file=sys.stderr)
        return False

    res = _run([sys.executable, str(BUILD_SCRIPT)])
    if res.returncode != 0:
        return False

    sys.path.insert(0, str(MCP_DIR))
    import server  # noqa: E402

    val = server.validate_kicad_schematic_py(str(SCH_PATH))
    pcb_val = server.validate_kicad_pcb_py(str(PCB_PATH))
    bom = server.export_bom_csv_py(str(SCH_PATH), str(KICAD_DIR / "glucometer_v3_bom_grouped.csv"))
    sch_svg = server.render_schematic_svg_py(str(SCH_PATH), str(PREVIEWS_DIR / "glucometer_v3_sch.svg"))
    pcb_svg = server.render_pcb_svg_py(str(PCB_PATH), str(PREVIEWS_DIR / "glucometer_v3_pcb.svg"))
    pcb_3d = server.render_pcb_3d_py(str(PCB_PATH), str(PREVIEWS_DIR))

    print("\n=== Pure-Python KiCad Validation & Preview Summary ===")
    print("SCH Val: ", json.dumps(val, indent=2))
    print("PCB DRC: ", json.dumps(pcb_val, indent=2))
    print("BOM:     ", json.dumps(bom, indent=2))
    print("SCH SVG: ", json.dumps(sch_svg, indent=2))
    print("PCB SVG: ", json.dumps(pcb_svg, indent=2))
    print("PCB 3D:  ", json.dumps(pcb_3d, indent=2))

    afe_sim = KICAD_DIR / "sim_v3_afe.py"
    if afe_sim.is_file():
        sim_res = _run([sys.executable, str(afe_sim)])
        if sim_res.returncode != 0:
            return False

    stl_script = KICAD_DIR / "build_enclosure_stl.py"
    if stl_script.is_file():
        stl_res = _run([sys.executable, str(stl_script)])
        if stl_res.returncode != 0:
            return False

    pdf_script = KICAD_DIR / "generate_buying_guide_pdf.py"
    if pdf_script.is_file():
        pdf_res = _run([sys.executable, str(pdf_script)])
        if pdf_res.returncode != 0:
            return False

    ml_script = ROOT / "ml_pipeline" / "train_loso_and_export.py"
    if ml_script.is_file():
        ml_res = _run([sys.executable, str(ml_script)])
        if ml_res.returncode != 0:
            return False

    return bool(val.get("ok")) and bool(pcb_val.get("ok"))


def safe_git_sync(commit_msg: str) -> int:
    """Stage changes safely (respecting .gitignore + PII guard), commit, and push."""
    _run(["git", "add", "-A"])
    status = _run(["git", "status", "--porcelain"])
    if status.returncode != 0:
        return status.returncode

    staged_lines = [ln for ln in status.stdout.splitlines() if ln.strip()]
    if not staged_lines:
        print("\nNothing new to commit; repository is already up to date.")
        return 0

    for ln in staged_lines:
        lower = ln.lower()
        for pat in BLOCKED_PATTERNS:
            if pat in lower:
                print(f"\nABORTED: Sensitive/ignored file matched guard ({pat}): {ln}", file=sys.stderr)
                _run(["git", "reset"])
                return 2

    commit_res = _run(["git", "commit", "-m", commit_msg])
    if commit_res.returncode != 0:
        return commit_res.returncode

    push_res = _run(["git", "push", "origin", "main"])
    return push_res.returncode


def main() -> int:
    args = sys.argv[1:]
    no_git = "--no-git" in args
    msg_parts = [a for a in args if a != "--no-git"]
    commit_msg = msg_parts[0] if msg_parts else "chore: rebuild V3.0 KiCad files, previews, and sync workspace"

    if not build_and_validate():
        print("\nBuild/validation failed; skipping Git sync.", file=sys.stderr)
        return 1

    if no_git:
        print("\n--no-git specified; skipping Git commit and push.")
        return 0

    return safe_git_sync(commit_msg)


if __name__ == "__main__":
    raise SystemExit(main())
