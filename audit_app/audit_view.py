"""Stage-4 audit screen.

Builds review cards for the riskiest ACCEPTED objects of a finished run
(from ``01_OBJECT_AUDIT/risk_atlas/accepted_object_risk_ranking.csv``, the
same ranking the analyzer's risk atlases use) and lets the user decide
keep / force_reject per object:

* 수동 — per-card buttons + reason field.
* AI 자동감사 (API) — OpenAI / Anthropic vision call per object; the
  verdict arrives as a SUGGESTION, applied automatically only when the
  "제안 자동 적용" toggle is on, otherwise confirmed per card.
* AI 자동감사 (CLI 계정) — same flow through a locally installed
  ``claude`` / ``codex`` CLI (the user's own logged-in account).

Crops: taken from the source BMP field (path from the run manifest) around
the object centroid, with a center crosshair and an ECD circle — the same
88-px-class window the analyzer's own risk atlases use. If the BMP is not
reachable, the crop falls back to the run's QC overlay (mirroring the
analyzer's atlas code).

Saving writes ONLY the force_reject decisions to
``<out>/01_OBJECT_AUDIT/review_actions.csv`` in the analyzer's exact
schema (see actions_io). Re-running the analyzer with ``--actions`` then
applies them; raw data and masks are never touched.
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image, ImageDraw
from PySide6.QtCore import QStandardPaths, QThread, Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from . import actions_io, ai_audit
from .i18n import TrMixin, TranslatedText

CROP_HALF_PX = 52  # half-window in data pixels (~ the analyzer's 88 px atlas crop)
CROP_DISPLAY_PX = 312


class ReviewItem:
    """One accepted object under audit, plus the user's/AI's decision."""

    def __init__(self, row: dict):
        self.image_key = str(row["image_key"])
        self.condition = str(row.get("condition", ""))
        self.label_id = int(row.get("candidate_mask_label", 0))
        self.y = float(row["centroid_y_px"])
        self.x = float(row["centroid_x_px"])
        self.ecd = float(row.get("equivalent_diameter_nm", float("nan")))
        self.ar = float(row.get("feret_aspect_ratio", float("nan")))
        self.solidity = float(row.get("solidity", float("nan")))
        self.circularity = float(row.get("circularity", float("nan")))
        self.risk_score = float(row.get("risk_score", 0) or 0)
        self.decision: str | None = None  # None | "keep" | "force_reject"
        self.reason = ""
        self.source = ""  # manual | ai-api | ai-cli | previous
        self.suggestion: dict | None = None
        self.crop_path: Path | None = None

    def metrics(self, condition_median: float | None = None) -> dict:
        return {
            "image_key": self.image_key,
            "condition": self.condition,
            "equivalent_diameter_nm": self.ecd,
            "feret_aspect_ratio": self.ar,
            "solidity": self.solidity,
            "circularity": self.circularity,
            "condition_median_ecd_nm": condition_median,
        }


def _truthy(series: pd.Series) -> pd.Series:
    return series.astype(str).str.lower().isin(["true", "1", "1.0"])


# ---------------------------------------------------------------------------
# Review card widget
# ---------------------------------------------------------------------------


class ReviewCard(TrMixin, QWidget):
    changed = Signal()

    def __init__(self, item: ReviewItem, pixmap: QPixmap | None, parent=None):
        super().__init__(parent)
        self.item = item
        layout = QHBoxLayout(self)
        self.image_label = QLabel()
        self.image_label.setFixedSize(200, 200)
        self.image_label.setAlignment(Qt.AlignCenter)
        if pixmap is not None and not pixmap.isNull():
            self.image_label.setPixmap(
                pixmap.scaled(200, 200, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            )
        else:
            self.image_label.setText(self.trt("No crop"))
        layout.addWidget(self.image_label)

        right = QVBoxLayout()
        # rich-text title: the bold markup is the template's; the
        # data arguments are HTML-escaped before substitution
        # (recorded rich-text exception, I18N_NOTES)
        import html as _html

        title = QLabel(
            self.trt("<b>%1</b> · %2 · label %3",
                     _html.escape(item.image_key),
                     _html.escape(item.condition), item.label_id)
        )
        right.addWidget(title)
        metrics = QLabel(
            self.trt("ECD %1 nm · AR %2 · solidity %3 · circularity %4 · risk %5 · centroid (y=%6, x=%7)",
                     f"{item.ecd:.2f}", f"{item.ar:.2f}", f"{item.solidity:.3f}",
                     f"{item.circularity:.3f}", f"{item.risk_score:.0f}",
                     f"{item.y:.0f}", f"{item.x:.0f}")
        )
        metrics.setWordWrap(True)
        right.addWidget(metrics)

        self.suggestion_label = QLabel("")
        self.suggestion_label.setTextFormat(Qt.TextFormat.PlainText)
        self.suggestion_label.setWordWrap(True)
        self.suggestion_label.setStyleSheet("color: #1a5fb4;")
        right.addWidget(self.suggestion_label)
        sugg_row = QHBoxLayout()
        self.apply_sugg_btn = QPushButton(self.trt("Apply AI suggestion"))
        self.apply_sugg_btn.clicked.connect(self._apply_suggestion)
        self.dismiss_sugg_btn = QPushButton(self.trt("Dismiss suggestion"))
        self.dismiss_sugg_btn.clicked.connect(self._dismiss_suggestion)
        sugg_row.addWidget(self.apply_sugg_btn)
        sugg_row.addWidget(self.dismiss_sugg_btn)
        sugg_row.addStretch(1)
        right.addLayout(sugg_row)

        self.reason_edit = QLineEdit(item.reason)
        self.reason_edit.setPlaceholderText(
            self.trt("Reason (e.g. two bright cores with neck — merged doublet)")
        )
        self.reason_edit.textChanged.connect(self._reason_changed)
        right.addWidget(self.reason_edit)

        btn_row = QHBoxLayout()
        self.keep_btn = QPushButton(self.trt("Keep"))
        self.keep_btn.setCheckable(True)
        self.keep_btn.clicked.connect(lambda: self._set_decision("keep", "manual"))
        self.reject_btn = QPushButton(self.trt("force_reject"))
        self.reject_btn.setCheckable(True)
        self.reject_btn.clicked.connect(
            lambda: self._set_decision("force_reject", "manual")
        )
        btn_row.addWidget(self.keep_btn)
        btn_row.addWidget(self.reject_btn)
        self.state_label = QLabel("")
        self.state_label.setTextFormat(Qt.TextFormat.PlainText)
        btn_row.addWidget(self.state_label)
        btn_row.addStretch(1)
        right.addLayout(btn_row)
        right.addStretch(1)
        layout.addLayout(right, 1)
        self.refresh()

    # ------------------------------------------------------------------

    def _reason_changed(self, text: str) -> None:
        self.item.reason = text

    def _set_decision(self, decision: str, source: str) -> None:
        if self.item.decision == decision:  # toggle off
            self.item.decision = None
            self.item.source = ""
        else:
            self.item.decision = decision
            self.item.source = source
        self.refresh()
        self.changed.emit()

    def _apply_suggestion(self) -> None:
        if not self.item.suggestion:
            return
        self.item.decision = self.item.suggestion["decision"]
        self.item.source = self.item.suggestion.get("source", "ai-api")
        if self.item.suggestion.get("reason"):
            self.item.reason = self.item.suggestion["reason"]
            self.reason_edit.setText(self.item.reason)
        self.item.suggestion = None
        self.refresh()
        self.changed.emit()

    def _dismiss_suggestion(self) -> None:
        self.item.suggestion = None
        self.refresh()

    def set_suggestion(self, verdict: dict, source: str) -> None:
        self.item.suggestion = {**verdict, "source": source}
        self.refresh()

    def apply_ai_verdict(self, verdict: dict, source: str) -> None:
        self.item.decision = verdict["decision"]
        self.item.source = source
        if verdict.get("reason"):
            self.item.reason = verdict["reason"]
            self.reason_edit.setText(self.item.reason)
        self.item.suggestion = None
        self.refresh()
        self.changed.emit()

    def refresh(self) -> None:
        item = self.item
        self.keep_btn.setChecked(item.decision == "keep")
        self.reject_btn.setChecked(item.decision == "force_reject")
        self.keep_btn.setStyleSheet(
            "background-color: #2e7d32; color: white;" if item.decision == "keep" else ""
        )
        self.reject_btn.setStyleSheet(
            "background-color: #b03030; color: white;"
            if item.decision == "force_reject"
            else ""
        )
        if item.decision:
            src = {
                "manual": self.trt("manual"),
                "ai-api": self.trt("AI (API)"),
                "ai-cli": self.trt("AI (CLI)"),
                "previous": self.trt("previous ledger"),
            }.get(item.source, item.source)
            self.state_label.setText(
                self.trt("Decision: %1 (%2)", item.decision, src))
        else:
            self.state_label.setText(self.trt("Undecided"))
        if item.suggestion:
            sugg = item.suggestion
            self.suggestion_label.setText(
                self.trt("AI suggestion: %1 — %2",
                         sugg['decision'], sugg.get('reason', ''))
            )
            self.apply_sugg_btn.setVisible(True)
            self.dismiss_sugg_btn.setVisible(True)
        else:
            self.suggestion_label.setText("")
            self.apply_sugg_btn.setVisible(False)
            self.dismiss_sugg_btn.setVisible(False)


# ---------------------------------------------------------------------------
# AI worker thread
# ---------------------------------------------------------------------------


class _AIWorker(QThread):
    progress = Signal(int, int, str)
    verdict_ready = Signal(int, dict)
    item_failed = Signal(int, str)
    completed = Signal()

    def __init__(self, client, jobs: list[dict], parent=None):
        super().__init__(parent)
        self._client = client
        self._jobs = jobs  # [{index, image_path, metrics}]
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def run(self) -> None:
        total = len(self._jobs)
        for i, job in enumerate(self._jobs):
            if self._cancelled:
                break
            self.progress.emit(i, total, str(job["metrics"].get("image_key", "")))
            try:
                verdict = self._client.audit(job["image_path"], job["metrics"])
            except Exception as exc:  # per-object failure: report, continue
                self.item_failed.emit(job["index"], str(exc))
                continue
            self.verdict_ready.emit(job["index"], verdict)
        self.completed.emit()


# ---------------------------------------------------------------------------
# Audit view
# ---------------------------------------------------------------------------


class AuditView(TrMixin, QWidget):
    """Stage-4 audit: review cards + manual / AI modes + ledger saving."""

    actions_saved = Signal(str)  # path of the written review_actions.csv
    rerun_requested = Signal(str)  # actions path; main window switches to 실행 tab

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._out_dir: Path | None = None
        self._items: list[ReviewItem] = []
        self._cards: dict[int, ReviewCard] = {}
        self._manifest: dict[str, dict] = {}
        self._data_height = 512
        self._condition_medians: dict[str, float] = {}
        self._worker: _AIWorker | None = None
        self._displayed_indices: list[int] = []
        cache_base = QStandardPaths.writableLocation(QStandardPaths.CacheLocation)
        # Fallback for environments where Qt reports no cache location:
        # the OS temp dir works on Windows, macOS and Linux alike.
        cache_root = Path(cache_base) if cache_base else Path(tempfile.gettempdir())
        self._cache_dir = cache_root / "tem-object-audit" / "crops"
        self._cache_dir.mkdir(parents=True, exist_ok=True)
        self._settings = ai_audit.load_settings()
        self._build_ui()
        self._refresh_cli_status()

    # ------------------------------------------------------------------ UI

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)

        header = QHBoxLayout()
        header.addWidget(QLabel(self.trt("Run output folder:")))
        self.out_edit = QLineEdit()
        self.out_edit.setPlaceholderText(self.trt("The --out folder of an analysis run"))
        header.addWidget(self.out_edit, 1)
        browse = QPushButton(self.trt("Browse..."))
        browse.clicked.connect(self._browse_out)
        header.addWidget(browse)
        load_btn = QPushButton(self.trt("Load"))
        load_btn.clicked.connect(lambda: self.load_run(self.out_edit.text().strip()))
        header.addWidget(load_btn)
        layout.addLayout(header)

        filter_row = QHBoxLayout()
        filter_row.addWidget(QLabel(self.trt("Show (by risk):")))
        self.limit_spin = QSpinBox()
        self.limit_spin.setRange(1, 2000)
        self.limit_spin.setValue(60)
        self.limit_spin.valueChanged.connect(self._rebuild_cards)
        filter_row.addWidget(self.limit_spin)
        filter_row.addWidget(QLabel(self.trt("Condition:")))
        self.condition_combo = QComboBox()
        self.condition_combo.addItem(self.trt("All"), "")
        self.condition_combo.currentTextChanged.connect(self._rebuild_cards)
        filter_row.addWidget(self.condition_combo)
        self.load_info = QLabel(self.trt("Load a run output folder."))
        self.load_info.setTextFormat(Qt.TextFormat.PlainText)
        filter_row.addWidget(self.load_info, 1)
        layout.addLayout(filter_row)

        # --- mode group ------------------------------------------------
        mode_group = QGroupBox(self.trt("Audit mode (Stage-4)"))
        mode_layout = QVBoxLayout(mode_group)
        radio_row = QHBoxLayout()
        self.manual_radio = QRadioButton(self.trt("Manual"))
        self.api_radio = QRadioButton(self.trt("AI audit (API)"))
        self.cli_radio = QRadioButton(self.trt("AI audit (CLI account)"))
        self.manual_radio.setChecked(True)
        for radio in (self.manual_radio, self.api_radio, self.cli_radio):
            radio.toggled.connect(self._mode_changed)
            radio_row.addWidget(radio)
        radio_row.addStretch(1)
        self.auto_apply_check = QCheckBox(self.trt("Auto-apply suggestions (off = confirm per card)"))
        self.auto_apply_check.setChecked(bool(self._settings.get("auto_apply")))
        self.auto_apply_check.toggled.connect(self._save_settings)
        radio_row.addWidget(self.auto_apply_check)
        mode_layout.addLayout(radio_row)

        # API panel
        self.api_panel = QGroupBox(self.trt("AI settings — API"))
        api_layout = QVBoxLayout(self.api_panel)
        api_row = QHBoxLayout()
        api_row.addWidget(QLabel("provider:"))
        self.provider_combo = QComboBox()
        self.provider_combo.addItems(["openai", "anthropic"])
        self.provider_combo.setCurrentText(self._settings.get("provider", "openai"))
        self.provider_combo.currentTextChanged.connect(self._save_settings)
        api_row.addWidget(self.provider_combo)
        api_row.addWidget(QLabel("model:"))
        self.model_edit = QLineEdit(self._settings.get("model", ""))
        self.model_edit.setPlaceholderText(self.trt("e.g. gpt-4o / claude-sonnet-4-5"))
        self.model_edit.editingFinished.connect(self._save_settings)
        api_row.addWidget(self.model_edit, 1)
        api_layout.addLayout(api_row)
        key_row = QHBoxLayout()
        key_row.addWidget(QLabel("API key:"))
        self.api_key_edit = QLineEdit(self._settings.get("api_key", ""))
        self.api_key_edit.setEchoMode(QLineEdit.Password)
        self.api_key_edit.editingFinished.connect(self._save_settings)
        key_row.addWidget(self.api_key_edit, 1)
        api_layout.addLayout(key_row)
        api_layout.addWidget(
            QLabel(
                self.trt("The API key is stored only in this PC's per-user app data folder (the settings file) — local only. It is sent only to the selected provider's API.")
            )
        )
        mode_layout.addWidget(self.api_panel)

        # CLI panel
        self.cli_panel = QGroupBox(self.trt("AI settings — local CLI (uses your signed-in account)"))
        cli_layout = QVBoxLayout(self.cli_panel)
        cli_row = QHBoxLayout()
        cli_row.addWidget(QLabel("CLI:"))
        self.cli_combo = QComboBox()
        self.cli_combo.currentTextChanged.connect(self._save_settings)
        cli_row.addWidget(self.cli_combo)
        self.cli_status = QLabel("")
        self.cli_status.setTextFormat(Qt.TextFormat.PlainText)
        cli_row.addWidget(self.cli_status, 1)
        detect_btn = QPushButton(self.trt("Re-detect CLI"))
        detect_btn.clicked.connect(self._refresh_cli_status)
        cli_row.addWidget(detect_btn)
        cli_layout.addLayout(cli_row)
        cli_layout.addWidget(
            QLabel(
                self.trt("Audits run through the locally installed, signed-in claude / codex CLI. No API key is needed; CLI usage and billing follow that account.")
            )
        )
        mode_layout.addWidget(self.cli_panel)

        run_row = QHBoxLayout()
        self.ai_run_btn = QPushButton(self.trt("Run AI audit (undecided cards)"))
        self.ai_run_btn.clicked.connect(self._start_ai_audit)
        run_row.addWidget(self.ai_run_btn)
        self.ai_cancel_btn = QPushButton(self.trt("Stop"))
        self.ai_cancel_btn.setEnabled(False)
        self.ai_cancel_btn.clicked.connect(self._cancel_ai_audit)
        run_row.addWidget(self.ai_cancel_btn)
        self.ai_progress = QProgressBar()
        self.ai_progress.setVisible(False)
        run_row.addWidget(self.ai_progress, 1)
        self.ai_status = QLabel("")
        self.ai_status.setTextFormat(Qt.TextFormat.PlainText)
        run_row.addWidget(self.ai_status)
        mode_layout.addLayout(run_row)
        layout.addWidget(mode_group)

        # --- cards ------------------------------------------------------
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.cards_host = QWidget()
        self.cards_layout = QVBoxLayout(self.cards_host)
        self.cards_layout.addStretch(1)
        self.scroll.setWidget(self.cards_host)
        layout.addWidget(self.scroll, 1)

        # --- footer ------------------------------------------------------
        footer = QHBoxLayout()
        self.progress_label = QLabel(self.trt("Reviewed %1 / %2 · force_reject %3", 0, 0, 0))
        footer.addWidget(self.progress_label, 1)
        rerun_btn = QPushButton(self.trt("Save and re-run with audit actions (Run tab)"))
        rerun_btn.clicked.connect(self._save_and_rerun)
        footer.addWidget(rerun_btn)
        save_btn = QPushButton(self.trt("Save review_actions.csv"))
        save_btn.clicked.connect(self._save_actions)
        footer.addWidget(save_btn)
        layout.addLayout(footer)
        self._mode_changed()

    # ------------------------------------------------------------- settings

    def _save_settings(self) -> None:
        self._settings.update(
            {
                "provider": self.provider_combo.currentText(),
                "api_key": self.api_key_edit.text().strip(),
                "model": self.model_edit.text().strip(),
                "cli_choice": self.cli_combo.currentText() or "claude",
                "auto_apply": self.auto_apply_check.isChecked(),
            }
        )
        try:
            ai_audit.save_settings(self._settings)
        except OSError:
            pass  # settings persistence must never break the audit itself

    def _refresh_cli_status(self) -> None:
        found = ai_audit.available_clis()
        self.cli_combo.blockSignals(True)
        self.cli_combo.clear()
        for kind, path in found.items():
            if path:
                self.cli_combo.addItem(kind)
        preferred = self._settings.get("cli_choice", "claude")
        if preferred in [self.cli_combo.itemText(i) for i in range(self.cli_combo.count())]:
            self.cli_combo.setCurrentText(preferred)
        self.cli_combo.blockSignals(False)
        if self.cli_combo.count():
            details = ", ".join(
                f"{k}: {v}" for k, v in found.items() if v
            )
            self.cli_status.setText(self.trt("Found — %1", details))
            self.cli_radio.setEnabled(True)
        else:
            self.cli_status.setText(
                self.trt("No claude / codex CLI found on PATH. Install and sign in to a CLI, then press 'Re-detect CLI'.")
            )
            self.cli_radio.setEnabled(False)
            if self.cli_radio.isChecked():
                self.manual_radio.setChecked(True)

    def _mode_changed(self) -> None:
        self.api_panel.setVisible(self.api_radio.isChecked())
        self.cli_panel.setVisible(self.cli_radio.isChecked())
        ai_mode = self.api_radio.isChecked() or self.cli_radio.isChecked()
        self.ai_run_btn.setEnabled(ai_mode and self._worker is None)

    # -------------------------------------------------------------- loading

    def _browse_out(self) -> None:
        path = QFileDialog.getExistingDirectory(self, self.trt("Select run output folder"))
        if path:
            self.out_edit.setText(path)
            self.load_run(path)

    def set_out_dir(self, path: str | Path) -> None:
        self.out_edit.setText(str(path))
        self.load_run(path)

    def load_run(self, out_dir: str | Path) -> None:
        out_dir = Path(out_dir) if str(out_dir) else None
        self._items = []
        self._cards = {}
        if out_dir is None or not out_dir.is_dir():
            self.load_info.setText(self.trt("Folder not found. Specify an analysis run output folder."))
            self._rebuild_cards()
            return
        self._out_dir = out_dir

        risk_csv = out_dir / "01_OBJECT_AUDIT" / "risk_atlas" / "accepted_object_risk_ranking.csv"
        fallback_csv = out_dir / "02_RESULTS" / "tables" / "accepted_particles_primary.csv"
        plain_csv = out_dir / "02_RESULTS" / "tables" / "accepted_particles.csv"
        source = next((p for p in (risk_csv, fallback_csv, plain_csv) if p.exists()), None)
        if source is None:
            self.load_info.setText(
                self.trt("No accepted-object table found (risk ranking / accepted_particles).")
            )
            self._rebuild_cards()
            return
        try:
            df = pd.read_csv(source, encoding="utf-8")
        except Exception as exc:
            self.load_info.setText(self.trt("Table read failed: %1", exc))
            self._rebuild_cards()
            return
        if "accepted" in df.columns:
            df = df.loc[_truthy(df["accepted"])]
        if "analysis_included" in df.columns:
            df = df.loc[_truthy(df["analysis_included"])]
        if df.empty:
            self.load_info.setText(self.trt("No accepted objects."))
            self._rebuild_cards()
            return
        if "risk_score" not in df.columns:
            df["risk_score"] = 0
        df = df.sort_values(
            ["risk_score", "feret_aspect_ratio", "solidity", "equivalent_diameter_nm"],
            ascending=[False, False, True, False],
        )
        self._condition_medians = (
            df.groupby("condition")["equivalent_diameter_nm"].median().to_dict()
        )
        self._items = [ReviewItem(row) for _, row in df.iterrows()]

        params_path = out_dir / "00_CONFIG_AND_MANIFEST" / "run_parameters.json"
        if params_path.exists():
            try:
                params = json.loads(params_path.read_text(encoding="utf-8-sig"))
                self._data_height = int(params.get("raw_data_height_px", 512))
            except (OSError, json.JSONDecodeError, TypeError, ValueError):
                pass
        manifest_path = out_dir / "00_CONFIG_AND_MANIFEST" / "image_manifest.csv"
        self._manifest = {}
        if manifest_path.exists():
            try:
                manifest = pd.read_csv(manifest_path, encoding="utf-8")
                for _, mrow in manifest.iterrows():
                    self._manifest[str(mrow["image_key"])] = {
                        "bmp_path": str(mrow.get("bmp_path", "")),
                        "pixel_size_nm": float(mrow.get("pixel_size_nm", 0.0) or 0.0),
                    }
            except Exception:
                self._manifest = {}

        applied = self._apply_existing_actions(out_dir)
        conditions = sorted({item.condition for item in self._items})
        self.condition_combo.blockSignals(True)
        self.condition_combo.clear()
        self.condition_combo.addItem(self.trt("All"), "")
        for cond in conditions:
            self.condition_combo.addItem(cond, cond)
        self.condition_combo.blockSignals(False)
        if applied:
            self.load_info.setText(
                self.trt("%1: %2 accepted objects loaded · %3 existing ledger force_reject decisions applied",
                         source.name, len(self._items), applied)
            )
        else:
            self.load_info.setText(
                self.trt("%1: %2 accepted objects loaded", source.name, len(self._items))
            )
        self._rebuild_cards()
        self._update_progress()

    def _apply_existing_actions(self, out_dir: Path) -> int:
        actions_path = out_dir / "01_OBJECT_AUDIT" / "review_actions.csv"
        try:
            frame = actions_io.read_actions(actions_path)
        except Exception:
            return 0
        applied = 0
        for _, row in frame.iterrows():
            if str(row.get("action", "")).strip().lower() != "force_reject":
                continue
            key = str(row.get("image_key", ""))
            try:
                y, x = float(row.get("y", 0)), float(row.get("x", 0))
            except (TypeError, ValueError):
                continue
            best, best_dist = None, 1e18
            for item in self._items:
                if item.image_key != key:
                    continue
                dist = (item.y - y) ** 2 + (item.x - x) ** 2
                if dist < best_dist:
                    best, best_dist = item, dist
            if best is not None and best_dist <= 12**2:
                best.decision = "force_reject"
                best.source = "previous"
                best.reason = str(row.get("reason", "") or "")
                applied += 1
        return applied

    # ---------------------------------------------------------------- cards

    def _rebuild_cards(self) -> None:
        while self.cards_layout.count() > 1:
            child = self.cards_layout.takeAt(0)
            widget = child.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        self._cards = {}
        condition = self.condition_combo.currentData() or ""
        limit = self.limit_spin.value()
        indices = []
        for idx, item in enumerate(self._items):
            if condition and item.condition != condition:
                continue
            indices.append(idx)
            if len(indices) >= limit:
                break
        self._displayed_indices = indices
        for idx in indices:
            item = self._items[idx]
            card = ReviewCard(item, self._pixmap_for(item))
            card.changed.connect(self._update_progress)
            self._cards[idx] = card
            self.cards_layout.insertWidget(self.cards_layout.count() - 1, card)
        self._update_progress()

    def _pixmap_for(self, item: ReviewItem) -> QPixmap | None:
        path = self._crop_for(item)
        if path is None:
            return None
        return QPixmap(str(path))

    def _crop_for(self, item: ReviewItem) -> Path | None:
        if item.crop_path is not None and item.crop_path.exists():
            return item.crop_path
        cache_name = (
            f"{item.image_key}_L{item.label_id}_"
            f"{int(round(item.y))}_{int(round(item.x))}.png"
        )
        cache_path = self._cache_dir / cache_name
        if cache_path.exists():
            item.crop_path = cache_path
            return cache_path
        image = self._make_crop_image(item)
        if image is None:
            return None
        image.save(cache_path)
        item.crop_path = cache_path
        return cache_path

    def _make_crop_image(self, item: ReviewItem) -> Image.Image | None:
        """Crop around the centroid: source BMP first, QC overlay fallback."""
        info = self._manifest.get(item.image_key, {})
        bmp_path = info.get("bmp_path", "")
        pixel_nm = info.get("pixel_size_nm", 0.0)
        if bmp_path and Path(bmp_path).exists():
            try:
                field = np.asarray(Image.open(bmp_path).convert("L"))
                padded = np.pad(field, CROP_HALF_PX, mode="edge")
                cy = int(round(item.y)) + CROP_HALF_PX
                cx = int(round(item.x)) + CROP_HALF_PX
                crop = padded[
                    cy - CROP_HALF_PX : cy + CROP_HALF_PX,
                    cx - CROP_HALF_PX : cx + CROP_HALF_PX,
                ]
                image = Image.fromarray(crop).convert("RGB")
                draw = ImageDraw.Draw(image)
                center = CROP_HALF_PX
                draw.line(
                    (center - 8, center, center + 8, center), fill="#FFD400", width=2
                )
                draw.line(
                    (center, center - 8, center, center + 8), fill="#FFD400", width=2
                )
                if pixel_nm > 0 and np.isfinite(item.ecd):
                    r = max(4.0, (item.ecd / 2.0) / pixel_nm)
                    draw.ellipse(
                        (center - r, center - r, center + r, center + r),
                        outline="#FF4040",
                        width=2,
                    )
                return image.resize(
                    (CROP_DISPLAY_PX, CROP_DISPLAY_PX), Image.Resampling.NEAREST
                )
            except Exception:
                pass  # fall through to the QC overlay crop
        if self._out_dir is not None:
            overlay_path = (
                self._out_dir
                / "01_OBJECT_AUDIT"
                / "qc_overlays"
                / f"{item.image_key}__QC.png"
            )
            if overlay_path.exists():
                try:
                    overlay = Image.open(overlay_path).convert("RGB")
                    scale = overlay.width / max(self._data_height, 1)
                    cx = int(round(item.x * scale))
                    cy = int(round(item.y * scale))
                    half = max(10, int(round(CROP_HALF_PX * scale)))
                    crop = overlay.crop((cx - half, cy - half, cx + half, cy + half))
                    draw = ImageDraw.Draw(crop)
                    c = half
                    draw.line((c - 8, c, c + 8, c), fill="#FFD400", width=2)
                    draw.line((c, c - 8, c, c + 8), fill="#FFD400", width=2)
                    return crop.resize(
                        (CROP_DISPLAY_PX, CROP_DISPLAY_PX), Image.Resampling.NEAREST
                    )
                except Exception:
                    return None
        return None

    # ------------------------------------------------------------------- AI

    def _current_client(self):
        """Build the AI client for the selected mode; raises ValueError."""
        if self.api_radio.isChecked():
            provider = self.provider_combo.currentText()
            key = self.api_key_edit.text().strip()
            model = self.model_edit.text().strip()
            if provider == "openai":
                return ai_audit.OpenAIClient(key, model or "gpt-4o"), "ai-api"
            return ai_audit.AnthropicClient(key, model or "claude-sonnet-4-5"), "ai-api"
        if self.cli_radio.isChecked():
            kind = self.cli_combo.currentText()
            if not kind:
                raise ValueError("no_cli")
            return ai_audit.CLIClient(kind), "ai-cli"
        raise ValueError("no_mode")

    def _start_ai_audit(self) -> None:
        if self._worker is not None:
            return
        try:
            client, source = self._current_client()
        except ValueError as exc:
            body = {
                "no_cli": self.trt("No usable CLI is available."),
                "no_mode": self.trt("No AI audit mode is selected."),
            }.get(str(exc), self.trt("No AI audit mode is selected."))
            self.warn_box(self.trt("AI audit"), body)
            return
        self._save_settings()
        jobs = []
        for idx in self._displayed_indices:
            item = self._items[idx]
            if item.decision is not None:
                continue  # decided cards are not re-audited
            crop = self._crop_for(item)
            if crop is None:
                continue
            jobs.append(
                {
                    "index": idx,
                    "image_path": str(crop),
                    "metrics": item.metrics(self._condition_medians.get(item.condition)),
                }
            )
        if not jobs:
            self.info_box(
                self.trt("AI audit"),
                self.trt("No undecided cards to audit (within the displayed range)."))
            return
        self._ai_source = source
        self._worker = _AIWorker(client, jobs, self)
        self._worker.progress.connect(self._on_ai_progress)
        self._worker.verdict_ready.connect(self._on_ai_verdict)
        self._worker.item_failed.connect(self._on_ai_failed)
        self._worker.completed.connect(self._on_ai_completed)
        self.ai_progress.setVisible(True)
        self.ai_progress.setRange(0, len(jobs))
        self.ai_progress.setValue(0)
        self.ai_status.setText(self.trt("AI audit running... %1/%2", 0, len(jobs)))
        self.ai_run_btn.setEnabled(False)
        self.ai_cancel_btn.setEnabled(True)
        self._worker.start()

    def _cancel_ai_audit(self) -> None:
        if self._worker is not None:
            self._worker.cancel()
            self.ai_status.setText(self.trt("Stop requested — finishing the current object only."))

    def _on_ai_progress(self, done: int, total: int, key: str) -> None:
        self.ai_progress.setValue(done)
        self.ai_status.setText(self.trt("AI audit running... %1/%2 (%3)", done, total, key))

    def _on_ai_verdict(self, index: int, verdict: dict) -> None:
        self.ai_progress.setValue(self.ai_progress.value() + 1)
        card = self._cards.get(index)
        item = self._items[index]
        if self.auto_apply_check.isChecked():
            item.decision = verdict["decision"]
            item.source = self._ai_source
            if verdict.get("reason"):
                item.reason = verdict["reason"]
            item.suggestion = None
        else:
            item.suggestion = {**verdict, "source": self._ai_source}
        if card is not None:
            card.refresh()
        self._update_progress()

    def _on_ai_failed(self, index: int, error: str) -> None:
        item = self._items[index]
        self.ai_status.setText(self.trt("%1: AI failed — %2", item.image_key, error[:120]))

    def _on_ai_completed(self) -> None:
        self.ai_progress.setVisible(False)
        self.ai_cancel_btn.setEnabled(False)
        self._worker = None
        self._mode_changed()
        self.ai_status.setText(self.trt("AI audit complete."))
        self._update_progress()

    # ---------------------------------------------------------------- saving

    def _update_progress(self) -> None:
        reviewed = sum(1 for item in self._items if item.decision is not None)
        rejected = sum(1 for item in self._items if item.decision == "force_reject")
        self.progress_label.setText(
            self.trt("Reviewed %1 / %2 · force_reject %3",
                     reviewed, len(self._items), rejected)
        )

    def _collect_action_rows(self) -> list[dict]:
        rows = []
        actor_by_source = {
            "manual": "gui-manual",
            "ai-api": "gui-ai-api",
            "ai-cli": "gui-ai-cli",
            "previous": "gui-previous-ledger",
        }
        for item in self._items:
            if item.decision != "force_reject":
                continue
            rows.append(
                {
                    "action": "force_reject",
                    "image_key": item.image_key,
                    "y": item.y,
                    "x": item.x,
                    "reason": item.reason
                    or "merged doublet suspected (GUI Stage-4 audit)",
                    "review_actor": actor_by_source.get(item.source, "gui"),
                }
            )
        return rows

    def _save_actions(self) -> str | None:
        if self._out_dir is None:
            self.warn_box(self.trt("Save"),
                          self.trt("Load a run output folder first."))
            return None
        rows = self._collect_action_rows()
        target = self._out_dir / "01_OBJECT_AUDIT" / "review_actions.csv"
        try:
            actions_io.write_actions(target, rows)
        except OSError as exc:
            self.warn_box(self.trt("Save failed"),
                          self.trt("Could not write the ledger:\n%1", exc))
            return None
        self.info_box(
            self.trt("Saved"),
            self.trt("Saved %1 force_reject decisions:\n%2\n\nRe-run the analyzer from the Run tab with 'Re-run with audit actions applied' to apply them.",
                     len(rows), target),
        )
        self.actions_saved.emit(str(target))
        return str(target)

    def _save_and_rerun(self) -> None:
        path = self._save_actions()
        if path:
            self.rerun_requested.emit(path)
