from __future__ import annotations

from typing import List, Optional

from PySide6.QtCore import QThread, Signal

from app.core.checkerboard import CheckerboardPattern
from app.core.dataset import Dataset, ImageRecord
from app.core.validation import ValidationReport, validate_records


class DetectionWorker(QThread):
    progress = Signal(int, int, str)
    finished_with_report = Signal(object)
    error = Signal(str)

    def __init__(self, dataset: Dataset, pattern: CheckerboardPattern, parent=None):
        super().__init__(parent)
        self._dataset = dataset
        self._pattern = pattern

    def run(self):
        try:
            total = len(self._dataset.records)
            for i, record in enumerate(self._dataset.records):
                self.progress.emit(i, total, record.display_name)
                if record.image is None:
                    record.load_image()
                record.detect(self._pattern)
            self.progress.emit(total, total, "done")
            self.finished_with_report.emit(validate_records(self._dataset, self._pattern))
        except Exception as exc:
            self.error.emit(str(exc))


class ValidationWorker(QThread):
    progress = Signal(int, int, str)
    finished_with_report = Signal(object)
    error = Signal(str)

    def __init__(self, dataset: Dataset, pattern: CheckerboardPattern, parent=None):
        super().__init__(parent)
        self._dataset = dataset
        self._pattern = pattern

    def run(self):
        try:
            report = validate_records(self._dataset, self._pattern)
            self.finished_with_report.emit(report)
        except Exception as exc:
            self.error.emit(str(exc))


class CalibrationCancelled(Exception):
    """Raised internally when the user cancels a running calibration."""


class CalibrationWorker(QThread):
    progress = Signal(str)
    progress_step = Signal(int, int, str)
    finished_with_result = Signal(object)
    error = Signal(str)

    def __init__(self, engine, records: List[ImageRecord], pattern: CheckerboardPattern,
                 camera_name: str, resolution=None, store=None, parent=None):
        super().__init__(parent)
        self._engine = engine
        self._records = records
        self._pattern = pattern
        self._camera_name = camera_name
        self._resolution = resolution
        self._store = store
        self._cancelled = False

    def cancel(self):
        self._cancelled = True

    def _emit_progress(self, index: int, total: int, label: str):
        if self._cancelled:
            raise CalibrationCancelled()
        self.progress_step.emit(index, total, label)

    def run(self):
        try:
            self.progress.emit(f"Calibrating {len(self._records)} images...")
            result = self._engine.calibrate(
                self._records, self._pattern, self._camera_name, self._resolution,
                store=self._store,
                progress=self._emit_progress,
            )
            if self._cancelled:
                return
            self.progress.emit(f"Done: RMS {result.rms:.4f} px")
            self.finished_with_result.emit(result)
        except CalibrationCancelled:
            pass
        except Exception as exc:
            self.error.emit(str(exc))


class DiscoveryWorker(QThread):
    device_found = Signal(object)
    devices_ready = Signal(list)
    error = Signal(str)

    def __init__(self, manager, backend=None, parent=None):
        super().__init__(parent)
        self._manager = manager
        self._backend = backend

    def run(self):
        try:
            if self._backend is not None:
                self._manager.set_backend(self._backend)
            devices = self._manager.list_devices(
                force=True, on_found=self.device_found.emit
            )
            self.devices_ready.emit(devices)
        except Exception as exc:
            self.error.emit(str(exc))


class FormatProbeWorker(QThread):
    formats_ready = Signal(list)
    error = Signal(str)

    def __init__(self, manager, index: int, exhaustive: bool = False, parent=None):
        super().__init__(parent)
        self._manager = manager
        self._index = index
        self._exhaustive = exhaustive

    def run(self):
        try:
            formats = self._manager.supported_formats(
                self._index, exhaustive=self._exhaustive, force=True
            )
            self.formats_ready.emit(formats)
        except Exception as exc:
            self.error.emit(str(exc))


