"""Results browser for a completed analyzer run.

Three sub-views over the run output folder:
* QC 오버레이 — thumbnails of 01_OBJECT_AUDIT/qc_overlays/*.png, click for a
  large preview.
* 결과 표 — any CSV under 02_RESULTS/tables/ rendered as a table (raw cell
  text, exactly as written by the analyzer).
* Figures — 03_FIGURES/*.png with preview.
"""
from __future__ import annotations

import csv
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
    QFileDialog,
)

from .i18n import TrMixin

MAX_TABLE_ROWS = 5000


class _ImageGallery(TrMixin, QWidget):
    """Thumbnail list (left) + large preview (right) for a PNG directory."""

    def __init__(self, placeholder, parent: QWidget | None = None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        splitter = QSplitter(Qt.Horizontal)
        self.list = QListWidget()
        self.list.setIconSize(QSize(140, 140))
        self.list.itemClicked.connect(self._show_item)
        splitter.addWidget(self.list)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.preview = QLabel(placeholder)
        self.preview.setTextFormat(Qt.TextFormat.PlainText)
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setWordWrap(True)
        self.scroll.setWidget(self.preview)
        splitter.addWidget(self.scroll)
        splitter.setStretchFactor(1, 1)
        layout.addWidget(splitter)
        self._current_pixmap: QPixmap | None = None

    def load_dir(self, directory: Path) -> int:
        self.list.clear()
        self._current_pixmap = None
        self.preview.setText(self.trt("Select an item to preview it at full size."))
        if not directory.is_dir():
            return 0
        count = 0
        for png in sorted(directory.glob("*.png")):
            pixmap = QPixmap(str(png))
            if pixmap.isNull():
                continue
            item = QListWidgetItem(QIcon(pixmap), png.name)
            item.setData(Qt.UserRole, str(png))
            self.list.addItem(item)
            count += 1
        return count

    def _show_item(self, item: QListWidgetItem) -> None:
        path = item.data(Qt.UserRole)
        pixmap = QPixmap(path)
        if pixmap.isNull():
            self.preview.setText(self.trt("Cannot open the image: %1", path))
            return
        self._current_pixmap = pixmap
        self._rescale()

    def _rescale(self) -> None:
        if self._current_pixmap is None:
            return
        viewport = self.scroll.viewport().size()
        width = max(200, viewport.width() - 12)
        height = max(200, viewport.height() - 12)
        scaled = self._current_pixmap.scaled(
            width, height, Qt.KeepAspectRatio, Qt.SmoothTransformation
        )
        self.preview.setPixmap(scaled)

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        super().resizeEvent(event)
        self._rescale()


class ResultsView(TrMixin, QWidget):
    """Browses one run output folder (00..03 tree written by the analyzer)."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._out_dir: Path | None = None
        layout = QVBoxLayout(self)

        header = QHBoxLayout()
        header.addWidget(QLabel(self.trt("Run output folder:")))
        self.out_edit = QLineEdit()
        self.out_edit.setPlaceholderText(self.trt("The --out folder of an analysis run (<dataset>_OBJECT_AUDITED_PSD_v1)"))
        header.addWidget(self.out_edit, 1)
        browse = QPushButton(self.trt("Browse..."))
        browse.clicked.connect(self._browse)
        header.addWidget(browse)
        refresh = QPushButton(self.trt("Refresh"))
        refresh.clicked.connect(lambda: self.set_out_dir(self.out_edit.text().strip()))
        header.addWidget(refresh)
        layout.addLayout(header)

        self.tabs = QTabWidget()
        self.qc_gallery = _ImageGallery(self.trt("No QC overlays."))
        self.tabs.addTab(self.qc_gallery, self.trt("QC overlays"))
        self.figures_gallery = _ImageGallery(self.trt("No figures."))
        self.tabs.addTab(self.figures_gallery, "Figures")

        csv_tab = QWidget()
        csv_layout = QVBoxLayout(csv_tab)
        csv_row = QHBoxLayout()
        csv_row.addWidget(QLabel(self.trt("Table file:")))
        self.csv_combo = QComboBox()
        self.csv_combo.currentTextChanged.connect(self._load_csv)
        csv_row.addWidget(self.csv_combo, 1)
        self.csv_info = QLabel("")
        self.csv_info.setTextFormat(Qt.TextFormat.PlainText)
        csv_row.addWidget(self.csv_info)
        csv_layout.addLayout(csv_row)
        self.table = QTableWidget()
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        csv_layout.addWidget(self.table)
        self.tabs.addTab(csv_tab, self.trt("Results table (CSV)"))
        layout.addWidget(self.tabs, 1)

    # ------------------------------------------------------------------

    def _browse(self) -> None:
        path = QFileDialog.getExistingDirectory(self, self.trt("Select run output folder"))
        if path:
            self.set_out_dir(path)

    def set_out_dir(self, path: str | Path) -> None:
        path = Path(path) if str(path) else None
        self._out_dir = path
        self.out_edit.setText(str(path) if path else "")
        if path is None:
            return
        self.qc_gallery.load_dir(path / "01_OBJECT_AUDIT" / "qc_overlays")
        self.figures_gallery.load_dir(path / "03_FIGURES")
        tables_dir = path / "02_RESULTS" / "tables"
        self.csv_combo.blockSignals(True)
        self.csv_combo.clear()
        if tables_dir.is_dir():
            for csv_path in sorted(tables_dir.glob("*.csv")):
                self.csv_combo.addItem(csv_path.name, str(csv_path))
        self.csv_combo.blockSignals(False)
        if self.csv_combo.count():
            self.csv_combo.setCurrentIndex(0)
            self._load_csv(self.csv_combo.currentText())
        else:
            self.table.setRowCount(0)
            self.table.setColumnCount(0)
            self.csv_info.setText(self.trt("No CSV tables."))

    def _load_csv(self, _name: str) -> None:
        path = self.csv_combo.currentData()
        if not path:
            return
        try:
            with open(path, newline="", encoding="utf-8-sig") as handle:
                rows = list(csv.reader(handle))
        except OSError as exc:
            self.csv_info.setText(self.trt("Read failed: %1", exc))
            return
        if not rows:
            self.table.setRowCount(0)
            self.table.setColumnCount(0)
            self.csv_info.setText(self.trt("The file is empty."))
            return
        header, body = rows[0], rows[1:]
        shown = body[:MAX_TABLE_ROWS]
        self.table.setColumnCount(len(header))
        self.table.setHorizontalHeaderLabels(header)
        self.table.setRowCount(len(shown))
        for r, row in enumerate(shown):
            for c, value in enumerate(row):
                self.table.setItem(r, c, QTableWidgetItem(value))
        if len(body) > MAX_TABLE_ROWS:
            note = self.trt("%1 rows × %2 columns (showing the first %3 rows)",
                            len(body), len(header), MAX_TABLE_ROWS)
        else:
            note = self.trt("%1 rows × %2 columns", len(body), len(header))
        self.csv_info.setText(note)
