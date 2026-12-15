from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pytest

from app.core.checkerboard import CheckerboardPattern
from app.core.dataset import Dataset
from app.core.storage import CalibrationStore
from app.core.validation import validate_records


def test_upload_workflow_without_camera(tmp_path, pattern, board_images):
    """Full upload workflow: import -> detect -> validate -> calibrate -> save -> reload."""
    store = CalibrationStore(tmp_path / "results")
    dataset = Dataset("uploads", pattern)

    for i, img in enumerate(board_images):
        rec = dataset.add_image(image=img, source="upload")
        rec.load_image()
        rec.detect(pattern)

    assert len(dataset.detected_records()) == len(board_images)

    report = validate_records(dataset, pattern)
    assert report.valid_for_calibration == len(board_images)
    assert report.failed_count == 0

    from app.core.calibration_engine import CalibrationEngine
    engine = CalibrationEngine()
    result = engine.calibrate(dataset.detected_records(), pattern, "UPLOADED", (1280, 960))
    assert result.rms >= 0

    store.sync_records("UPLOADED", "1280x960", dataset.detected_records())
    store.save_calibration(result)

    loaded = store.load_calibration("UPLOADED", "1280x960")
    assert loaded is not None
    assert np.allclose(loaded.K, result.K)
    assert len(store.list_images("UPLOADED", "1280x960")) == len(board_images)


def test_mixed_resolution_groups_calibrated_separately(tmp_path, pattern):
    store = CalibrationStore(tmp_path / "results")
    from app.core.synthetic import render_checkerboard_image
    from app.core.calibration_engine import CalibrationEngine

    dataset = Dataset("uploads", pattern)
    for i in range(5):
        img = render_checkerboard_image(square_px=50, seed=50 + i, canvas=(1280, 960))
        rec = dataset.add_image(image=img)
        rec.load_image()
        rec.detect(pattern)
    for i in range(5):
        img = render_checkerboard_image(square_px=25, seed=60 + i, canvas=(640, 480))
        rec = dataset.add_image(image=img)
        rec.load_image()
        rec.detect(pattern)

    report = validate_records(dataset, pattern)
    assert len(report.resolution_groups) == 2

    engine = CalibrationEngine()
    groups = dataset.resolution_groups()
    results = {}
    for (w, h), records in groups.items():
        detected = [r for r in records if r.is_detected]
        if len(detected) >= 3:
            results[(w, h)] = engine.calibrate(detected, pattern, "GROUPED", (w, h))
    assert len(results) == 2
    assert results[(1280, 960)].resolution_key == "1280x960"
    assert results[(640, 480)].resolution_key == "640x480"

    for key, result in results.items():
        store.save_calibration(result)
    entries = store.list_datasets()
    assert len(entries) == 2


def test_failed_images_not_silently_discarded(tmp_path, pattern):
    store = CalibrationStore(tmp_path / "results")
    from app.core.synthetic import render_checkerboard_image

    dataset = Dataset("uploads", pattern)
    good = render_checkerboard_image(seed=70)
    blank = np.full((960, 1280), 128, np.uint8)
    for img in [good, blank, good.copy()]:
        rec = dataset.add_image(image=img)
        rec.load_image()
        rec.detect(pattern)

    report = validate_records(dataset, pattern)
    assert report.failed_count == 1
    assert report.duplicate_count + report.near_duplicate_count >= 1
    assert len(report.failed_results) == 1

    failed_rec = dataset.failed_records()[0]
    store.save_failed("UPLOADED", failed_rec.resolution_key, failed_rec.record_id,
                      None, failed_rec.image, failed_rec.message)
    failed_dir = store.dataset_dir("UPLOADED", failed_rec.resolution_key) / "failed"
    assert any(p.name.startswith("img_") for p in failed_dir.iterdir())


@pytest.mark.gui
def test_main_window_smoke(tmp_path):
    from PySide6.QtWidgets import QApplication
    from app.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    window = MainWindow(tmp_path / "results")
    window.show()

    assert window.stack.count() == 4
    for index in range(4):
        window.source_combo.setCurrentIndex(index)
        app.processEvents()
    window.source_combo.setCurrentIndex(0)
    app.processEvents()

    window.upload_panel.name_edit.setText("SMOKE")
    window.close()
    app.processEvents()


@pytest.mark.gui
def test_dataset_panel_and_viewer(tmp_path, pattern, board_images):
    from PySide6.QtWidgets import QApplication
    from app.widgets.dataset_panel import DatasetPanel
    from app.core.storage import CalibrationStore

    app = QApplication.instance() or QApplication([])
    store = CalibrationStore(tmp_path / "results")
    panel = DatasetPanel("test")
    dataset = Dataset("t", pattern)
    for img in board_images[:4]:
        rec = dataset.add_image(image=img)
        rec.load_image()
        rec.detect(pattern)
    panel.set_dataset(dataset)
    assert panel.table.rowCount() == 4
    panel.viewer.set_records(dataset.records, 1)
    assert panel.viewer.current_record() is dataset.records[1]
    panel.viewer.next_image()
    assert panel.viewer.current_record() is dataset.records[2]
    panel.viewer.previous_image()
    assert panel.viewer.current_record() is dataset.records[1]