class PatternDetectWorker(QThread):
    finished_with_pattern = Signal(object)
    error = Signal(str)

    def __init__(self, images: List, parent=None):
        super().__init__(parent)
        self._images = list(images)

    def run(self):
        try:
            from app.core.checkerboard import auto_detect_pattern
            pattern = auto_detect_pattern(self._images)
            self.finished_with_pattern.emit(pattern)
        except Exception as exc:
            self.error.emit(str(exc))


class RedetectWorker(QThread):
    """Re-runs checkerboard detection on a list of records off the GUI thread."""

    progress = Signal(int, int, str)
    finished_with_counts = Signal(int, int, bool)  # detected, processed, cancelled
    error = Signal(str)

    def __init__(self, records: List[ImageRecord], pattern: CheckerboardPattern, parent=None):
        super().__init__(parent)
        self._records = list(records)
        self._pattern = pattern
        self._cancelled = False

    def cancel(self):
        self._cancelled = True

    def run(self):
        try:
            total = len(self._records)
            detected = 0
            processed = 0
            for i, record in enumerate(self._records):
                if self._cancelled:
                    break
                self.progress.emit(i, total, record.display_name)
                if record.image is None:
                    record.load_image()
                if record.detect(self._pattern).success:
                    detected += 1
                processed += 1
            self.finished_with_counts.emit(detected, processed, self._cancelled)
        except Exception as exc:
            self.error.emit(str(exc))


def run_redetect_with_progress(records, pattern, parent, on_finished, on_error=None):
    """Run a RedetectWorker in the background behind a cancelable progress dialog.

    on_finished(detected, processed, cancelled) and on_error(message) are
    invoked on the GUI thread. Returns the started worker.
    """
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QProgressDialog

    worker = RedetectWorker(records, pattern, parent)
    dialog = QProgressDialog("Re-detecting checkerboards...", "Cancel", 0, len(records), parent)
    dialog.setWindowTitle("Re-detect")
    dialog.setWindowModality(Qt.WindowModal)
    dialog.setAutoClose(False)
    dialog.setAutoReset(False)
    dialog.canceled.connect(worker.cancel)

    def on_progress(index: int, total: int, name: str):
        dialog.setValue(index + 1)
        dialog.setLabelText(f"Re-detecting {index + 1}/{total}: {name}")

    def on_done(detected: int, processed: int, cancelled: bool):
        dialog.close()
        on_finished(detected, processed, cancelled)

    def on_fail(message: str):
        dialog.close()
        if on_error is not None:
            on_error(message)

    worker.progress.connect(on_progress)
    worker.finished_with_counts.connect(on_done)
    worker.error.connect(on_fail)
    dialog.show()
    worker.start()
    return worker


def run_calibration_with_progress(engine, records, pattern, camera_name, resolution,
                                  store, parent, on_finished, on_error=None):
    """Run a CalibrationWorker in the background behind a cancelable progress dialog.

    Shows a modal progress popup (slider + Cancel) while calibration runs off
    the GUI thread. on_finished(result) and on_error(message) are invoked on
    the GUI thread. Returns the started worker.
    """
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QProgressDialog

    worker = CalibrationWorker(engine, records, pattern, camera_name, resolution, store, parent)
    dialog = QProgressDialog("Calibrating...", "Cancel", 0, max(len(records), 1), parent)
    dialog.setWindowTitle("Calibration")
    dialog.setWindowModality(Qt.WindowModal)
    dialog.setAutoClose(False)
    dialog.setAutoReset(False)
    def on_cancel():
        dialog.close()
        worker.cancel()

    dialog.canceled.connect(on_cancel)

    def on_progress(index: int, total: int, label: str):
        dialog.setRange(0, max(total, 1))
        dialog.setValue(index)
        dialog.setLabelText(label)

    def on_done(result):
        dialog.close()
        on_finished(result)

    def on_fail(message: str):
        dialog.close()
        if on_error is not None:
            on_error(message)

    worker.progress_step.connect(on_progress)
    worker.finished_with_result.connect(on_done)
    worker.error.connect(on_fail)
    dialog.show()
    worker.start()
    return worker
