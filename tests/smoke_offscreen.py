#!/usr/bin/env python3
"""Offscreen smoke test: build the main window, screenshot every tab.

Run:  QT_QPA_PLATFORM=offscreen .venv/bin/python tests/smoke_offscreen.py
Screenshots land in tests/screenshots/tab_<i>_<name>.png.
Also exercises: config template load, run-panel default-out fill,
results view pointed at an empty dir, audit view with no run loaded.
"""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtWidgets import QApplication

from audit_app.main_window import MainWindow

OUT = Path(__file__).resolve().parent / "screenshots"
OUT.mkdir(parents=True, exist_ok=True)

app = QApplication(sys.argv)
window = MainWindow()
window.resize(1340, 860)
window.show()
app.processEvents()

names = ["config", "run", "results", "audit"]
for i, name in enumerate(names):
    window.nav.setCurrentRow(i)
    app.processEvents()
    pixmap = window.grab()
    target = OUT / f"tab_{i}_{name}.png"
    pixmap.save(str(target))
    print(f"tab {i} ({name}): {target.name} {pixmap.width()}x{pixmap.height()} "
          f"null={pixmap.isNull()}")

# Exercise a few non-visual paths while the window exists.
window.run_panel.dataset_edit.setText("/tmp/some_dataset")
window.run_panel._fill_default_out()
print("default out:", window.run_panel.out_edit.text())
window.results_view.set_out_dir("/tmp")
window.audit_view.load_run("/tmp")
print("audit items (empty dir):", len(window.audit_view._items))
cfg = window.config_editor.to_config()
print("template config conditions:", [c["code"] for c in cfg["conditions"]])
print("SMOKE OK")
