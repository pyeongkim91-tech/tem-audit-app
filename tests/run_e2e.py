#!/usr/bin/env python3
"""End-to-end attempt: run the frozen analyzer on the synthetic fixture
through the GUI's own command builder (audit_app.runner), then close the
audit loop: write a force_reject ledger with audit_app.actions_io from the
risk ranking and re-run with --actions, verifying accepted N drops by 1.

Run:  .venv/bin/python tests/run_e2e.py
Prints PASS/FAIL lines; on analyzer failure prints its exact stderr tail.
"""
import shutil
import subprocess
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Windows consoles/pipes default to the locale codec (e.g. cp949), which
# cannot encode the em-dash used in result lines; force UTF-8 output.
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from audit_app import actions_io
from audit_app.runner import AnalyzerRunner

HERE = Path(__file__).resolve().parent
DATASET = HERE / "fixture_dataset"
CONFIG = DATASET / "fixture_config.json"
OUT = HERE / "fixture_out"
PYTHON = sys.executable

failures = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
    if not ok:
        failures.append(name)


def run_analyzer(actions: Path | None = None) -> subprocess.CompletedProcess:
    cmd = AnalyzerRunner.build_command(
        CONFIG, DATASET, OUT, actions=actions, bootstrap=200, seed=42, python=PYTHON
    )
    print("$", " ".join(cmd))
    return subprocess.run(cmd, capture_output=True, text=True, timeout=1200)


if not CONFIG.exists():
    print("fixture missing — run tests/make_fixture.py first")
    sys.exit(2)

# Hermetic reruns (added 2026-10-23): the analyzer auto-loads an existing
# <out>/01_OBJECT_AUDIT/review_actions.csv when --actions is not passed, so
# a previous run's ledger would silently apply to this "first" pass and the
# accepted-count check would compare against a contaminated baseline.
if OUT.exists():
    shutil.rmtree(OUT)

proc = run_analyzer()
tail = "\n".join((proc.stdout + "\n" + proc.stderr).splitlines()[-15:])
print("---- analyzer output (tail) ----")
print(tail)
print("--------------------------------")
check("analyzer exit code 0", proc.returncode == 0, f"exit={proc.returncode}")
if proc.returncode != 0:
    print("ANALYZER REJECTED THE FIXTURE — stopping (see output above).")
    sys.exit(1)

tables = OUT / "02_RESULTS" / "tables"
accepted_path = tables / "accepted_particles.csv"
check("accepted_particles.csv exists", accepted_path.exists())
accepted = pd.read_csv(accepted_path)
print(f"accepted particles (first pass): {len(accepted)}")
check("some particles accepted", len(accepted) > 10, f"N={len(accepted)}")
summary = pd.read_csv(tables / "condition_summary_primary_1p2M.csv")
print(summary[["condition", "N_particles", "pooled_mean_ecd_nm"]].to_string(index=False))
qc = list((OUT / "01_OBJECT_AUDIT" / "qc_overlays").glob("*.png"))
check("QC overlays written", len(qc) == 4, f"{len(qc)} files")
risk_path = OUT / "01_OBJECT_AUDIT" / "risk_atlas" / "accepted_object_risk_ranking.csv"
check("risk ranking written", risk_path.exists())
ledger = OUT / "01_OBJECT_AUDIT" / "review_actions.csv"
check(
    "empty ledger auto-created with exact header",
    ledger.exists()
    and ledger.read_text(encoding="utf-8").splitlines()[0]
    == "action,image_key,y,x,reason,review_actor",
)

# ---- close the loop: GUI-style audit write-back + rerun -------------------
risk = pd.read_csv(risk_path)
top = risk.iloc[0]
rows = [
    {
        "action": "force_reject",
        "image_key": str(top["image_key"]),
        "y": float(top["centroid_y_px"]),
        "x": float(top["centroid_x_px"]),
        "reason": "e2e synthetic doublet check",
        "review_actor": "gui-e2e",
    }
]
actions_io.write_actions(ledger, rows)
proc2 = run_analyzer(actions=ledger)
tail2 = "\n".join((proc2.stdout + "\n" + proc2.stderr).splitlines()[-6:])
print("---- rerun with --actions (tail) ----")
print(tail2)
print("-------------------------------------")
check("rerun exit code 0", proc2.returncode == 0, f"exit={proc2.returncode}")
accepted2 = pd.read_csv(accepted_path)
print(f"accepted particles (after 1 force_reject): {len(accepted2)}")
check(
    "accepted N dropped by exactly 1",
    len(accepted2) == len(accepted) - 1,
    f"{len(accepted)} -> {len(accepted2)}",
)
target = accepted2[
    (accepted2["image_key"] == str(top["image_key"]))
    & (abs(accepted2["centroid_y_px"] - float(top["centroid_y_px"])) < 1e-6)
    & (abs(accepted2["centroid_x_px"] - float(top["centroid_x_px"])) < 1e-6)
]
check("rejected object absent from accepted table", len(target) == 0)

print()
if failures:
    print(f"E2E FAILED: {failures}")
    sys.exit(1)
print("E2E PASSED")
