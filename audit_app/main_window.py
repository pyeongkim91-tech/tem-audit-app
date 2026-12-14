"""Main window: left tab list (데이터셋/설정 · 실행 · 결과 · 감사) + pages.

Owns the cross-page wiring:
* 설정 탭에서 고른 config / 데이터셋 경로를 실행 탭으로 전달,
* 실행이 성공하면 결과·감사 탭에 결과 폴더를 자동으로 불러옴,
* 감사 탭의 "감사 반영 재실행" 요청을 실행 탭으로 연결.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .audit_view import AuditView
from .config_editor import ConfigEditor
from .grain_view import GrainView
from .i18n import TrMixin
from .results_view import ResultsView
from .runner import AnalyzerRunner


class RunPanel(TrMixin, QWidget):
    """실행 탭: analyzer command 구성, QProcess 실행, 로그 표시."""

    run_finished = Signal(str, int)  # out_dir, exit_code

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.runner = AnalyzerRunner(self)
        self.runner.log_line.connect(self._append_log)
        self.runner.started.connect(
            lambda: self.status_label.setText(self.trt("Running..."))
        )
        self.runner.finished.connect(self._on_finished)

        layout = QVBoxLayout(self)
        form_rows = []

        def row(label_text: str, edit: QLineEdit, browse_slot) -> QHBoxLayout:
            h = QHBoxLayout()
            h.addWidget(QLabel(label_text))
            h.addWidget(edit, 1)
            btn = QPushButton(self.trt("Browse..."))
            btn.clicked.connect(browse_slot)
            h.addWidget(btn)
            form_rows.append(h)
            return h

        self.config_edit = QLineEdit()
        self.config_edit.setPlaceholderText(self.trt("Dataset identity config JSON"))
        layout.addLayout(
            row("config JSON:", self.config_edit, lambda: self._browse_file(self.config_edit, "JSON (*.json)"))
        )
        self.dataset_edit = QLineEdit()
        self.dataset_edit.setPlaceholderText(self.trt("Dataset folder containing STEM subfolders"))
        layout.addLayout(
            row(self.trt("Dataset folder:"), self.dataset_edit, lambda: self._browse_dir(self.dataset_edit))
        )
        self.out_edit = QLineEdit()
        self.out_edit.setPlaceholderText(self.trt("Folder to write results to (<dataset>_OBJECT_AUDITED_PSD_v1)"))
        layout.addLayout(
            row(self.trt("Output folder (--out):"), self.out_edit, lambda: self._browse_dir(self.out_edit))
        )
        default_out = QPushButton(self.trt("Fill in the default output folder"))
        default_out.clicked.connect(self._fill_default_out)
        layout.addWidget(default_out)

        opts = QHBoxLayout()
        opts.addWidget(QLabel("bootstrap:"))
        self.bootstrap_spin = QSpinBox()
        self.bootstrap_spin.setRange(0, 1_000_000)
        self.bootstrap_spin.setValue(20000)
        opts.addWidget(self.bootstrap_spin)
        opts.addWidget(QLabel("seed:"))
        self.seed_spin = QSpinBox()
        self.seed_spin.setRange(0, 999_999_999)
        self.seed_spin.setValue(20260723)
        opts.addWidget(self.seed_spin)
        opts.addStretch(1)
        layout.addLayout(opts)

        self.actions_check = QCheckBox(
            self.trt("Re-run with audit actions applied — review_actions.csv (--actions)")
        )
        self.actions_check.toggled.connect(self._actions_toggled)
        layout.addWidget(self.actions_check)
        self.actions_edit = QLineEdit()
        self.actions_edit.setPlaceholderText("<out>/01_OBJECT_AUDIT/review_actions.csv")
        self.actions_edit.setEnabled(False)
        layout.addLayout(
            row("actions CSV:", self.actions_edit, lambda: self._browse_file(self.actions_edit, "CSV (*.csv)"))
        )

        buttons = QHBoxLayout()
        self.run_btn = QPushButton(self.trt("Run analysis"))
        self.run_btn.clicked.connect(self._start)
        buttons.addWidget(self.run_btn)
        self.cancel_btn = QPushButton(self.trt("Cancel"))
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.clicked.connect(self.runner.cancel)
        buttons.addWidget(self.cancel_btn)
        self.status_label = QLabel(self.trt("Idle"))
        buttons.addWidget(self.status_label, 1)
        layout.addLayout(buttons)

        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        # System fixed-width font: "Menlo" exists only on macOS; the Qt
        # system font resolves to Consolas on Windows, SF Mono/Menlo on
        # macOS and a DejaVu-class mono font on Linux.
        self.log.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        layout.addWidget(self.log, 1)

    # -------------------------------------------------------------- helpers

    def _browse_file(self, edit: QLineEdit, pattern: str) -> None:
        path, _ = QFileDialog.getOpenFileName(self, self.trt("Select file"), "", pattern)
        if path:
            edit.setText(path)

    def _browse_dir(self, edit: QLineEdit) -> None:
        path = QFileDialog.getExistingDirectory(self, self.trt("Select folder"))
        if path:
            edit.setText(path)

    def _fill_default_out(self) -> None:
        root = self.dataset_edit.text().strip()
        if not root:
            self.info_box(self.trt("Output folder"),
                          self.trt("Specify the dataset folder first."))
            return
        root_path = Path(root)
        self.out_edit.setText(
            str(root_path.parent / f"{root_path.name}_OBJECT_AUDITED_PSD_v1")
        )

    def _actions_toggled(self, checked: bool) -> None:
        self.actions_edit.setEnabled(checked)
        if checked and not self.actions_edit.text().strip():
            out = self.out_edit.text().strip()
            if out:
                self.actions_edit.setText(
                    str(Path(out) / "01_OBJECT_AUDIT" / "review_actions.csv")
                )

    def set_config_path(self, path: str) -> None:
        if path:
            self.config_edit.setText(path)

    def set_dataset_root(self, path: str) -> None:
        if path:
            self.dataset_edit.setText(path)

    def prepare_actions_rerun(self, actions_path: str) -> None:
        """감사 탭 요청: actions 경로를 채우고 재실행 모드를 켠다."""
        self.actions_edit.setText(actions_path)
        self.actions_check.setChecked(True)
        out = str(Path(actions_path).parents[1])  # <out>/01_OBJECT_AUDIT/<file>
        if out:
            self.out_edit.setText(out)
        self.status_label.setText(
            self.trt("Audit re-run ready — press 'Run analysis' to apply the ledger.")
        )

    # ----------------------------------------------------------------- run

    def _append_log(self, line: str) -> None:
        self.log.appendPlainText(line)

    def _start(self) -> None:
        config = self.config_edit.text().strip()
        dataset = self.dataset_edit.text().strip()
        out = self.out_edit.text().strip()
        problems = []
        if not config or not Path(config).is_file():
            problems.append(self.trt("A config JSON file is required."))
        if not dataset or not Path(dataset).is_dir():
            problems.append(self.trt("A dataset folder is required."))
        if not out:
            problems.append(self.trt("Specify an output folder."))
        actions = None
        if self.actions_check.isChecked():
            actions = self.actions_edit.text().strip()
            if not actions or not Path(actions).is_file():
                problems.append(self.trt("An audit re-run requires review_actions.csv."))
        if problems:
            self.warn_box(self.trt("Cannot run"),
                          "\n".join(problems))  # type: ignore[arg-type]
            return
        self.log.clear()
        try:
            self.runner.start(
                config,
                dataset,
                out,
                actions=actions,
                bootstrap=self.bootstrap_spin.value(),
                seed=self.seed_spin.value(),
            )
        except RuntimeError as exc:
            self.warn_box(self.trt("Run failed"),
                          self.trt("Run failed: %1", exc))
            return
        self.run_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)

    def _on_finished(self, exit_code: int) -> None:
        self.run_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        if exit_code == 0:
            self.status_label.setText(self.trt("Done — loaded into the Results and Audit tabs."))
        else:
            self.status_label.setText(
                self.trt("Finished (exit code %1) — check the log.", exit_code))
        self.run_finished.emit(self.out_edit.text().strip(), exit_code)


class MainWindow(TrMixin, QMainWindow):
    """TEM Object Audit — main window."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("TEM Object Audit")
        self.resize(1340, 860)

        central = QWidget()
        root = QHBoxLayout(central)
        self.nav = QListWidget()
        self.nav.addItems([self.trt("Dataset"), self.trt("Run"),
                           self.trt("Results"), self.trt("Audit"),
                           self.trt("Grain")])
        self.nav.setFixedWidth(170)
        root.addWidget(self.nav)
        self.stack = QStackedWidget()
        root.addWidget(self.stack, 1)
        self.setCentralWidget(central)

        self.config_editor = ConfigEditor()
        editor_scroll = QScrollArea()
        editor_scroll.setWidgetResizable(True)
        editor_scroll.setWidget(self.config_editor)
        self.stack.addWidget(editor_scroll)

        self.run_panel = RunPanel()
        self.stack.addWidget(self.run_panel)

        self.results_view = ResultsView()
        self.stack.addWidget(self.results_view)

        self.audit_view = AuditView()
        self.stack.addWidget(self.audit_view)

        self.grain_view = GrainView()
        self.stack.addWidget(self.grain_view)

        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.nav.setCurrentRow(0)

        # wiring
        self.config_editor.dataset_root_changed.connect(self.run_panel.set_dataset_root)
        self.config_editor.config_path_changed.connect(self.run_panel.set_config_path)
        self.run_panel.run_finished.connect(self._on_run_finished)
        self.audit_view.rerun_requested.connect(self._on_rerun_requested)
        self.audit_view.actions_saved.connect(
            lambda path: self.statusBar().showMessage(
                self.trt("review_actions.csv saved: %1", path), 8000
            )
        )
        self.statusBar().showMessage(
            self.trt("The method is frozen — the Dataset tab edits dataset identity only.")
        )

    # ------------------------------------------------------------------

    def _on_run_finished(self, out_dir: str, exit_code: int) -> None:
        if exit_code != 0 or not out_dir:
            return
        self.results_view.set_out_dir(out_dir)
        self.audit_view.set_out_dir(out_dir)
        self.statusBar().showMessage(self.trt("Results loaded: %1", out_dir), 8000)

    def _on_rerun_requested(self, actions_path: str) -> None:
        self.run_panel.prepare_actions_rerun(actions_path)
        self.nav.setCurrentRow(1)