@pytest.mark.gui
def test_coverage_widget(tmp_path, pattern, board_images):
    from PySide6.QtWidgets import QApplication
    from app.widgets.coverage_widget import CoverageWidget
    from app.core.dataset import Dataset

    app = QApplication.instance() or QApplication([])
    widget = CoverageWidget()
    dataset = Dataset("t", pattern)
    for img in board_images[:3]:
        rec = dataset.add_image(image=img)
        rec.load_image()
        rec.detect(pattern)
    widget.set_records(dataset.detected_records())
    stats = widget.coverage_stats()
    assert stats["coverage_fraction"] > 0
    assert len(dataset.detected_records()) == 3


@pytest.mark.gui
def test_validation_dialog(tmp_path, pattern, board_images):
    from PySide6.QtWidgets import QApplication
    from app.widgets.validation_dialog import ValidationReportDialog
    from app.core.dataset import Dataset
    from app.core.validation import validate_records

    app = QApplication.instance() or QApplication([])
    dataset = Dataset("t", pattern)
    blank = np.full((960, 1280), 128, np.uint8)
    for img in board_images[:2] + [blank]:
        rec = dataset.add_image(image=img)
        rec.load_image()
        rec.detect(pattern)
    report = validate_records(dataset, pattern)
    dialog = ValidationReportDialog(report)
    assert dialog.failures_table.rowCount() == 1
    assert dialog.summary.toPlainText()


@pytest.mark.gui
def test_app_startup_without_camera(tmp_path, monkeypatch):
    """The application must open normally and stay responsive with no camera."""
    import time
    import app.core.camera_manager as cm
    from PySide6.QtWidgets import QApplication
    from app.main_window import MainWindow

    monkeypatch.setattr(
        cm.CameraManager, "list_devices",
        lambda self, force=False, on_found=None: [],
    )

    app = QApplication.instance() or QApplication([])
    window = MainWindow(tmp_path / "results")
    window.show()

    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        app.processEvents()
        worker = window.camera_panel._discovery_worker
        if worker is None or not worker.isRunning():
            break
        time.sleep(0.02)

    assert window.isVisible()
    assert window.camera_panel.device_combo.currentData() == -1
    assert "No camera" in window.camera_panel.device_combo.currentText()
    assert not window.camera_panel.busy_bar.isVisible()
    window.close()
    app.processEvents()


@pytest.mark.gui
def test_upload_mode_works_without_camera(tmp_path, monkeypatch, pattern, board_images):
    """Upload Images mode must be fully functional when no camera exists."""
    import app.core.camera_manager as cm
    from PySide6.QtWidgets import QApplication
    from app.main_window import MainWindow
    from app.core.validation import validate_records

    monkeypatch.setattr(
        cm.CameraManager, "list_devices",
        lambda self, force=False, on_found=None: [],
    )

    app = QApplication.instance() or QApplication([])
    window = MainWindow(tmp_path / "results")
    window.show()
    app.processEvents()

    window.source_combo.setCurrentIndex(1)
    app.processEvents()
    panel = window.upload_panel

    panel.pattern_combo.setCurrentIndex(panel.pattern_combo.findText("Custom"))
    panel.spin_cols.setValue(pattern.inner_cols)
    panel.spin_rows.setValue(pattern.inner_rows)

    for img in board_images[:4]:
        rec = panel._dataset.add_image(image=img, source="upload")
        rec.load_image()
        rec.detect(panel.pattern())
    panel.dataset_panel.refresh()

    report = validate_records(panel._dataset, panel.pattern())
    assert report.detected_count == 4
    assert report.failed_count == 0
    assert panel.dataset_panel.table.rowCount() == 4

    window.close()
    app.processEvents()


@pytest.mark.gui
def test_camera_panel_init_does_not_block(tmp_path, monkeypatch):
    """Discovery must run in the background; constructing the panel returns immediately."""
    import time
    import app.core.camera_manager as cm
    from PySide6.QtWidgets import QApplication
    from app.core.storage import CalibrationStore
    from app.widgets.camera_panel import CameraPanel

    def slow_list_devices(self, force=False, on_found=None):
        time.sleep(2.0)
        return []

    monkeypatch.setattr(cm.CameraManager, "list_devices", slow_list_devices)

    app = QApplication.instance() or QApplication([])
    start = time.monotonic()
    panel = CameraPanel(CalibrationStore(tmp_path / "results"))
    elapsed = time.monotonic() - start
    assert elapsed < 1.0, f"CameraPanel construction blocked for {elapsed:.2f}s"
    assert panel._discovery_worker is not None and panel._discovery_worker.isRunning()
    assert not panel.busy_bar.isHidden()
    panel.shutdown()
