"""Dataset identity (config JSON) editor.

Only dataset *identity* is editable here — conditions, instrument, scale,
magnification, exclusions. The measurement method (segmentation thresholds
and acceptance gates) is frozen inside vendor/tem_object_audit.py and is
shown read-only, with the reason, in the method panel.
"""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from . import TEMPLATE_CONFIG_PATH
from .i18n import TrMixin

# The frozen-method prose is ONE translated template, created via
# trt() at build time (I18N_NOTES #2); the ko catalog holds the
# Korean text. This constant only keeps the line structure visible
# to readers — the widget text comes from _frozen_method_text().


def _spin(minimum: int, maximum: int, value: int) -> QSpinBox:
    box = QSpinBox()
    box.setRange(minimum, maximum)
    box.setValue(value)
    return box


class ConfigEditor(TrMixin, QWidget):
    """Editor for the analyzer's dataset-identity config JSON."""

    dataset_root_changed = Signal(str)
    config_path_changed = Signal(str)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._config_path: Path | None = None
        self._build_ui()
        self.load_template()

    # ------------------------------------------------------------------ UI

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)

        # --- dataset root + config file -------------------------------
        top = QGroupBox(self.trt("Dataset / config file"))
        top_layout = QVBoxLayout(top)
        row = QHBoxLayout()
        row.addWidget(_label(self.trt("Dataset folder (contains STEM subfolders):")))
        self.dataset_root_edit = QLineEdit()
        self.dataset_root_edit.setPlaceholderText(self.trt("Dataset root folder containing STEM subfolders"))
        self.dataset_root_edit.editingFinished.connect(
            lambda: self.dataset_root_changed.emit(self.dataset_root_edit.text().strip())
        )
        row.addWidget(self.dataset_root_edit, 1)
        browse = QPushButton(self.trt("Browse..."))
        browse.clicked.connect(self._browse_dataset_root)
        row.addWidget(browse)
        top_layout.addLayout(row)

        row2 = QHBoxLayout()
        row2.addWidget(_label("config JSON:"))
        self.config_path_edit = QLineEdit()
        self.config_path_edit.setReadOnly(True)
        row2.addWidget(self.config_path_edit, 1)
        load_btn = QPushButton(self.trt("Load..."))
        load_btn.clicked.connect(self._browse_load_config)
        row2.addWidget(load_btn)
        template_btn = QPushButton(self.trt("New from template"))
        template_btn.clicked.connect(self.load_template)
        row2.addWidget(template_btn)
        save_btn = QPushButton(self.trt("Save as..."))
        save_btn.clicked.connect(self._browse_save_config)
        row2.addWidget(save_btn)
        top_layout.addLayout(row2)
        layout.addWidget(top)

        # --- identity fields ------------------------------------------
        identity = QGroupBox(self.trt("Dataset identity (describes the dataset, not the method)"))
        form = QFormLayout(identity)
        self.dataset_name_edit = QLineEdit()
        form.addRow("dataset_name:", self.dataset_name_edit)
        self.instrument_edit = QLineEdit()
        form.addRow("instrument:", self.instrument_edit)
        self.data_height_spin = _spin(1, 100000, 512)
        form.addRow(self.trt("data_height_px (rows above the annotation band):"), self.data_height_spin)
        self.scale_bar_spin = QDoubleSpinBox()
        self.scale_bar_spin.setRange(0.1, 10000.0)
        self.scale_bar_spin.setDecimals(2)
        self.scale_bar_spin.setValue(20.0)
        form.addRow(self.trt("scale_bar_nm (actual scale bar length):"), self.scale_bar_spin)
        self.primary_mag_spin = _spin(1, 2_000_000_000, 1_200_000)
        self.primary_mag_spin.setGroupSeparatorShown(True)
        form.addRow(self.trt("primary_magnification (CM_MAG reference):"), self.primary_mag_spin)

        shape_row = QHBoxLayout()
        self.bmp_shape_check = QCheckBox(self.trt("Set bmp_shape"))
        self.bmp_rows_spin = _spin(16, 16384, 568)
        self.bmp_cols_spin = _spin(16, 16384, 512)
        shape_row.addWidget(self.bmp_shape_check)
        shape_row.addWidget(_label("rows"))
        shape_row.addWidget(self.bmp_rows_spin)
        shape_row.addWidget(_label("cols"))
        shape_row.addWidget(self.bmp_cols_spin)
        shape_row.addStretch(1)
        form.addRow("bmp_shape [rows, cols]:", shape_row)

        count_row = QHBoxLayout()
        self.expected_check = QCheckBox(self.trt("Set expected_field_count"))
        self.expected_spin = _spin(1, 100000, 1)
        count_row.addWidget(self.expected_check)
        count_row.addWidget(self.expected_spin)
        count_row.addStretch(1)
        form.addRow("expected_field_count:", count_row)

        cross_row = QHBoxLayout()
        self.cross_a_edit = QLineEdit()
        self.cross_a_edit.setPlaceholderText(self.trt("e.g. 1-3"))
        self.cross_b_edit = QLineEdit()
        self.cross_b_edit.setPlaceholderText(self.trt("e.g. 1-4"))
        cross_row.addWidget(self.cross_a_edit)
        cross_row.addWidget(_label("↔"))
        cross_row.addWidget(self.cross_b_edit)
        form.addRow(self.trt("cross_magnification_pair (empty = none):"), cross_row)
        layout.addWidget(identity)

        # --- conditions ------------------------------------------------
        cond_group = QGroupBox(self.trt("conditions (field filename prefix -> condition)"))
        cond_layout = QVBoxLayout(cond_group)
        self.conditions_table = QTableWidget(0, 4)
        self.conditions_table.setHorizontalHeaderLabels(
            [self.trt("prefix (filename)"), "code", "label", self.trt("color (#RRGGBB)")]
        )
        self.conditions_table.horizontalHeader().setStretchLastSection(True)
        cond_layout.addWidget(self.conditions_table)
        btn_row = QHBoxLayout()
        add_btn = QPushButton(self.trt("Add condition"))
        add_btn.clicked.connect(lambda: self._add_condition_row())
        btn_row.addWidget(add_btn)
        del_btn = QPushButton(self.trt("Delete selected condition"))
        del_btn.clicked.connect(self._delete_selected_condition)
        btn_row.addWidget(del_btn)
        color_btn = QPushButton(self.trt("Pick color for selected row..."))
        color_btn.clicked.connect(self._pick_condition_color)
        btn_row.addWidget(color_btn)
        btn_row.addStretch(1)
        cond_layout.addLayout(btn_row)
        layout.addWidget(cond_group)

        # --- exclusions + representatives ------------------------------
        tables_row = QHBoxLayout()
        excl_group = QGroupBox(self.trt("field_exclusions (fields to exclude, with reasons)"))
        excl_layout = QVBoxLayout(excl_group)
        self.exclusions_table = QTableWidget(0, 2)
        self.exclusions_table.setHorizontalHeaderLabels(["image_key", "reason"])
        self.exclusions_table.horizontalHeader().setStretchLastSection(True)
        excl_layout.addWidget(self.exclusions_table)
        excl_btns = QHBoxLayout()
        add_e = QPushButton(self.trt("Add"))
        add_e.clicked.connect(lambda: self.exclusions_table.insertRow(self.exclusions_table.rowCount()))
        del_e = QPushButton(self.trt("Delete selected"))
        del_e.clicked.connect(lambda: _delete_selected_rows(self.exclusions_table))
        excl_btns.addWidget(add_e)
        excl_btns.addWidget(del_e)
        excl_btns.addStretch(1)
        excl_layout.addLayout(excl_btns)
        tables_row.addWidget(excl_group)

        rep_group = QGroupBox(self.trt("representative_fields (representative field per condition)"))
        rep_layout = QVBoxLayout(rep_group)
        self.representatives_table = QTableWidget(0, 2)
        self.representatives_table.setHorizontalHeaderLabels(["condition code", "image_key"])
        self.representatives_table.horizontalHeader().setStretchLastSection(True)
        rep_layout.addWidget(self.representatives_table)
        rep_btns = QHBoxLayout()
        add_r = QPushButton(self.trt("Add"))
        add_r.clicked.connect(lambda: self.representatives_table.insertRow(self.representatives_table.rowCount()))
        del_r = QPushButton(self.trt("Delete selected"))
        del_r.clicked.connect(lambda: _delete_selected_rows(self.representatives_table))
        rep_btns.addWidget(add_r)
        rep_btns.addWidget(del_r)
        rep_btns.addStretch(1)
        rep_layout.addLayout(rep_btns)
        tables_row.addWidget(rep_group)
        layout.addLayout(tables_row)

        # --- frozen method (read-only) ---------------------------------
        method_group = QGroupBox(self.trt("Measurement method — frozen (not editable)"))
        method_layout = QVBoxLayout(method_group)
        method_text = QPlainTextEdit(self._frozen_method_text())
        method_text.setReadOnly(True)
        method_text.setMaximumHeight(170)
        method_layout.addWidget(method_text)
        layout.addWidget(method_group)

        # --- language (applies on restart, spec section 1) -------------
        lang_group = QGroupBox(self.trt("Language"))
        lang_row = QHBoxLayout(lang_group)
        from PySide6.QtWidgets import QComboBox

        self.locale_combo = QComboBox()
        # self-names in their own script: never catalog keys
        # (I18N_NOTES #3)
        for label, code in (("English", "en"), ("한국어", "ko"),
                            ("简体中文", "zh_CN"), ("日本語", "ja")):
            self.locale_combo.addItem(label, code)
        from PySide6.QtCore import QLocale

        from . import ai_audit
        from .i18n import resolve_startup_locale

        current = resolve_startup_locale(
            ai_audit.load_settings().get("locale"), QLocale().name())
        idx = self.locale_combo.findData(current)
        self.locale_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.locale_combo.currentIndexChanged.connect(self._on_locale_changed)
        lang_row.addWidget(self.locale_combo)
        lang_row.addWidget(_label(self.trt("Language changes apply after restart.")))
        lang_row.addStretch(1)
        layout.addWidget(lang_group)
        layout.addStretch(1)

    def _frozen_method_text(self):
        return self.trt("""[Segmentation]
background gaussian σ=28 px → otsu → hysteresis (0.84·otsu / 1.05·otsu)
→ border removal → EDT peak_local_max (spacing 2.7 nm, core 1.2 nm)
→ intensity+distance watershed (compactness 0.001)

[Acceptance gates]
area ≥ 42 px · ECD 3.0-14.0 nm · circularity ≥ 0.58 · solidity ≥ 0.84
local contrast ≥ 0.045 · local SNR ≥ 1.15 · objects touching the border are excluded

These values are frozen inside vendor/tem_object_audit.py and cannot be
changed on this screen. Adjusting the thresholds per dataset would change
the measurement itself, so the GUI edits only dataset identity
(conditions, magnification, scale, exclusion fields). To change the
method, replace the analyzer with a new version and re-validate
everything.""")

    def _on_locale_changed(self, _index: int) -> None:
        from . import ai_audit

        settings = ai_audit.load_settings()
        settings["locale"] = str(self.locale_combo.currentData())
        ai_audit.save_settings(settings)

    # ------------------------------------------------------------- helpers

    def _browse_dataset_root(self) -> None:
        path = QFileDialog.getExistingDirectory(self, self.trt("Select dataset folder"))
        if path:
            self.dataset_root_edit.setText(path)
            self.dataset_root_changed.emit(path)

    def _browse_load_config(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, self.trt("Load config JSON"), "", "JSON (*.json)"
        )
        if path:
            try:
                # utf-8-sig: a config hand-edited in Windows Notepad may
                # carry a UTF-8 BOM, which plain utf-8 json.loads rejects.
                cfg = json.loads(Path(path).read_text(encoding="utf-8-sig"))
            except (OSError, json.JSONDecodeError) as exc:
                self.warn_box(self.trt("Load failed"),
                              self.trt("Could not read the config:\n%1", exc))
                return
            self.set_config(cfg)
            self._set_config_path(Path(path))

    def _browse_save_config(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, self.trt("Save config JSON"), "", "JSON (*.json)"
        )
        if path and self.save_config(Path(path)):
            self._set_config_path(Path(path))

    def _set_config_path(self, path: Path) -> None:
        self._config_path = path
        self.config_path_edit.setText(str(path))
        self.config_path_changed.emit(str(path))

    def _add_condition_row(self, cond: dict | None = None) -> None:
        cond = cond or {}
        row = self.conditions_table.rowCount()
        self.conditions_table.insertRow(row)
        values = [
            str(cond.get("prefix", "")),
            str(cond.get("code", "")),
            str(cond.get("label", "")),
            str(cond.get("color", "")),
        ]
        for col, value in enumerate(values):
            item = QTableWidgetItem(value)
            self.conditions_table.setItem(row, col, item)
        self._paint_color_cell(row)

    def _paint_color_cell(self, row: int) -> None:
        item = self.conditions_table.item(row, 3)
        if item is None:
            return
        color = QColor(item.text().strip())
        if color.isValid():
            item.setBackground(color)
            item.setForeground(
                QColor("white") if color.lightness() < 140 else QColor("black")
            )

    def _delete_selected_condition(self) -> None:
        _delete_selected_rows(self.conditions_table)

    def _pick_condition_color(self) -> None:
        row = self.conditions_table.currentRow()
        if row < 0:
            self.info_box(self.trt("Pick color"),
                          self.trt("Select a condition row first."))
            return
        item = self.conditions_table.item(row, 3)
        initial = QColor(item.text().strip()) if item else QColor()
        color = QColorDialog.getColor(initial, self, self.trt("Pick condition color"))
        if color.isValid():
            if item is None:
                item = QTableWidgetItem()
                self.conditions_table.setItem(row, 3, item)
            item.setText(color.name().upper())
            self._paint_color_cell(row)

    # ------------------------------------------------------------ data API

    @property
    def config_path(self) -> Path | None:
        return self._config_path

    @property
    def dataset_root(self) -> str:
        return self.dataset_root_edit.text().strip()

    def set_dataset_root(self, path: str) -> None:
        if path and self.dataset_root_edit.text() != path:
            self.dataset_root_edit.setText(path)

    def load_template(self) -> None:
        try:
            cfg = json.loads(TEMPLATE_CONFIG_PATH.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError):
            cfg = {}
        cfg.pop("_help", None)
        self.set_config(cfg)
        self._config_path = None
        self.config_path_edit.setText(self.trt("(template — not saved yet)"))

    def set_config(self, cfg: dict) -> None:
        self.dataset_name_edit.setText(str(cfg.get("dataset_name", "")))
        self.instrument_edit.setText(str(cfg.get("instrument", "")))
        self.data_height_spin.setValue(int(cfg.get("data_height_px", 512)))
        self.scale_bar_spin.setValue(float(cfg.get("scale_bar_nm", 20.0)))
        self.primary_mag_spin.setValue(int(cfg.get("primary_magnification", 1_200_000)))
        shape = cfg.get("bmp_shape")
        if shape:
            self.bmp_shape_check.setChecked(True)
            self.bmp_rows_spin.setValue(int(shape[0]))
            self.bmp_cols_spin.setValue(int(shape[1]))
        else:
            self.bmp_shape_check.setChecked(False)
        expected = cfg.get("expected_field_count")
        self.expected_check.setChecked(expected is not None)
        if expected is not None:
            self.expected_spin.setValue(int(expected))
        pair = cfg.get("cross_magnification_pair")
        if pair:
            self.cross_a_edit.setText(str(pair[0]))
            self.cross_b_edit.setText(str(pair[1]))
        else:
            self.cross_a_edit.clear()
            self.cross_b_edit.clear()
        self.conditions_table.setRowCount(0)
        for cond in cfg.get("conditions", []):
            self._add_condition_row(cond)
        self.exclusions_table.setRowCount(0)
        for key, reason in dict(cfg.get("field_exclusions", {})).items():
            row = self.exclusions_table.rowCount()
            self.exclusions_table.insertRow(row)
            self.exclusions_table.setItem(row, 0, QTableWidgetItem(str(key)))
            self.exclusions_table.setItem(row, 1, QTableWidgetItem(str(reason)))
        self.representatives_table.setRowCount(0)
        for code, key in dict(cfg.get("representative_fields", {})).items():
            row = self.representatives_table.rowCount()
            self.representatives_table.insertRow(row)
            self.representatives_table.setItem(row, 0, QTableWidgetItem(str(code)))
            self.representatives_table.setItem(row, 1, QTableWidgetItem(str(key)))

    def to_config(self) -> dict:
        conditions = []
        for row in range(self.conditions_table.rowCount()):
            values = [_cell_text(self.conditions_table, row, col) for col in range(4)]
            if not any(values):
                continue
            cond = {"prefix": values[0], "code": values[1], "label": values[2]}
            if values[3]:
                cond["color"] = values[3]
            conditions.append(cond)
        exclusions = {}
        for row in range(self.exclusions_table.rowCount()):
            key = _cell_text(self.exclusions_table, row, 0)
            if key:
                exclusions[key] = _cell_text(self.exclusions_table, row, 1)
        representatives = {}
        for row in range(self.representatives_table.rowCount()):
            code = _cell_text(self.representatives_table, row, 0)
            if code:
                representatives[code] = _cell_text(self.representatives_table, row, 1)
        cross_a = self.cross_a_edit.text().strip()
        cross_b = self.cross_b_edit.text().strip()
        return {
            "dataset_name": self.dataset_name_edit.text().strip(),
            "instrument": self.instrument_edit.text().strip(),
            "conditions": conditions,
            "data_height_px": self.data_height_spin.value(),
            "scale_bar_nm": self.scale_bar_spin.value(),
            "bmp_shape": (
                [self.bmp_rows_spin.value(), self.bmp_cols_spin.value()]
                if self.bmp_shape_check.isChecked()
                else None
            ),
            "primary_magnification": self.primary_mag_spin.value(),
            "expected_field_count": (
                self.expected_spin.value() if self.expected_check.isChecked() else None
            ),
            "field_exclusions": exclusions,
            "representative_fields": representatives,
            "cross_magnification_pair": [cross_a, cross_b] if cross_a and cross_b else None,
        }

    def validate(self):
        """Return an error message, or None when the config is saveable."""
        cfg = self.to_config()
        if not cfg["dataset_name"]:
            return self.trt("dataset_name is empty.")
        if not cfg["conditions"]:
            return self.trt("At least one condition is required.")
        prefixes = [c["prefix"] for c in cfg["conditions"]]
        codes = [c["code"] for c in cfg["conditions"]]
        if any(not p for p in prefixes) or any(not c for c in codes):
            return self.trt("Every condition needs a prefix and a code.")
        if len(set(prefixes)) != len(prefixes):
            return self.trt("Condition prefixes must be unique.")
        if len(set(codes)) != len(codes):
            return self.trt("Condition codes must be unique.")
        return None

    def save_config(self, path: Path) -> bool:
        error = self.validate()
        if error:
            self.warn_box(self.trt("Config validation failed"), error)
            return False
        try:
            path.write_text(
                json.dumps(self.to_config(), indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        except OSError as exc:
            self.warn_box(self.trt("Save failed"),
                          self.trt("Could not write the config:\n%1", exc))
            return False
        return True


def _label(text: str):
    from PySide6.QtWidgets import QLabel

    return QLabel(text)


def _cell_text(table: QTableWidget, row: int, col: int) -> str:
    item = table.item(row, col)
    return item.text().strip() if item else ""


def _delete_selected_rows(table: QTableWidget) -> None:
    rows = sorted({idx.row() for idx in table.selectedIndexes()}, reverse=True)
    if not rows and table.currentRow() >= 0:
        rows = [table.currentRow()]
    for row in rows:
        table.removeRow(row)
