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
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from . import TEMPLATE_CONFIG_PATH

FROZEN_METHOD_TEXT = """\
[분할 segmentation]
background gaussian σ=28 px → otsu → hysteresis (0.84·otsu / 1.05·otsu)
→ border 제거 → EDT peak_local_max (간격 2.7 nm, 코어 1.2 nm)
→ intensity+distance watershed (compactness 0.001)

[수용 게이트 acceptance gates]
area ≥ 42 px · ECD 3.0-14.0 nm · circularity ≥ 0.58 · solidity ≥ 0.84
local contrast ≥ 0.045 · local SNR ≥ 1.15 · 경계에 닿은 객체 제외

위 값들은 vendor/tem_object_audit.py 안에 고정(frozen)되어 있어 이 화면에서
변경할 수 없습니다. 데이터셋마다 임계값을 조정하면 측정 자체가 달라지기
때문에, GUI는 데이터셋 identity(조건·배율·스케일·제외 필드)만 편집합니다.
방법을 바꾸려면 분석기를 새 버전으로 교체하고 전체를 재검증해야 합니다."""


def _spin(minimum: int, maximum: int, value: int) -> QSpinBox:
    box = QSpinBox()
    box.setRange(minimum, maximum)
    box.setValue(value)
    return box


class ConfigEditor(QWidget):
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
        top = QGroupBox("데이터셋 / config 파일")
        top_layout = QVBoxLayout(top)
        row = QHBoxLayout()
        row.addWidget(_label("데이터셋 폴더 (STEM 하위 폴더 포함):"))
        self.dataset_root_edit = QLineEdit()
        self.dataset_root_edit.setPlaceholderText("STEM 하위 폴더를 포함하는 데이터셋 루트 폴더")
        self.dataset_root_edit.editingFinished.connect(
            lambda: self.dataset_root_changed.emit(self.dataset_root_edit.text().strip())
        )
        row.addWidget(self.dataset_root_edit, 1)
        browse = QPushButton("찾기...")
        browse.clicked.connect(self._browse_dataset_root)
        row.addWidget(browse)
        top_layout.addLayout(row)

        row2 = QHBoxLayout()
        row2.addWidget(_label("config JSON:"))
        self.config_path_edit = QLineEdit()
        self.config_path_edit.setReadOnly(True)
        row2.addWidget(self.config_path_edit, 1)
        load_btn = QPushButton("불러오기...")
        load_btn.clicked.connect(self._browse_load_config)
        row2.addWidget(load_btn)
        template_btn = QPushButton("템플릿으로 새로 작성")
        template_btn.clicked.connect(self.load_template)
        row2.addWidget(template_btn)
        save_btn = QPushButton("다른 이름으로 저장...")
        save_btn.clicked.connect(self._browse_save_config)
        row2.addWidget(save_btn)
        top_layout.addLayout(row2)
        layout.addWidget(top)

        # --- identity fields ------------------------------------------
        identity = QGroupBox("데이터셋 identity (방법이 아닌, 데이터셋 설명만)")
        form = QFormLayout(identity)
        self.dataset_name_edit = QLineEdit()
        form.addRow("dataset_name:", self.dataset_name_edit)
        self.instrument_edit = QLineEdit()
        form.addRow("instrument:", self.instrument_edit)
        self.data_height_spin = _spin(1, 100000, 512)
        form.addRow("data_height_px (annotation band 위쪽 행 수):", self.data_height_spin)
        self.scale_bar_spin = QDoubleSpinBox()
        self.scale_bar_spin.setRange(0.1, 10000.0)
        self.scale_bar_spin.setDecimals(2)
        self.scale_bar_spin.setValue(20.0)
        form.addRow("scale_bar_nm (스케일바 실제 길이):", self.scale_bar_spin)
        self.primary_mag_spin = _spin(1, 2_000_000_000, 1_200_000)
        self.primary_mag_spin.setGroupSeparatorShown(True)
        form.addRow("primary_magnification (CM_MAG 기준값):", self.primary_mag_spin)

        shape_row = QHBoxLayout()
        self.bmp_shape_check = QCheckBox("bmp_shape 지정")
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
        self.expected_check = QCheckBox("expected_field_count 지정")
        self.expected_spin = _spin(1, 100000, 1)
        count_row.addWidget(self.expected_check)
        count_row.addWidget(self.expected_spin)
        count_row.addStretch(1)
        form.addRow("expected_field_count:", count_row)

        cross_row = QHBoxLayout()
        self.cross_a_edit = QLineEdit()
        self.cross_a_edit.setPlaceholderText("예: 1-3")
        self.cross_b_edit = QLineEdit()
        self.cross_b_edit.setPlaceholderText("예: 1-4")
        cross_row.addWidget(self.cross_a_edit)
        cross_row.addWidget(_label("↔"))
        cross_row.addWidget(self.cross_b_edit)
        form.addRow("cross_magnification_pair (비우면 없음):", cross_row)
        layout.addWidget(identity)

        # --- conditions ------------------------------------------------
        cond_group = QGroupBox("conditions (필드 파일명 prefix → 조건)")
        cond_layout = QVBoxLayout(cond_group)
        self.conditions_table = QTableWidget(0, 4)
        self.conditions_table.setHorizontalHeaderLabels(
            ["prefix (파일명)", "code", "label", "color (#RRGGBB)"]
        )
        self.conditions_table.horizontalHeader().setStretchLastSection(True)
        cond_layout.addWidget(self.conditions_table)
        btn_row = QHBoxLayout()
        add_btn = QPushButton("조건 추가")
        add_btn.clicked.connect(lambda: self._add_condition_row())
        btn_row.addWidget(add_btn)
        del_btn = QPushButton("선택 조건 삭제")
        del_btn.clicked.connect(self._delete_selected_condition)
        btn_row.addWidget(del_btn)
        color_btn = QPushButton("선택 행 색상 선택...")
        color_btn.clicked.connect(self._pick_condition_color)
        btn_row.addWidget(color_btn)
        btn_row.addStretch(1)
        cond_layout.addLayout(btn_row)
        layout.addWidget(cond_group)

        # --- exclusions + representatives ------------------------------
        tables_row = QHBoxLayout()
        excl_group = QGroupBox("field_exclusions (분석에서 제외할 필드와 사유)")
        excl_layout = QVBoxLayout(excl_group)
        self.exclusions_table = QTableWidget(0, 2)
        self.exclusions_table.setHorizontalHeaderLabels(["image_key", "reason"])
        self.exclusions_table.horizontalHeader().setStretchLastSection(True)
        excl_layout.addWidget(self.exclusions_table)
        excl_btns = QHBoxLayout()
        add_e = QPushButton("추가")
        add_e.clicked.connect(lambda: self.exclusions_table.insertRow(self.exclusions_table.rowCount()))
        del_e = QPushButton("선택 삭제")
        del_e.clicked.connect(lambda: _delete_selected_rows(self.exclusions_table))
        excl_btns.addWidget(add_e)
        excl_btns.addWidget(del_e)
        excl_btns.addStretch(1)
        excl_layout.addLayout(excl_btns)
        tables_row.addWidget(excl_group)

        rep_group = QGroupBox("representative_fields (조건별 대표 필드)")
        rep_layout = QVBoxLayout(rep_group)
        self.representatives_table = QTableWidget(0, 2)
        self.representatives_table.setHorizontalHeaderLabels(["condition code", "image_key"])
        self.representatives_table.horizontalHeader().setStretchLastSection(True)
        rep_layout.addWidget(self.representatives_table)
        rep_btns = QHBoxLayout()
        add_r = QPushButton("추가")
        add_r.clicked.connect(lambda: self.representatives_table.insertRow(self.representatives_table.rowCount()))
        del_r = QPushButton("선택 삭제")
        del_r.clicked.connect(lambda: _delete_selected_rows(self.representatives_table))
        rep_btns.addWidget(add_r)
        rep_btns.addWidget(del_r)
        rep_btns.addStretch(1)
        rep_layout.addLayout(rep_btns)
        tables_row.addWidget(rep_group)
        layout.addLayout(tables_row)

        # --- frozen method (read-only) ---------------------------------
        method_group = QGroupBox("측정 방법 — frozen (편집 불가)")
        method_layout = QVBoxLayout(method_group)
        method_text = QPlainTextEdit(FROZEN_METHOD_TEXT)
        method_text.setReadOnly(True)
        method_text.setMaximumHeight(170)
        method_layout.addWidget(method_text)
        layout.addWidget(method_group)
        layout.addStretch(1)

    # ------------------------------------------------------------- helpers

    def _browse_dataset_root(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "데이터셋 폴더 선택")
        if path:
            self.dataset_root_edit.setText(path)
            self.dataset_root_changed.emit(path)

    def _browse_load_config(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "config JSON 불러오기", "", "JSON (*.json)"
        )
        if path:
            try:
                # utf-8-sig: a config hand-edited in Windows Notepad may
                # carry a UTF-8 BOM, which plain utf-8 json.loads rejects.
                cfg = json.loads(Path(path).read_text(encoding="utf-8-sig"))
            except (OSError, json.JSONDecodeError) as exc:
                QMessageBox.warning(self, "불러오기 실패", f"config를 읽지 못했습니다:\n{exc}")
                return
            self.set_config(cfg)
            self._set_config_path(Path(path))

    def _browse_save_config(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "config JSON 저장", "", "JSON (*.json)"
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
            QMessageBox.information(self, "색상 선택", "먼저 조건 행을 선택하세요.")
            return
        item = self.conditions_table.item(row, 3)
        initial = QColor(item.text().strip()) if item else QColor()
        color = QColorDialog.getColor(initial, self, "조건 색상 선택")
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
        self.config_path_edit.setText("(템플릿 — 저장 필요)")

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

    def validate(self) -> str | None:
        """Return an error message, or None when the config is saveable."""
        cfg = self.to_config()
        if not cfg["dataset_name"]:
            return "dataset_name이 비어 있습니다."
        if not cfg["conditions"]:
            return "conditions가 최소 1개 필요합니다."
        prefixes = [c["prefix"] for c in cfg["conditions"]]
        codes = [c["code"] for c in cfg["conditions"]]
        if any(not p for p in prefixes) or any(not c for c in codes):
            return "모든 조건에 prefix와 code가 필요합니다."
        if len(set(prefixes)) != len(prefixes):
            return "condition prefix가 중복됩니다."
        if len(set(codes)) != len(codes):
            return "condition code가 중복됩니다."
        return None

    def save_config(self, path: Path) -> bool:
        error = self.validate()
        if error:
            QMessageBox.warning(self, "config 검증 실패", error)
            return False
        try:
            path.write_text(
                json.dumps(self.to_config(), indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        except OSError as exc:
            QMessageBox.warning(self, "저장 실패", f"config를 쓰지 못했습니다:\n{exc}")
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
