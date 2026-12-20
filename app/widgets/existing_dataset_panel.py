from __future__ import annotations

from pathlib import Path
from typing import List, Optional

import cv2
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.core.calibration_engine import CalibrationEngine, calibration_model_flags
from app.core.checkerboard import CheckerboardPattern
from app.core.dataset import Dataset, ImageRecord
from app.core.storage import CalibrationStore
from app.widgets.calibration_result_dialog import CalibrationResultDialog
from app.widgets.image_viewer import ImageViewer
from app.widgets.calibration_model import CalibrationModelControl
from app.widgets.square_size import SquareSizeControl
from app.workers import CalibrationWorker, run_calibration_with_progress

PATTERN_PRESETS = [
    ("9x6", 9, 6),
    ("8x6", 8, 6),
    ("10x7", 10, 7),
    ("11x8", 11, 8),
    ("7x6", 7, 6),
    ("6x6", 6, 6),
    ("Custom", 0, 0),
]


class ExistingDatasetPanel(QWidget):
    status_message = Signal(str)

    def __init__(self, store: CalibrationStore, parent=None):
        super().__init__(parent)
        self._store = store
        self._engine = CalibrationEngine()
        self._dataset = Dataset("existing")
        self._worker: Optional[CalibrationWorker] = None
        self._current_entry: Optional[dict] = None

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(
            ["Camera", "Resolution", "Images", "RMS (px)", "Calibrated", "Timestamp"]
        )
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)

        self.btn_refresh = QPushButton("Refresh")
        self.btn_load = QPushButton("Load Dataset")
        self.btn_recalibrate = QPushButton("Re-calibrate from Stored Images")
        self.btn_open_folder = QPushButton("Open Folder")
        self.btn_show_calibration = QPushButton("Show Calibration")

        self.pattern_combo = QComboBox()
        for label, _, _ in PATTERN_PRESETS:
            self.pattern_combo.addItem(label)
        self.spin_cols = QSpinBox()
        self.spin_cols.setRange(2, 60)
        self.spin_cols.setValue(9)
        self.spin_rows = QSpinBox()
        self.spin_rows.setRange(2, 60)
        self.spin_rows.setValue(6)
        self.spin_cols.setEnabled(False)
        self.spin_rows.setEnabled(False)
        self.pattern_combo.currentIndexChanged.connect(self._on_pattern_preset)

        self.square_size_control = SquareSizeControl(self)
        self.square_size_control.changed.connect(self._on_square_size_changed)
        self.model_control = CalibrationModelControl(self)
        self.model_control.model_changed.connect(self._on_model_changed)
        self.spin_cols.valueChanged.connect(lambda _: self.square_size_control.update_board(self.pattern()))
        self.spin_rows.valueChanged.connect(lambda _: self.square_size_control.update_board(self.pattern()))

        self.viewer = ImageViewer()
        self.summary = QTextEdit()
        self.summary.setReadOnly(True)
        self.summary.setMaximumHeight(160)

        toolbar = QHBoxLayout()
        toolbar.addWidget(QLabel("Pattern:"))
        toolbar.addWidget(self.pattern_combo)
        toolbar.addWidget(self.spin_cols)
        toolbar.addWidget(QLabel("x"))
        toolbar.addWidget(self.spin_rows)
        toolbar.addSpacing(12)
        toolbar.addWidget(self.square_size_control)
        toolbar.addSpacing(12)
        toolbar.addWidget(self.model_control)
        toolbar.addStretch(1)
        toolbar.addWidget(self.btn_refresh)
        toolbar.addWidget(self.btn_load)
        toolbar.addWidget(self.btn_recalibrate)
        toolbar.addWidget(self.btn_show_calibration)
        toolbar.addWidget(self.btn_open_folder)

        right = QVBoxLayout()
        right.addWidget(self.viewer, 1)
        right.addWidget(QLabel("<b>Calibration summary</b>"))
        right.addWidget(self.summary)

        splitter = QSplitter(Qt.Horizontal)
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.addWidget(self.table)
        splitter.addWidget(left_widget)
        right_widget = QWidget()
        right_widget.setLayout(right)
        splitter.addWidget(right_widget)
        splitter.setSizes([460, 520])

        layout = QVBoxLayout(self)
        layout.addLayout(toolbar)
        layout.addWidget(splitter, 1)

        self.btn_refresh.clicked.connect(self.refresh)
        self.btn_load.clicked.connect(self._load_selected)
        self.btn_recalibrate.clicked.connect(self._recalibrate)
        self.btn_open_folder.clicked.connect(self._open_folder)
        self.btn_show_calibration.clicked.connect(self._show_calibration)
        self.table.itemSelectionChanged.connect(self._on_selection)

        self.square_size_control.set_pattern(self.pattern())
        self.refresh()

    def _on_pattern_preset(self, index: int):
        custom = PATTERN_PRESETS[index][0] == "Custom"
        self.spin_cols.setEnabled(custom)
        self.spin_rows.setEnabled(custom)
        control = getattr(self, "square_size_control", None)
        if control is not None:
            control.update_board(self.pattern())

    def _on_square_size_changed(self, value: float):
        self._engine.square_size = float(value)
        self._engine.square_height = self.square_size_control.square_height()

    def _on_model_changed(self, model: str):
        self._engine.flags = calibration_model_flags(model)

    def pattern(self) -> CheckerboardPattern:
        index = self.pattern_combo.currentIndex()
        _, cols, rows = PATTERN_PRESETS[index]
        if cols == 0:
            cols, rows = self.spin_cols.value(), self.spin_rows.value()
        return CheckerboardPattern(cols, rows)

    def refresh(self):
        entries = self._store.list_datasets()
        self.table.setRowCount(len(entries))
        for row, entry in enumerate(entries):
            self.table.setItem(row, 0, QTableWidgetItem(entry["camera_name"]))
            self.table.setItem(row, 1, QTableWidgetItem(entry["resolution"]))
            self.table.setItem(row, 2, QTableWidgetItem(str(entry["image_count"])))
            rms = entry.get("rms")
            self.table.setItem(row, 3, QTableWidgetItem(f"{rms:.4f}" if rms is not None else "—"))
            self.table.setItem(row, 4, QTableWidgetItem("yes" if entry["has_calibration"] else "no"))
            self.table.setItem(row, 5, QTableWidgetItem(str(entry.get("timestamp", "—"))))
            for col in range(6):
                item = self.table.item(row, col)
                if item is not None:
                    item.setData(Qt.UserRole, entry)
        self.status_message.emit(f"{len(entries)} dataset(s) found under {self._store.root}")

    def _selected_entry(self) -> Optional[dict]:
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        return item.data(Qt.UserRole) if item else None

    def _on_selection(self):
        entry = self._selected_entry()
        if entry is None:
            return
        if entry.get("has_calibration"):
            result = self._store.load_calibration(entry["camera_name"], entry["resolution"])
            if result is not None:
                self.summary.setPlainText("\n".join(result.summary_lines()))

    def _load_selected(self):
        entry = self._selected_entry()
        if entry is None:
            QMessageBox.information(self, "No selection", "Select a dataset first.")
            return
        self._current_entry = entry
        image_paths = self._store.list_images(entry["camera_name"], entry["resolution"])
        self._dataset.clear()
        pattern = self.pattern()
        self._dataset.pattern = pattern
        for path in image_paths:
            record = self._dataset.add_image(path=path, source="existing")
            record.load_image()
            record.detect(pattern)
        detected = len(self._dataset.detected_records())
        self.viewer.set_records(self._dataset.records)
        self.summary.append(
            f"\nLoaded {entry['camera_name']}/{entry['resolution']}: "
            f"{len(image_paths)} images, {detected} checkerboards detected."
        )
        self.status_message.emit(f"Loaded {len(image_paths)} images from {entry['camera_name']}/{entry['resolution']}")

    def _recalibrate(self):
        entry = self._selected_entry()
        if entry is None:
            QMessageBox.information(self, "No selection", "Select a dataset first.")
            return
        records = self._dataset.detected_records()
        if len(records) < 3:
            QMessageBox.information(
                self, "Not enough images",
                "Load the dataset first and ensure at least 3 images have detected checkerboards."
            )
            return
        width, height = (int(v) for v in entry["resolution"].split("x"))
        self._engine.square_size = self.square_size_control.square_size()
        self._engine.square_height = self.square_size_control.square_height()
        self._engine.flags = self.model_control.flags
        self._worker = run_calibration_with_progress(
            self._engine, records, self.pattern(), entry["camera_name"], (width, height),
            self._store, self,
            on_finished=self._on_recalibrated,
            on_error=lambda msg: QMessageBox.critical(self, "Calibration error", msg),
        )
        self._worker.progress.connect(self.status_message)

    def _on_recalibrated(self, result):
        self._store.save_calibration(result)
        dialog = CalibrationResultDialog(result, self._engine, self)
        dialog.exec()
        self.refresh()

    def _open_folder(self):
        entry = self._selected_entry()
        if entry is None:
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(entry["path"]))

    def _show_calibration(self):
        entry = self._selected_entry()
        if entry is None or not entry.get("has_calibration"):
            QMessageBox.information(self, "No calibration", "Selected dataset has no calibration results.")
            return
        result = self._store.load_calibration(entry["camera_name"], entry["resolution"])
        if result is None:
            QMessageBox.warning(self, "Error", "Could not load calibration results.")
            return
        dialog = CalibrationResultDialog(result, self._engine, self)
        dialog.exec()

    def shutdown(self):
        if self._worker is not None and self._worker.isRunning():
            self._worker.wait(3000)
