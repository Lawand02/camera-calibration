from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from app.core.calibration_engine import CalibrationEngine, calibration_model_flags
from app.core.checkerboard import CheckerboardPattern
from app.core.dataset import Dataset
from app.core.storage import CalibrationStore, sanitize_name
from app.core.validation import validate_records
from app.widgets.calibration_result_dialog import CalibrationResultDialog
from app.widgets.dataset_panel import DatasetPanel
from app.widgets.calibration_model import CalibrationModelControl
from app.widgets.square_size import SquareSizeControl
from app.widgets.validation_dialog import ValidationReportDialog
from app.workers import (
    CalibrationWorker,
    DetectionWorker,
    ValidationWorker,
    PatternDetectWorker,
    run_calibration_with_progress,
    run_redetect_with_progress,
)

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


class UploadPanel(QWidget):
    status_message = Signal(str)

    def __init__(self, store: CalibrationStore, parent=None):
        super().__init__(parent)
        self._store = store
        self._dataset = Dataset("uploads")
        self._detect_worker: Optional[DetectionWorker] = None
        self._validate_worker: Optional[ValidationWorker] = None
        self._calib_worker: Optional[CalibrationWorker] = None
        self._redetect_worker = None
        self._pending_add_popup = False
        self._engine = CalibrationEngine()
        self._last_report = None

        self.name_edit = QLineEdit("UPLOADED")
        self.name_edit.setMaximumWidth(200)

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

        self.btn_add_files = QPushButton("Add Images...")
        self.btn_add_folder = QPushButton("Add Folder...")
        self.btn_validate = QPushButton("Validate Dataset")
        self.btn_report = QPushButton("View Last Report")
        self.btn_report.setEnabled(False)
        self.btn_auto_pattern = QPushButton("Auto Pattern")
        self.btn_auto_pattern.setToolTip("Detect the checkerboard pattern from the images")
        self._pattern_worker = None
        self._auto_pattern_attempted = False
        self.square_size_control = SquareSizeControl(self)
        self.model_control = CalibrationModelControl(self)
        self.model_control.model_changed.connect(self._on_model_changed)

        self.dataset_panel = DatasetPanel("Uploaded images")
        self.dataset_panel.set_dataset(self._dataset)
        self.dataset_panel.add_requested.connect(self._add_images_dialog)
        self.dataset_panel.remove_requested.connect(self._remove_records)
        self.dataset_panel.redetect_requested.connect(self._redetect_records)
        self.dataset_panel.clear_requested.connect(self._clear_dataset)
        self.dataset_panel.validate_requested.connect(self._start_validation)
        self.dataset_panel.calibrate_requested.connect(self._start_calibration)

        toolbar = QHBoxLayout()
        toolbar.addWidget(QLabel("Dataset name:"))
        toolbar.addWidget(self.name_edit)
        toolbar.addSpacing(12)
        toolbar.addWidget(QLabel("Pattern:"))
        toolbar.addWidget(self.pattern_combo)
        toolbar.addWidget(self.spin_cols)
        toolbar.addWidget(QLabel("x"))
        toolbar.addWidget(self.spin_rows)
        toolbar.addWidget(self.btn_auto_pattern)
        toolbar.addSpacing(12)
        toolbar.addWidget(self.square_size_control)
        toolbar.addSpacing(12)
        toolbar.addWidget(self.model_control)
        toolbar.addStretch(1)

        actions = QHBoxLayout()
        actions.addWidget(self.btn_add_files)
        actions.addWidget(self.btn_add_folder)
        actions.addStretch(1)
        actions.addWidget(self.btn_report)

        layout = QVBoxLayout(self)
        layout.addLayout(toolbar)
        layout.addLayout(actions)
        layout.addWidget(self.dataset_panel, 1)

        self.btn_add_files.clicked.connect(self._add_images_dialog)
        self.btn_add_folder.clicked.connect(self._add_folder_dialog)
        self.btn_validate.clicked.connect(self._start_validation)
        self.btn_report.clicked.connect(self._show_last_report)
        self.btn_auto_pattern.clicked.connect(self._auto_detect_pattern)
        self.square_size_control.changed.connect(self._on_square_size_changed)
        self.spin_cols.valueChanged.connect(lambda _: self.square_size_control.update_board(self.pattern()))
        self.spin_rows.valueChanged.connect(lambda _: self.square_size_control.update_board(self.pattern()))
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

    def _on_model_changed(self, model: str):
        self._engine.flags = calibration_model_flags(model)

    def pattern(self) -> CheckerboardPattern:
        index = self.pattern_combo.currentIndex()
        _, cols, rows = PATTERN_PRESETS[index]
        if cols == 0:
            cols, rows = self.spin_cols.value(), self.spin_rows.value()
        return CheckerboardPattern(cols, rows)

    def _add_images_dialog(self):
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Select Calibration Images",
            "",
            IMAGE_FILTER,
        )
        if files:
            self._import_paths([Path(f) for f in files])

    def _add_folder_dialog(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Folder of Calibration Images")
        if not folder:
            return
        folder_path = Path(folder)
        paths = sorted(
            p for p in folder_path.iterdir()
            if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"}
        )
        if not paths:
            QMessageBox.information(self, "No images", f"No supported images found in {folder}")
            return
        if self.name_edit.text().strip() in ("", "UPLOADED"):
            self.name_edit.setText(sanitize_name(folder_path.name))
        self._import_paths(paths)

    def _import_paths(self, paths: List[Path]):
        pattern = self.pattern()
        self._dataset.pattern = pattern
        self._auto_pattern_attempted = False
        added = 0
        for path in paths:
            record = self._dataset.add_image(path=path, source="upload")
            record.load_image()
            if record.image is not None:
                added += 1
            else:
                self.status_message.emit(f"Could not open {path.name}: {record.message}")
        self.status_message.emit(f"Added {added} image(s); detecting checkerboards...")
        self.dataset_panel.refresh()
        if added > 0:
            self._pending_add_popup = True
        self._start_detection()

    def _start_detection(self):
        if self._detect_worker is not None and self._detect_worker.isRunning():
            return
        self._detect_worker = DetectionWorker(self._dataset, self.pattern(), self)
        self._detect_worker.progress.connect(lambda cur, total, name: self.status_message.emit(
            f"Detecting checkerboard {cur + 1}/{total}: {name}"))
        self._detect_worker.finished_with_report.connect(self._on_detection_done)
        self._detect_worker.error.connect(lambda msg: QMessageBox.critical(self, "Detection error", msg))
        self._detect_worker.start()

    def _on_detection_done(self, report):
        self._last_report = report
        self.btn_report.setEnabled(True)
        self.dataset_panel.refresh()
        self.status_message.emit(
            f"Detection complete: {report.detected_count}/{report.total_images} checkerboards found"
        )
        trigger_auto = (
            report.detected_count == 0
            and len(self._dataset.records) >= 2
            and not self._auto_pattern_attempted
        )
        if trigger_auto:
            self._auto_pattern_attempted = True
            self.status_message.emit(
                "No checkerboards detected with the current pattern — auto-detecting pattern..."
            )
            self._run_pattern_detect(rerun_detection=True)
            return
        self._maybe_show_add_popup()

    def _maybe_show_add_popup(self):
        if not self._pending_add_popup:
            return
        self._pending_add_popup = False
        self._show_add_result_popup(self._last_report)

    def _show_add_result_popup(self, report):
        if report is None:
            return
        detected = report.detected_count
        total = report.total_images
        box = QMessageBox(self)
        box.setWindowTitle("Images added")
        box.setText(
            f"Added {total} image(s); {detected} checkerboard(s) detected "
            f"with pattern {self.pattern().key()}."
        )
        if detected < total:
            box.setInformativeText(
                f"{total - detected} image(s) were not detected. Re-detect after adjusting "
                "the pattern or square settings, or close to continue."
            )
        btn_redetect = box.addButton("Re-detect", QMessageBox.AcceptRole)
        box.addButton("Close", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is btn_redetect:
            self._on_add_popup_redetect()

    def _on_add_popup_redetect(self):
        self._redetect_records([])

    def _set_pattern(self, pattern: CheckerboardPattern):
        label = pattern.key()
        index = self.pattern_combo.findText(label)
        if index >= 0:
            self.pattern_combo.setCurrentIndex(index)
        else:
            custom = self.pattern_combo.findText("Custom")
            self.pattern_combo.setCurrentIndex(custom)
            self.spin_cols.setValue(pattern.inner_cols)
            self.spin_rows.setValue(pattern.inner_rows)
        self._dataset.pattern = pattern

    def _auto_detect_pattern(self):
        if self._pattern_worker is not None and self._pattern_worker.isRunning():
            return
        images = [r.image for r in self._dataset.records if r.image is not None]
        if not images:
            QMessageBox.information(self, "No images", "Add images first.")
            return
        self._run_pattern_detect(rerun_detection=bool(self._dataset.records))

    def _run_pattern_detect(self, rerun_detection: bool):
        images = [r.image for r in self._dataset.records if r.image is not None][:6]
        if not images:
            return
        self.btn_auto_pattern.setEnabled(False)
        self._pattern_worker = PatternDetectWorker(images, self)
        self._pattern_worker.finished_with_pattern.connect(
            lambda pat: self._on_pattern_detected(pat, rerun_detection)
        )
        self._pattern_worker.error.connect(
            lambda msg: self._on_pattern_detect_error(msg)
        )
        self._pattern_worker.start()

    def _on_pattern_detected(self, pattern, rerun_detection: bool):
        self.btn_auto_pattern.setEnabled(True)
        if pattern is None:
            self.status_message.emit(
                "Could not auto-detect the pattern — select it manually from the Pattern list"
            )
            self._maybe_show_add_popup()
            return
        self._set_pattern(pattern)
        self.status_message.emit(f"Pattern auto-detected: {pattern.key()} inner corners")
        if rerun_detection:
            self._auto_pattern_attempted = True
            self._start_detection()

    def _on_pattern_detect_error(self, message: str):
        self.btn_auto_pattern.setEnabled(True)
        self.status_message.emit(f"Pattern auto-detection failed: {message}")

    def _remove_records(self, record_ids: List[str]):
        self._dataset.remove_records(record_ids)
        self.dataset_panel.refresh()

    def _redetect_records(self, record_ids: List[str]):
        records = self._dataset.records
        if record_ids:
            wanted = set(record_ids)
            records = [r for r in records if r.record_id in wanted]
        if not records:
            self.status_message.emit("No images to re-detect")
            return
        if self._redetect_worker is not None and self._redetect_worker.isRunning():
            return
        self._redetect_worker = run_redetect_with_progress(
            records, self.pattern(), self, self._on_redetect_done,
            on_error=lambda msg: QMessageBox.critical(self, "Re-detect error", msg),
        )

    def _on_redetect_done(self, detected: int, processed: int, cancelled: bool):
        self._redetect_worker = None
        self.dataset_panel.refresh()
        if cancelled:
            self.status_message.emit(f"Re-detect cancelled after {processed} image(s)")
        else:
            self.status_message.emit(
                f"Re-detected {processed} image(s) with pattern {self.pattern().key()}: "
                f"{detected} now detected"
            )

    def _clear_dataset(self):
        self._dataset.clear()
        self._last_report = None
        self.btn_report.setEnabled(False)
        self.dataset_panel.refresh()
        self.status_message.emit("Dataset cleared")

    def _start_validation(self):
        if not self._dataset.records:
            QMessageBox.information(self, "Empty dataset", "Add images before validating.")
            return
        self._validate_worker = ValidationWorker(self._dataset, self.pattern(), self)
        self._validate_worker.finished_with_report.connect(self._on_validation_done)
        self._validate_worker.error.connect(lambda msg: QMessageBox.critical(self, "Validation error", msg))
        self._validate_worker.start()

    def _on_validation_done(self, report):
        self._last_report = report
        self.btn_report.setEnabled(True)
        self.dataset_panel.refresh()
        self._persist_failures(report)
        dialog = ValidationReportDialog(report, self)
        dialog.inspect_failed.connect(self._inspect_record)
        dialog.exec()

    def _persist_failures(self, report):
        camera = sanitize_name(self.name_edit.text().strip() or "UPLOADED")
        for result in report.failed_results:
            record = self._dataset.get(result.record_id)
            if record is None:
                continue
            resolution = record.resolution_key if record.width else "unknown"
            self._store.save_failed(
                camera, resolution, record.record_id,
                record.original_path, record.image, record.message,
            )

    def _show_last_report(self):
        if self._last_report is None:
            return
        dialog = ValidationReportDialog(self._last_report, self)
        dialog.inspect_failed.connect(self._inspect_record)
        dialog.exec()

    def _inspect_record(self, result):
        record = self._dataset.get(result.record_id)
        if record is not None:
            self.dataset_panel.show_record(record)

    def _start_calibration(self):
        detected = self._dataset.detected_records()
        if len(detected) < 3:
            QMessageBox.information(
                self, "Not enough images",
                f"Need at least 3 detected images, have {len(detected)}.\nValidate the dataset first."
            )
            return

        groups = {}
        for record in detected:
            groups.setdefault(record.resolution_key, []).append(record)

        if len(groups) > 1:
            keys = list(groups.keys())
            group, ok = QInputDialog.getItem(
                self, "Multiple resolutions detected",
                "Images span several resolutions. Each must be calibrated separately. Choose a group:",
                keys, 0, False,
            )
            if not ok:
                return
            selected = groups[group]
        else:
            selected = next(iter(groups.values()))

        camera = sanitize_name(self.name_edit.text().strip() or "UPLOADED")
        resolution = (selected[0].width, selected[0].height)
        self._store.sync_records(camera, f"{resolution[0]}x{resolution[1]}", selected)

        self._engine.square_size = self.square_size_control.square_size()
        self._engine.square_height = self.square_size_control.square_height()
        self._engine.flags = self.model_control.flags
        self.dataset_panel.btn_calibrate.setEnabled(False)
        self._calib_worker = run_calibration_with_progress(
            self._engine, selected, self.pattern(), camera, resolution, self._store, self,
            on_finished=self._on_calibration_done,
            on_error=self._on_calibration_error,
        )
        self._calib_worker.progress.connect(self.status_message)

    def _on_calibration_done(self, result):
        self.dataset_panel.btn_calibrate.setEnabled(True)
        self._store.save_calibration(result)
        dialog = CalibrationResultDialog(result, self._engine, self)
        dialog.exec()
        self.status_message.emit(
            f"Calibration saved: {result.camera_name}/{result.resolution_key} (RMS {result.rms:.4f} px)"
        )

    def _on_calibration_error(self, message: str):
        self.dataset_panel.btn_calibrate.setEnabled(True)
        QMessageBox.critical(self, "Calibration error", message)

    def shutdown(self):
        if self._redetect_worker is not None:
            self._redetect_worker.cancel()
        for worker in (self._detect_worker, self._validate_worker, self._calib_worker,
                       self._pattern_worker, self._redetect_worker):
            if worker is not None and worker.isRunning():
                worker.wait(3000)
