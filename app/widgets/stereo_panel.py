from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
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

from app.core.checkerboard import CheckerboardPattern
from app.core.dataset import Dataset
from app.core.stereo_engine import StereoPairManager, StereoCalibrationEngine
from app.core.storage import CalibrationStore, sanitize_name
from app.widgets.dataset_panel import DatasetPanel
from app.widgets.square_size import SquareSizeControl
from app.workers import run_redetect_with_progress

IMAGE_FILTER = "Images (*.jpg *.jpeg *.png *.bmp *.tif *.tiff)"
PATTERN_PRESETS = [
    ("9x6", 9, 6),
    ("8x6", 8, 6),
    ("10x7", 10, 7),
    ("11x8", 11, 8),
    ("7x6", 7, 6),
    ("6x6", 6, 6),
    ("Custom", 0, 0),
]


class StereoPanel(QWidget):
    status_message = Signal(str)

    def __init__(self, store: CalibrationStore, parent=None):
        super().__init__(parent)
        self._store = store
        self._pair_manager = StereoPairManager()
        self._engine = StereoCalibrationEngine()
        self._last_result = None
        self._redetect_workers: List = []

        self.left_dataset = Dataset("stereo_left")
        self.right_dataset = Dataset("stereo_right")

        self.left_panel = DatasetPanel("Camera 1 (left)", show_add=True)
        self.right_panel = DatasetPanel("Camera 2 (right)", show_add=True)
        self.left_panel.set_dataset(self.left_dataset)
        self.right_panel.set_dataset(self.right_dataset)
        self.left_panel.add_requested.connect(lambda: self._add_images(self.left_dataset, self.left_panel))
        self.right_panel.add_requested.connect(lambda: self._add_images(self.right_dataset, self.right_panel))
        self.left_panel.remove_requested.connect(lambda ids: self._remove(self.left_dataset, self.left_panel, ids))
        self.right_panel.remove_requested.connect(lambda ids: self._remove(self.right_dataset, self.right_panel, ids))
        self.left_panel.redetect_requested.connect(lambda ids: self._redetect(self.left_dataset, self.left_panel, ids))
        self.right_panel.redetect_requested.connect(lambda ids: self._redetect(self.right_dataset, self.right_panel, ids))
        self.left_panel.clear_requested.connect(lambda: self._clear(self.left_dataset, self.left_panel))
        self.right_panel.clear_requested.connect(lambda: self._clear(self.right_dataset, self.right_panel))
        self.left_panel.validate_requested.connect(lambda: self.status_message.emit("Use 'Validate Pairs' for stereo validation"))
        self.right_panel.validate_requested.connect(lambda: self.status_message.emit("Use 'Validate Pairs' for stereo validation"))
        self.left_panel.calibrate_requested.connect(lambda: self.status_message.emit("Use 'Stereo Calibrate' below"))
        self.right_panel.calibrate_requested.connect(lambda: self.status_message.emit("Use 'Stereo Calibrate' below"))

        self.pair_table = QTableWidget(0, 4)
        self.pair_table.setHorizontalHeaderLabels(["Pair", "Camera 1 image", "Camera 2 image", "Status"])
        self.pair_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.pair_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.pair_table.setEditTriggers(QTableWidget.NoEditTriggers)

        self.btn_create_pair = QPushButton("Create Pair from Selection")
        self.btn_auto_pair = QPushButton("Auto-Pair by Order")
        self.btn_remove_pair = QPushButton("Remove Pair")
        self.btn_validate_pairs = QPushButton("Validate Pairs")
        self.btn_stereo_calibrate = QPushButton("Stereo Calibrate")
        self.btn_save = QPushButton("Save Stereo Results...")
        self.btn_save.setEnabled(False)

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
        self.spin_cols.valueChanged.connect(lambda _: self.square_size_control.update_board(self.pattern()))
        self.spin_rows.valueChanged.connect(lambda _: self.square_size_control.update_board(self.pattern()))

        self.name_left = QLineEdit("CAM1")
        self.name_right = QLineEdit("CAM2")
        self.name_left.setMaximumWidth(140)
        self.name_right.setMaximumWidth(140)

        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumHeight(120)

        pairs_group = QGroupBox("Image pairs")
        pairs_layout = QVBoxLayout(pairs_group)
        pairs_layout.addWidget(self.pair_table)
        pair_buttons = QHBoxLayout()
        pair_buttons.addWidget(self.btn_create_pair)
        pair_buttons.addWidget(self.btn_auto_pair)
        pair_buttons.addWidget(self.btn_remove_pair)
        pair_buttons.addStretch(1)
        pair_buttons.addWidget(self.btn_validate_pairs)
        pairs_layout.addLayout(pair_buttons)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("Pattern:"))
        controls.addWidget(self.pattern_combo)
        controls.addWidget(self.spin_cols)
        controls.addWidget(QLabel("x"))
        controls.addWidget(self.spin_rows)
        controls.addSpacing(12)
        controls.addWidget(self.square_size_control)
        controls.addSpacing(12)
        controls.addWidget(QLabel("Left name:"))
        controls.addWidget(self.name_left)
        controls.addWidget(QLabel("Right name:"))
        controls.addWidget(self.name_right)
        controls.addStretch(1)
        controls.addWidget(self.btn_stereo_calibrate)
        controls.addWidget(self.btn_save)

        splitter = QSplitter(Qt.Vertical)
        sides = QSplitter(Qt.Horizontal)
        sides.addWidget(self.left_panel)
        sides.addWidget(self.right_panel)
        sides.setSizes([480, 480])
        splitter.addWidget(sides)
        splitter.addWidget(pairs_group)
        splitter.addWidget(self.log)
        splitter.setSizes([380, 220, 120])

        layout = QVBoxLayout(self)
        layout.addLayout(controls)
        layout.addWidget(splitter, 1)

        self.btn_create_pair.clicked.connect(self._create_pair)
        self.btn_auto_pair.clicked.connect(self._auto_pair)
        self.btn_remove_pair.clicked.connect(self._remove_pair)
        self.btn_validate_pairs.clicked.connect(self._validate_pairs)
        self.btn_stereo_calibrate.clicked.connect(self._stereo_calibrate)
        self.btn_save.clicked.connect(self._save_results)

        self.square_size_control.set_pattern(self.pattern())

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

    def pattern(self) -> CheckerboardPattern:
        index = self.pattern_combo.currentIndex()
        _, cols, rows = PATTERN_PRESETS[index]
        if cols == 0:
            cols, rows = self.spin_cols.value(), self.spin_rows.value()
        return CheckerboardPattern(cols, rows)

    def _add_images(self, dataset: Dataset, panel: DatasetPanel):
        files, _ = QFileDialog.getOpenFileNames(self, "Select Calibration Images", "", IMAGE_FILTER)
        if not files:
            folder = QFileDialog.getExistingDirectory(self, "Or select a folder")
            if not folder:
                return
            files = [str(p) for p in Path(folder).iterdir()
                     if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"}]
        pattern = self.pattern()
        dataset.pattern = pattern
        for f in files:
            record = dataset.add_image(path=Path(f), source="upload")
            record.load_image()
            record.detect(pattern)
        panel.refresh()
        self.status_message.emit(f"Added {len(files)} image(s) to {dataset.name}")

    def _remove(self, dataset: Dataset, panel: DatasetPanel, ids: List[str]):
        dataset.remove_records(ids)
        panel.refresh()

    def _redetect(self, dataset: Dataset, panel: DatasetPanel, ids: List[str]):
        records = dataset.records
        if ids:
            wanted = set(ids)
            records = [r for r in records if r.record_id in wanted]
        if not records:
            self.status_message.emit("No images to re-detect")
            return
        if any(w.isRunning() for w in self._redetect_workers):
            return
        worker = run_redetect_with_progress(
            records, self.pattern(), self,
            lambda detected, processed, cancelled:
                self._on_redetect_done(panel, detected, processed, cancelled),
            on_error=lambda msg: QMessageBox.critical(self, "Re-detect error", msg),
        )
        self._redetect_workers.append(worker)

    def _on_redetect_done(self, panel: DatasetPanel, detected: int, processed: int, cancelled: bool):
        self._redetect_workers = [w for w in self._redetect_workers if w.isRunning()]
        panel.refresh()
        if cancelled:
            self.status_message.emit(f"Re-detect cancelled after {processed} image(s)")
        else:
            self.status_message.emit(
                f"Re-detected {processed} image(s) with pattern {self.pattern().key()}: "
                f"{detected} now detected"
            )

    def _clear(self, dataset: Dataset, panel: DatasetPanel):
        dataset.clear()
        panel.refresh()

    def _create_pair(self):
        left_records = self.left_panel.selected_records()
        right_records = self.right_panel.selected_records()
        if not left_records or not right_records:
            QMessageBox.information(
                self, "Select images",
                "Select one image in Camera 1 and one in Camera 2 to form a pair."
            )
            return
        pair = self._pair_manager.add_pair(left_records[0], right_records[0])
        self._refresh_pairs()
        self.status_message.emit(f"Created {pair.pair_id}: {pair.left_record.display_name} <-> {pair.right_record.display_name}")

    def _auto_pair(self):
        count = self._pair_manager.auto_pair(self.left_dataset, self.right_dataset)
        self._refresh_pairs()
        self.status_message.emit(f"Auto-paired {count} pair(s) by dataset order")

    def _remove_pair(self):
        row = self.pair_table.currentRow()
        if row < 0:
            return
        pair_id = self.pair_table.item(row, 0).data(Qt.UserRole)
        self._pair_manager.remove_pair(pair_id)
        self._refresh_pairs()

    def _validate_pairs(self):
        pattern = self.pattern()
        left_sizes = {(r.width, r.height) for r in self.left_dataset.detected_records()}
        right_sizes = {(r.width, r.height) for r in self.right_dataset.detected_records()}
        left_size = next(iter(left_sizes)) if len(left_sizes) == 1 else None
        right_size = next(iter(right_sizes)) if len(right_sizes) == 1 else None
        if left_sizes and len(left_sizes) > 1:
            self.log.append(f"Warning: Camera 1 images span multiple resolutions: {sorted(left_sizes)}")
        if right_sizes and len(right_sizes) > 1:
            self.log.append(f"Warning: Camera 2 images span multiple resolutions: {sorted(right_sizes)}")
        self._pair_manager.validate(pattern, left_size, right_size)
        self._refresh_pairs()
        valid = len(self._pair_manager.valid_pairs())
        self.log.append(f"Pair validation: {valid}/{len(self._pair_manager.pairs)} pairs valid")
        for pair in self._pair_manager.pairs:
            if pair.status != "valid":
                self.log.append(f"  {pair.pair_id}: {pair.message}")

    def _refresh_pairs(self):
        self.pair_table.setRowCount(len(self._pair_manager.pairs))
        for row, pair in enumerate(self._pair_manager.pairs):
            id_item = QTableWidgetItem(pair.pair_id)
            id_item.setData(Qt.UserRole, pair.pair_id)
            self.pair_table.setItem(row, 0, id_item)
            left_name = pair.left_record.display_name if pair.left_record else pair.left_record_id
            right_name = pair.right_record.display_name if pair.right_record else pair.right_record_id
            self.pair_table.setItem(row, 1, QTableWidgetItem(left_name))
            self.pair_table.setItem(row, 2, QTableWidgetItem(right_name))
            status_item = QTableWidgetItem(f"{pair.status}: {pair.message}" if pair.message else pair.status)
            self.pair_table.setItem(row, 3, status_item)

    def _stereo_calibrate(self):
        self._validate_pairs()
        valid = self._pair_manager.valid_pairs()
        if len(valid) < 3:
            QMessageBox.information(
                self, "Not enough pairs",
                f"Need at least 3 valid pairs, have {len(valid)}."
            )
            return
        pattern = self.pattern()
        left_size = (valid[0].left_record.width, valid[0].left_record.height)
        right_size = (valid[0].right_record.width, valid[0].right_record.height)

        K1 = D1 = K2 = D2 = None
        left_cam = sanitize_name(self.name_left.text().strip() or "CAM1")
        right_cam = sanitize_name(self.name_right.text().strip() or "CAM2")
        left_cal = self._store.load_calibration(left_cam, f"{left_size[0]}x{left_size[1]}")
        right_cal = self._store.load_calibration(right_cam, f"{right_size[0]}x{right_size[1]}")
        if left_cal is not None:
            K1, D1 = left_cal.K, left_cal.D
            self.log.append(f"Using stored intrinsics for {left_cam}")
        if right_cal is not None:
            K2, D2 = right_cal.K, right_cal.D
            self.log.append(f"Using stored intrinsics for {right_cam}")

        try:
            self._engine.square_size = self.square_size_control.square_size()
            self._engine.square_height = self.square_size_control.square_height()
            result = self._engine.run(
                valid, pattern, left_size, right_size,
                left_camera=left_cam, right_camera=right_cam,
                K1=K1, D1=D1, K2=K2, D2=D2,
            )
        except Exception as exc:
            QMessageBox.critical(self, "Stereo calibration failed", str(exc))
            return

        self._last_result = result
        self.btn_save.setEnabled(True)
        self.log.append(
            f"Stereo calibration done: {result.pair_count} pairs, RMS {result.rms:.4f}, "
            f"T={result.T.ravel().round(4).tolist()}"
        )
        QMessageBox.information(
            self, "Stereo calibration",
            f"Stereo calibration complete.\nPairs used: {result.pair_count}\nRMS: {result.rms:.4f} px\n"
            f"Translation: {result.T.ravel().round(4).tolist()}\n\nSave results to continue."
        )

    def _save_results(self):
        if self._last_result is None:
            return
        left_cam = sanitize_name(self.name_left.text().strip() or "CAM1")
        right_cam = sanitize_name(self.name_right.text().strip() or "CAM2")
        directory = self._store.dataset_dir(f"{left_cam}_vs_{right_cam}", "STEREO")
        path = self._last_result.save(directory / "stereo.json")
        self.log.append(f"Stereo results saved to {path}")
        self.status_message.emit(f"Stereo calibration saved: {path}")

    def shutdown(self):
        for worker in self._redetect_workers:
            worker.cancel()
        for worker in list(self._redetect_workers):
            if worker.isRunning():
                worker.wait(3000)
        self._redetect_workers.clear()
