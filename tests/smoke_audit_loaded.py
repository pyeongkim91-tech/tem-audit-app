#!/usr/bin/env python3
"""Offscreen GUI test with a REAL run loaded (tests/fixture_out from the e2e):

* Results tab shows the fixture run (QC overlays) — screenshot.
* Audit tab loads review cards with BMP crops — screenshot.
* AI flow with a MockAIClient injected (no network): auto-apply on,
  first verdict force_reject / rest keep; verify per-card decisions and
  the saved review_actions.csv contents (exact header, single row).

Run:  QT_QPA_PLATFORM=offscreen .venv/bin/python tests/smoke_audit_loaded.py
(The fixture_out directory is copied to /tmp first so the e2e output,
 including its ledger, is left untouched.)
"""
import os
import shutil
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtWidgets import QApplication, QMessageBox

# Headless: modal dialogs would block forever; record-and-dismiss instead.
QMessageBox.information = staticmethod(lambda *a, **k: None)
QMessageBox.warning = staticmethod(lambda *a, **k: None)
QMessageBox.critical = staticmethod(lambda *a, **k: None)

from audit_app import ai_audit
from audit_app.main_window import MainWindow

SRC = Path(__file__).resolve().parent / "fixture_out"
WORK = Path("/tmp/gui_audit_out")
SHOTS = Path(__file__).resolve().parent / "screenshots"
failures = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
    if not ok:
        failures.append(name)


if not (SRC / "01_OBJECT_AUDIT").exists():
    print("fixture_out missing — run tests/run_e2e.py first")
    sys.exit(2)
if WORK.exists():
    shutil.rmtree(WORK)
shutil.copytree(SRC, WORK)

app = QApplication(sys.argv)
window = MainWindow()
window.resize(1340, 860)
window.show()

# ---- results tab with the run loaded --------------------------------------
window.results_view.set_out_dir(str(WORK))
window.nav.setCurrentRow(2)
app.processEvents()
check("results gallery has items", window.results_view.qc_gallery.list.count() == 4,
      f"{window.results_view.qc_gallery.list.count()}")
window.grab().save(str(SHOTS / "tab_2_results_loaded.png"))
print("saved tab_2_results_loaded.png")

# ---- audit tab with cards --------------------------------------------------
av = window.audit_view
av.set_out_dir(str(WORK))
window.nav.setCurrentRow(3)
app.processEvents()
print(f"audit items loaded: {len(av._items)}")
check("audit cards loaded", len(av._items) >= 10, f"{len(av._items)}")
displayed = [av._items[i] for i in av._displayed_indices]
check("cards rendered == displayed",
      len(av._cards) == len(displayed) == 60,
      f"cards={len(av._cards)} displayed={len(displayed)}")
cropped = sum(1 for it in displayed if it.crop_path and Path(it.crop_path).exists())
print(f"crops on disk: {cropped}/{len(displayed)}")
check("all displayed crops generated", cropped == len(displayed))
window.grab().save(str(SHOTS / "tab_3_audit_loaded.png"))
print("saved tab_3_audit_loaded.png")

# ---- AI flow via injected mock client --------------------------------------
mock = ai_audit.MockAIClient(
    [
        '{"decision": "force_reject", "reason": "two bright cores with neck"}',
        '{"decision": "keep", "reason": "single uniform core"}',
    ]
)
av._current_client = lambda: (mock, "ai-api")  # bypass API key / network
av.api_radio.setChecked(True)
av.auto_apply_check.setChecked(True)
av._start_ai_audit()
worker = av._worker
check("AI worker started", worker is not None)
if worker is not None:
    worker.wait(20000)
app.processEvents()
decisions = [it.decision for it in displayed]
check("all displayed cards decided by AI", all(d is not None for d in decisions),
      f"undecided: {decisions.count(None)}")
check("exactly one force_reject", decisions.count("force_reject") == 1,
      f"{decisions.count('force_reject')}")
check("mock saw every displayed card", len(mock.calls) == len(displayed),
      f"{len(mock.calls)} vs {len(displayed)}")
print("progress:", av.progress_label.text())

# ---- save ledger ------------------------------------------------------------
av._save_actions()
ledger = WORK / "01_OBJECT_AUDIT" / "review_actions.csv"
lines = ledger.read_text(encoding="utf-8").strip().splitlines()
check("ledger header exact",
      lines[0] == "action,image_key,y,x,reason,review_actor")
check("ledger has the one force_reject row", len(lines) == 2, f"{len(lines)} lines")
if len(lines) == 2:
    print("ledger row:", lines[1])
    check("ledger actor is gui-ai-api", lines[1].endswith("gui-ai-api"))

print()
if failures:
    print(f"GUI LOADED SMOKE FAILED: {failures}")
    sys.exit(1)
print("GUI LOADED SMOKE PASSED")
