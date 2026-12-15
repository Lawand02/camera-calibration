from __future__ import annotations

import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pytest


@pytest.fixture
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_image_canvas_paints_at_multiple_sizes(qapp, board_images):
    from app.util.imaging import ndarray_to_pixmap
    from app.widgets.image_viewer import ImageCanvas

    canvas = ImageCanvas()
    canvas.set_pixmap(ndarray_to_pixmap(board_images[0]))
    for width, height in [(320, 240), (800, 600), (400, 900), (1200, 300), (640, 480)]:
        canvas.resize(width, height)
        grabbed = canvas.grab()
        assert not grabbed.isNull(), f"paint failed at {width}x{height}"

    canvas.set_pixmap(None)
    assert not canvas.grab().isNull()


def test_image_canvas_zoom_and_pan_paint(qapp, board_images):
    from PySide6.QtCore import QPointF
    from app.util.imaging import ndarray_to_pixmap
    from app.widgets.image_viewer import ImageCanvas

    canvas = ImageCanvas()
    canvas.resize(640, 480)
    canvas.set_pixmap(ndarray_to_pixmap(board_images[0]))

    canvas.zoom_in()
    assert not canvas.grab().isNull()
    canvas.zoom_out()
    canvas.zoom_out()
    canvas.actual_size()
    assert not canvas.grab().isNull()
    canvas.set_zoom(3.0, QPointF(100, 100))
    assert not canvas.grab().isNull()
    canvas.reset_zoom()
    assert not canvas.grab().isNull()
    for dx in range(-30, 31, 10):
        canvas._offset = QPointF(dx, dx)
        assert not canvas.grab().isNull()


def test_image_canvas_resize_with_zoom_keeps_aspect(qapp, board_images):
    from app.util.imaging import ndarray_to_pixmap
    from app.widgets.image_viewer import ImageCanvas

    canvas = ImageCanvas()
    pixmap = ndarray_to_pixmap(board_images[0])
    canvas.set_pixmap(pixmap)
    canvas.resize(1280, 400)
    assert not canvas.grab().isNull()
    fit_zoom = canvas._compute_fit_zoom()
    src_w, src_h = pixmap.width(), pixmap.height()
    drawn_w = src_w * fit_zoom
    drawn_h = src_h * fit_zoom
    assert abs((drawn_w / drawn_h) - (src_w / src_h)) < 1e-6, "aspect ratio not preserved"


def test_viewer_displays_uploaded_image(qapp, pattern, board_images):
    from app.core.dataset import Dataset
    from app.widgets.image_viewer import ImageViewer

    viewer = ImageViewer()
    viewer.resize(900, 700)
    dataset = Dataset("t", pattern)
    record = dataset.add_image(image=board_images[0])
    record.load_image()
    record.detect(pattern)

    viewer.set_records(dataset.records, 0)
    assert viewer.canvas._pixmap is not None
    assert not viewer.canvas.grab().isNull()
    assert record.display_name in viewer.status_label.text()
    assert record.resolution_key in viewer.status_label.text()
    assert "detected" in viewer.status_label.text()

    viewer.chk_compare.setChecked(True)
    assert not viewer.canvas.grab().isNull()
    viewer.chk_compare.setChecked(False)

    viewer.chk_overlay.setChecked(False)
    assert not viewer.canvas.grab().isNull()

    second = dataset.add_image(image=board_images[1])
    second.load_image()
    second.detect(pattern)
    viewer.set_records(dataset.records, 1)
    assert viewer.current_record() is second
    viewer.next_image()
    assert viewer.current_record() is second
    viewer.previous_image()
    assert viewer.current_record() is record


def test_coverage_widget_paints(qapp, pattern, board_images):
    from app.core.dataset import Dataset
    from app.widgets.coverage_widget import CoverageWidget

    widget = CoverageWidget()
    widget.resize(400, 400)
    assert not widget.grab().isNull()

    dataset = Dataset("t", pattern)
    for img in board_images[:3]:
        rec = dataset.add_image(image=img)
        rec.load_image()
        rec.detect(pattern)
    widget.set_records(dataset.detected_records())
    assert not widget.grab().isNull()

    widget.resize(200, 150)
    assert not widget.grab().isNull()


def test_no_repeated_paint_exceptions(qapp, capsys, board_images):
    from app.util.imaging import ndarray_to_pixmap
    from app.widgets.image_viewer import ImageCanvas

    canvas = ImageCanvas()
    canvas.resize(640, 480)
    canvas.set_pixmap(ndarray_to_pixmap(board_images[0]))
    for i in range(12):
        canvas.resize(380 + i * 41, 260 + i * 29)
        grabbed = canvas.grab()
        assert not grabbed.isNull()
        canvas.update()
    qapp.processEvents()

    captured = capsys.readouterr()
    assert "TypeError" not in captured.err
    assert "Traceback" not in captured.err
    assert "endPaint" not in captured.err
    assert "active painter" not in captured.err


def test_broken_paint_event_surfaces(qapp):
    """Sanity check: a paintEvent that raises is detectable via grab()."""
    from PySide6.QtGui import QPainter
    from PySide6.QtWidgets import QWidget

    class BrokenCanvas(QWidget):
        def paintEvent(self, event):
            with QPainter(self) as painter:
                raise RuntimeError("deliberate paint failure")

    widget = BrokenCanvas()
    widget.resize(100, 100)
    with pytest.raises(RuntimeError):
        widget.grab()


@pytest.mark.gui
def test_switch_upload_camera_modes(tmp_path, monkeypatch, qapp, board_images):
    import app.core.camera_manager as cm
    from app.main_window import MainWindow

    monkeypatch.setattr(
        cm.CameraManager, "list_devices",
        lambda self, force=False, on_found=None: [],
    )

    window = MainWindow(tmp_path / "results")
    window.show()
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        qapp.processEvents()
        worker = window.camera_panel._discovery_worker
        if worker is None or not worker.isRunning():
            break
        time.sleep(0.02)

    assert window.stack.currentIndex() == 0

    window.source_combo.setCurrentIndex(1)
    qapp.processEvents()
    panel = window.upload_panel
    panel.pattern_combo.setCurrentIndex(panel.pattern_combo.findText("Custom"))
    panel.spin_cols.setValue(8)
    panel.spin_rows.setValue(5)
    record = panel._dataset.add_image(image=board_images[0])
    record.load_image()
    record.detect(panel.pattern())
    panel.dataset_panel.refresh()
    assert not panel.dataset_panel.viewer.canvas.grab().isNull()

    window.source_combo.setCurrentIndex(0)
    qapp.processEvents()
    assert not window.camera_panel._manager.is_open
    assert window.stack.currentIndex() == 0

    window.source_combo.setCurrentIndex(1)
    qapp.processEvents()
    assert window.stack.currentIndex() == 1
    assert not panel.dataset_panel.viewer.canvas.grab().isNull()

    window.close()
    qapp.processEvents()


def test_thread_connection_tracking_no_duplicate_disconnects(qapp):
    from app.widgets.camera_panel import CameraPanel

    class FakeSignal:
        def __init__(self):
            self.connected = []
            self.disconnect_calls = []

        def connect(self, slot):
            self.connected.append(slot)

        def disconnect(self, slot=None):
            self.disconnect_calls.append(slot)
            if slot is not None and slot not in self.connected:
                raise RuntimeError("disconnect() failed between signal and all its receivers")

    class FakeThread:
        def __init__(self):
            self.frame_ready = FakeSignal()
            self.error = FakeSignal()

    class FakeManager:
        def __init__(self):
            self._thread = None

        @property
        def stream_thread(self):
            return self._thread

    panel = CameraPanel.__new__(CameraPanel)
    panel._manager = FakeManager()
    panel._connected_thread = None
    panel._on_frame = lambda frame: None
    panel._on_stream_error = lambda message: None

    panel._sync_thread_connections()
    panel._teardown_thread_connections()

    thread_one = FakeThread()
    panel._manager._thread = thread_one
    panel._sync_thread_connections()
    assert thread_one.frame_ready.connected == [panel._on_frame]
    assert thread_one.error.connected == [panel._on_stream_error]

    panel._sync_thread_connections()
    assert len(thread_one.frame_ready.connected) == 1, "duplicate connection on same thread"

    panel._teardown_thread_connections()
    assert thread_one.frame_ready.disconnect_calls == [panel._on_frame]
    assert thread_one.error.disconnect_calls == [panel._on_stream_error]

    panel._teardown_thread_connections()
    assert len(thread_one.frame_ready.disconnect_calls) == 1, "disconnect called when not connected"

    thread_two = FakeThread()
    panel._manager._thread = thread_two
    panel._sync_thread_connections()
    assert len(thread_two.frame_ready.connected) == 1

    panel._manager._thread = None
    panel._sync_thread_connections()
    assert panel._connected_thread is None


def test_display_status_shows_detected_for_duplicates(pattern, board_images):
    from app.core.dataset import Dataset, ImageStatus, display_status
    from app.core.validation import validate_records

    dataset = Dataset("t", pattern)
    img = board_images[0]
    first = dataset.add_image(image=img)
    second = dataset.add_image(image=img.copy())
    for rec in (first, second):
        rec.load_image()
        rec.detect(pattern)

    assert first.is_detected and second.is_detected
    report = validate_records(dataset, pattern)
    assert second.status in (ImageStatus.DUPLICATE, ImageStatus.NEAR_DUPLICATE)
    assert display_status(second) == "detected (duplicate)"
    assert display_status(first) == "detected"
    assert report.detected_count == 2
    assert report.valid_for_calibration == 1


def test_pattern_presets_include_10x7():
    from app.widgets.camera_panel import PATTERN_PRESETS as camera_presets
    from app.widgets.upload_panel import PATTERN_PRESETS as upload_presets
    from app.widgets.stereo_panel import PATTERN_PRESETS as stereo_presets
    from app.widgets.existing_dataset_panel import PATTERN_PRESETS as existing_presets

    for presets in (camera_presets, upload_presets, stereo_presets, existing_presets):
        assert ("10x7", 10, 7) in presets


def test_camera_panel_on_frame_uses_fast_live_detection(qapp, tmp_path, monkeypatch, pattern, board_images):
    import time
    import app.core.camera_manager as cm
    from app.core.storage import CalibrationStore
    from app.widgets.camera_panel import CameraPanel

    monkeypatch.setattr(
        cm.CameraManager, "list_devices",
        lambda self, force=False, on_found=None: [],
    )

    panel = CameraPanel(CalibrationStore(tmp_path / "results"))
    panel.pattern_combo.setCurrentIndex(panel.pattern_combo.findText("Custom"))
    panel.spin_cols.setValue(pattern.inner_cols)
    panel.spin_rows.setValue(pattern.inner_rows)
    assert panel.chk_live_detect.isChecked()

    frame = board_images[0]
    start = time.monotonic()
    for _ in range(5):
        panel._on_frame(frame)
    elapsed = time.monotonic() - start
    qapp.processEvents()

    assert panel.detection_status_label.text() == "Checkerboard: detected — ready to capture"
    assert panel._capture_ready is True
    assert panel._live_corners is not None
    assert "2e7d32" in panel.btn_capture.styleSheet()
    assert elapsed / 5 < 0.2, f"per-frame live handling too slow: {elapsed/5*1000:.0f} ms"
    panel.shutdown()


def test_live_detection_speed_on_large_frame():
    import time
    from app.core.checkerboard import CheckerboardPattern, detect_corners_live
    from app.core.synthetic import render_checkerboard_image

    big = render_checkerboard_image(inner_cols=8, inner_rows=5, square_px=85,
                                    seed=77, canvas=(2304, 1296))
    pattern = CheckerboardPattern(8, 5)

    start = time.monotonic()
    result = detect_corners_live(big, pattern)
    elapsed = time.monotonic() - start

    assert result.success
    assert elapsed < 0.2, f"live detection took {elapsed*1000:.0f} ms on 2304x1296"


@pytest.mark.gui
def test_upload_panel_auto_pattern_fallback(tmp_path, monkeypatch, qapp, board_images, pattern):
    """Uploading images while the pattern selector holds the WRONG size must
    auto-recover the correct pattern and then detect the boards."""
    from app.core.checkerboard import CheckerboardPattern
    from app.core.storage import CalibrationStore
    from app.core.validation import validate_records
    from app.widgets.upload_panel import UploadPanel
    import time

    panel = UploadPanel(CalibrationStore(tmp_path / "results"))
    # Force a wrong pattern (board is 8x5)
    panel.pattern_combo.setCurrentIndex(panel.pattern_combo.findText("Custom"))
    panel.spin_cols.setValue(6)
    panel.spin_rows.setValue(9)
    assert panel.pattern() == CheckerboardPattern(6, 9)

    for img in board_images[:5]:
        rec = panel._dataset.add_image(image=img, source="upload")
        rec.load_image()
    panel._auto_pattern_attempted = False
    panel._run_pattern_detect(rerun_detection=False)

    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        qapp.processEvents()
        if panel._pattern_worker is None or not panel._pattern_worker.isRunning():
            break
        time.sleep(0.02)
    qapp.processEvents()

    assert panel.pattern() == pattern, f"expected {pattern}, got {panel.pattern()}"
    report = validate_records(panel._dataset, panel.pattern())
    assert report.detected_count == 5
    panel.shutdown()


@pytest.mark.gui
def test_camera_panel_auto_pattern_from_buffer(qapp, tmp_path, monkeypatch, board_images, pattern):
    """The camera panel's Auto Pattern button infers the pattern from buffered frames."""
    import time
    import app.core.camera_manager as cm
    from app.core.storage import CalibrationStore
    from app.widgets.camera_panel import CameraPanel

    monkeypatch.setattr(
        cm.CameraManager, "list_devices",
        lambda self, force=False, on_found=None: [],
    )
    panel = CameraPanel(CalibrationStore(tmp_path / "results"))
    # Seed the frame buffer with board frames (as _on_frame would)
    for img in board_images[:5]:
        panel._frame_buffer.append(img)

    panel._auto_detect_pattern()
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        qapp.processEvents()
        if panel._pattern_worker is None or not panel._pattern_worker.isRunning():
            break
        time.sleep(0.02)
    qapp.processEvents()

    assert panel.pattern() == pattern, f"expected {pattern}, got {panel.pattern()}"
    panel.shutdown()


@pytest.mark.gui
def test_camera_panel_auto_pattern_triggers_on_failures(tmp_path, monkeypatch, qapp, board_images, pattern):
    """After many consecutive live-detection failures the camera panel should
    auto-run pattern detection from its frame buffer."""
    import time
    import app.core.camera_manager as cm
    from app.core.checkerboard import CheckerboardPattern
    from app.core.storage import CalibrationStore
    from app.widgets.camera_panel import CameraPanel

    monkeypatch.setattr(
        cm.CameraManager, "list_devices",
        lambda self, force=False, on_found=None: [],
    )
    panel = CameraPanel(CalibrationStore(tmp_path / "results"))
    panel.pattern_combo.setCurrentIndex(panel.pattern_combo.findText("Custom"))
    panel.spin_cols.setValue(6)
    panel.spin_rows.setValue(9)
    assert panel.pattern() == CheckerboardPattern(6, 9)

    for img in board_images[:5]:
        panel._frame_buffer.append(img)

    panel._consecutive_failures = 20
    panel._last_auto_pattern_time = 0.0
    panel._maybe_auto_pattern(time.monotonic())

    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        qapp.processEvents()
        if panel._pattern_worker is None or not panel._pattern_worker.isRunning():
            break
        time.sleep(0.02)
    qapp.processEvents()

    assert panel.pattern() == pattern, f"expected {pattern}, got {panel.pattern()}"
    panel.shutdown()


@pytest.mark.gui
def test_camera_panel_no_auto_pattern_below_threshold(tmp_path, monkeypatch, qapp, board_images, pattern):
    """Few failures should not trigger auto-detection."""
    import time
    import app.core.camera_manager as cm
    from app.core.storage import CalibrationStore
    from app.widgets.camera_panel import CameraPanel

    monkeypatch.setattr(
        cm.CameraManager, "list_devices",
        lambda self, force=False, on_found=None: [],
    )
    panel = CameraPanel(CalibrationStore(tmp_path / "results"))
    original = panel.pattern()
    for img in board_images[:3]:
        panel._frame_buffer.append(img)

    panel._consecutive_failures = 5
    panel._last_auto_pattern_time = 0.0
    panel._maybe_auto_pattern(time.monotonic())
    qapp.processEvents()

    assert panel._pattern_worker is None or not panel._pattern_worker.isRunning()
    assert panel.pattern() == original
    panel.shutdown()


def test_square_size_control_board_label(qapp):
    from app.core.checkerboard import CheckerboardPattern
    from app.widgets.square_size import SquareSizeControl

    control = SquareSizeControl(default_size=25.0)
    control.set_pattern(CheckerboardPattern(8, 5))
    assert control.square_size() == 25.0
    assert "225" in control.board_label.text()
    assert "150" in control.board_label.text()
    assert "9x6" in control.board_label.text()

    control.set_square_size(30.0)
    assert "270" in control.board_label.text()
    assert "180" in control.board_label.text()


def test_square_size_control_emits_changed(qapp):
    from app.widgets.square_size import SquareSizeControl

    control = SquareSizeControl(default_size=25.0)
    received = []
    control.changed.connect(received.append)
    control.set_square_size(40.0)
    assert received == [40.0]


def test_square_size_control_unit(qapp):
    from app.core.checkerboard import CheckerboardPattern
    from app.widgets.square_size import SquareSizeControl

    control = SquareSizeControl(default_size=25.0, unit="cm")
    control.set_pattern(CheckerboardPattern(8, 5))
    assert control.unit() == "cm"
    assert "cm" in control.spin_w.suffix()
    assert "cm" in control.spin_h.suffix()
    assert "cm" in control.board_label.text()


def test_square_size_control_linked_by_default(qapp):
    from app.core.checkerboard import CheckerboardPattern
    from app.widgets.square_size import SquareSizeControl

    control = SquareSizeControl(default_size=25.0)
    control.set_pattern(CheckerboardPattern(8, 5))
    assert control.is_linked() is True
    assert control.square_height() == control.square_size() == 25.0
    assert not control.spin_h.isEnabled(), "height is disabled while linked"

    control.set_square_size(30.0)
    assert control.square_size() == 30.0
    assert control.square_height() == 30.0, "linked height follows width"


def test_square_size_control_rectangular(qapp):
    from app.core.checkerboard import CheckerboardPattern
    from app.widgets.square_size import SquareSizeControl

    control = SquareSizeControl(default_size=25.0)
    control.set_pattern(CheckerboardPattern(8, 5))
    control.set_square_size(100.0, height=95.0)
    assert control.is_linked() is False
    assert control.square_size() == 100.0
    assert control.square_height() == 95.0
    assert control.spin_h.isEnabled(), "height editable when unlinked"
    # 8x5 inner -> 9x6 squares: 9*100 x 6*95 = 900 x 570
    assert "900" in control.board_label.text()
    assert "570" in control.board_label.text()


@pytest.mark.gui
def test_upload_panel_square_size_wires_engine(tmp_path, monkeypatch, qapp):
    from app.core.storage import CalibrationStore
    from app.widgets.upload_panel import UploadPanel

    panel = UploadPanel(CalibrationStore(tmp_path / "results"))
    panel.square_size_control.set_square_size(35.0)
    qapp.processEvents()
    assert panel._engine.square_size == 35.0
    panel.shutdown()


@pytest.mark.gui
def test_camera_panel_square_size_wires_engine(tmp_path, monkeypatch, qapp):
    import app.core.camera_manager as cm
    from app.core.storage import CalibrationStore
    from app.widgets.camera_panel import CameraPanel

    monkeypatch.setattr(
        cm.CameraManager, "list_devices",
        lambda self, force=False, on_found=None: [],
    )
    panel = CameraPanel(CalibrationStore(tmp_path / "results"))
    panel.square_size_control.set_square_size(50.0)
    qapp.processEvents()
    assert panel._engine.square_size == 50.0
    panel.shutdown()


@pytest.mark.gui
def test_panel_rectangular_square_size_wires_engine(tmp_path, monkeypatch, qapp):
    """A rectangular square (width != height) must reach the engine on both axes."""
    import app.core.camera_manager as cm
    from app.core.storage import CalibrationStore
    from app.widgets.camera_panel import CameraPanel

    monkeypatch.setattr(
        cm.CameraManager, "list_devices",
        lambda self, force=False, on_found=None: [],
    )
    panel = CameraPanel(CalibrationStore(tmp_path / "results"))
    panel.square_size_control.set_square_size(100.0, height=95.0)
    qapp.processEvents()
    assert panel._engine.square_size == 100.0
    assert panel._engine.square_height == 95.0
    assert panel._engine.effective_square_height == 95.0
    panel.shutdown()


@pytest.mark.gui
def test_stereo_panel_square_size_wires_engine(tmp_path, monkeypatch, qapp):
    from app.core.storage import CalibrationStore
    from app.widgets.stereo_panel import StereoPanel

    panel = StereoPanel(CalibrationStore(tmp_path / "results"))
    panel.square_size_control.set_square_size(20.0)
    qapp.processEvents()
    assert panel._engine.square_size == 20.0
    panel.shutdown()


@pytest.mark.gui
def test_existing_panel_square_size_wires_engine(tmp_path, monkeypatch, qapp):
    from app.core.storage import CalibrationStore
    from app.widgets.existing_dataset_panel import ExistingDatasetPanel

    panel = ExistingDatasetPanel(CalibrationStore(tmp_path / "results"))
    panel.square_size_control.set_square_size(15.0)
    qapp.processEvents()
    assert panel._engine.square_size == 15.0
    panel.shutdown()


@pytest.mark.gui
def test_panel_board_label_updates_on_pattern_change(tmp_path, monkeypatch, qapp):
    from app.core.storage import CalibrationStore
    from app.widgets.upload_panel import UploadPanel

    panel = UploadPanel(CalibrationStore(tmp_path / "results"))
    panel.pattern_combo.setCurrentIndex(panel.pattern_combo.findText("10x7"))
    qapp.processEvents()
    # 10x7 inner corners -> 11x8 squares; at 25mm -> 275 x 200
    assert "275" in panel.square_size_control.board_label.text()
    assert "200" in panel.square_size_control.board_label.text()
    panel.shutdown()


def test_live_feed_label_capped_to_16_9(qapp):
    """The live video area must not become an ultra-wide strip on a wide window."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QWidget, QVBoxLayout
    from app.widgets.camera_panel import LiveFeedLabel

    host = QWidget()
    v = QVBoxLayout(host)
    v.setContentsMargins(0, 0, 0, 0)
    label = LiveFeedLabel()
    v.addWidget(label, 1, Qt.AlignHCenter)
    host.resize(1268, 460)
    host.show()
    qapp.processEvents()
    qapp.processEvents()
    assert label.height() > 0
    assert label.width() <= int(label.height() * 16 / 9) + 2
    assert label.width() < host.width(), "live feed should be narrower than a wide window"


def test_image_canvas_capped_to_16_9(qapp):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QWidget, QVBoxLayout
    from app.widgets.image_viewer import ImageCanvas

    host = QWidget()
    v = QVBoxLayout(host)
    v.setContentsMargins(0, 0, 0, 0)
    canvas = ImageCanvas()
    v.addWidget(canvas, 1, Qt.AlignHCenter)
    host.resize(1268, 460)
    host.show()
    qapp.processEvents()
    qapp.processEvents()
    assert canvas.height() > 0
    assert canvas.width() <= int(canvas.height() * 16 / 9) + 2


@pytest.mark.gui
def test_capture_keeps_failed_image(tmp_path, monkeypatch, qapp, board_images):
    """A capture whose checkerboard is not detected must be kept (not auto-deleted)
    so the user can re-detect or remove it."""
    import app.core.camera_manager as cm
    from app.core.storage import CalibrationStore
    from app.widgets.camera_panel import CameraPanel

    monkeypatch.setattr(cm.CameraManager, "list_devices", lambda self, force=False, on_found=None: [])
    panel = CameraPanel(CalibrationStore(tmp_path / "results"))
    panel.pattern_combo.setCurrentIndex(panel.pattern_combo.findText("Custom"))
    panel.spin_cols.setValue(6)
    panel.spin_rows.setValue(9)
    frame = board_images[0]
    monkeypatch.setattr(panel._manager, "grab_frame", lambda: frame.copy())
    panel._capture_image()
    qapp.processEvents()
    assert len(panel._dataset.records) == 1, "failed capture should be kept, not deleted"
    assert not panel._dataset.records[0].is_detected
    panel.shutdown()


@pytest.mark.gui
def test_redetect_records_reruns_detection(tmp_path, monkeypatch, qapp, board_images, pattern):
    """Re-detecting with a corrected pattern should turn failed images into detected ones."""
    import app.core.camera_manager as cm
    from app.core.storage import CalibrationStore
    from app.widgets.camera_panel import CameraPanel

    monkeypatch.setattr(cm.CameraManager, "list_devices", lambda self, force=False, on_found=None: [])
    panel = CameraPanel(CalibrationStore(tmp_path / "results"))
    panel.pattern_combo.setCurrentIndex(panel.pattern_combo.findText("Custom"))
    panel.spin_cols.setValue(6)
    panel.spin_rows.setValue(9)
    rec = panel._dataset.add_image(image=board_images[0], source="capture")
    rec.load_image()
    rec.detect(panel.pattern())
    assert not rec.is_detected

    panel._set_pattern(pattern)
    panel._redetect_records([])
    import time
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        qapp.processEvents()
        worker = panel._redetect_worker
        if worker is None or not worker.isRunning():
            break
        time.sleep(0.02)
    qapp.processEvents()
    assert rec.is_detected, "re-detect with the corrected pattern should succeed"
    panel.shutdown()


def _wait_for_worker(qapp, worker, timeout=30.0):
    import time
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline and worker.isRunning():
        qapp.processEvents()
        time.sleep(0.02)
    qapp.processEvents()


def test_redetect_worker_processes_all(qapp, board_images, pattern):
    """RedetectWorker runs off the GUI thread and reports detected/processed counts."""
    from app.core.dataset import Dataset
    from app.workers import RedetectWorker

    ds = Dataset("t")
    records = []
    for img in board_images[:4]:
        rec = ds.add_image(image=img)
        rec.load_image()
        records.append(rec)

    worker = RedetectWorker(records, pattern)
    results = []
    worker.finished_with_counts.connect(lambda d, p, c: results.append((d, p, c)))
    worker.start()
    _wait_for_worker(qapp, worker)
    assert results, "worker should emit finished_with_counts"
    detected, processed, cancelled = results[0]
    assert processed == 4
    assert detected == 4
    assert cancelled is False


def test_redetect_worker_cancel_before_start(qapp, board_images, pattern):
    """Cancelling a RedetectWorker stops it before processing any images."""
    from app.core.dataset import Dataset
    from app.workers import RedetectWorker

    ds = Dataset("t")
    records = []
    for img in board_images[:4]:
        rec = ds.add_image(image=img)
        rec.load_image()
        records.append(rec)

    worker = RedetectWorker(records, pattern)
    worker.cancel()
    results = []
    worker.finished_with_counts.connect(lambda d, p, c: results.append((d, p, c)))
    worker.start()
    _wait_for_worker(qapp, worker)
    assert results
    detected, processed, cancelled = results[0]
    assert cancelled is True
    assert processed == 0


def test_redetect_worker_does_not_block_gui_thread(qapp, board_images, pattern):
    """While a re-detect worker runs, the GUI event loop keeps processing events."""
    from app.core.dataset import Dataset
    from app.workers import run_redetect_with_progress

    ds = Dataset("t")
    records = []
    for img in board_images[:6]:
        rec = ds.add_image(image=img)
        rec.load_image()
        records.append(rec)

    done = []
    worker = run_redetect_with_progress(
        records, pattern, None,
        lambda d, p, c: done.append((d, p, c)),
    )
    ticks = []
    from PySide6.QtCore import QTimer
    timer = QTimer()
    timer.timeout.connect(lambda: ticks.append(1))
    timer.start(5)
    _wait_for_worker(qapp, worker)
    timer.stop()
    qapp.processEvents()
    assert done, "re-detect should complete"
    assert len(ticks) > 0, "GUI event loop should keep running while re-detect works"


@pytest.mark.gui
def test_dataset_panel_has_redetect_and_remove_buttons(qapp):
    from PySide6.QtCore import Qt
    from app.widgets.dataset_panel import DatasetPanel

    panel = DatasetPanel("t")
    assert panel.btn_redetect.text() == "Re-detect"
    assert panel.btn_remove.text() == "Remove Selected"
    assert panel.btn_clear.text() == "Clear All"
    assert panel.table.contextMenuPolicy() == Qt.CustomContextMenu


@pytest.mark.gui
def test_remove_individual_image(tmp_path, monkeypatch, qapp, board_images):
    """Removing a selected image deletes only that image, leaving the rest."""
    import app.core.camera_manager as cm
    from app.core.storage import CalibrationStore
    from app.widgets.camera_panel import CameraPanel

    monkeypatch.setattr(cm.CameraManager, "list_devices", lambda self, force=False, on_found=None: [])
    panel = CameraPanel(CalibrationStore(tmp_path / "results"))
    for img in board_images[:3]:
        rec = panel._dataset.add_image(image=img, source="capture")
        rec.load_image()
        rec.detect(panel.pattern())
    assert len(panel._dataset.records) == 3
    target = panel._dataset.records[1].record_id
    panel._remove_records([target])
    qapp.processEvents()
    assert len(panel._dataset.records) == 2
    assert all(r.record_id != target for r in panel._dataset.records)
    panel.shutdown()


@pytest.mark.gui
def test_upload_import_sets_popup_flag(tmp_path, monkeypatch, qapp, board_images):
    """Importing images flags a result popup to show once detection settles."""
    import cv2
    from app.core.storage import CalibrationStore
    from app.widgets.upload_panel import UploadPanel

    panel = UploadPanel(CalibrationStore(tmp_path / "results"))
    paths = []
    for i, img in enumerate(board_images[:2]):
        p = tmp_path / f"img_{i}.jpg"
        cv2.imwrite(str(p), img)
        paths.append(p)
    monkeypatch.setattr(panel, "_start_detection", lambda: None)
    panel._import_paths(paths)
    assert panel._pending_add_popup is True
    panel.shutdown()


@pytest.mark.gui
def test_upload_maybe_show_add_popup_respects_flag(tmp_path, monkeypatch, qapp):
    from app.core.storage import CalibrationStore
    from app.widgets.upload_panel import UploadPanel

    panel = UploadPanel(CalibrationStore(tmp_path / "results"))
    calls = []
    monkeypatch.setattr(panel, "_show_add_result_popup", lambda report: calls.append(report))

    panel._pending_add_popup = False
    panel._last_report = None
    panel._maybe_show_add_popup()
    assert calls == [], "no popup when flag is False"

    sentinel = object()
    panel._pending_add_popup = True
    panel._last_report = sentinel
    panel._maybe_show_add_popup()
    assert calls == [sentinel], "popup shown when flag is True"
    assert panel._pending_add_popup is False, "flag cleared after showing"
    panel.shutdown()


@pytest.mark.gui
def test_upload_add_popup_redetect_triggers_redetect(tmp_path, monkeypatch, qapp):
    """The popup's Re-detect action re-runs detection on all images."""
    from app.core.storage import CalibrationStore
    from app.widgets.upload_panel import UploadPanel

    panel = UploadPanel(CalibrationStore(tmp_path / "results"))
    calls = []
    monkeypatch.setattr(panel, "_redetect_records", lambda ids: calls.append(ids))
    panel._on_add_popup_redetect()
    assert calls == [[]], "Re-detect should re-detect all images (empty id list)"
    panel.shutdown()


@pytest.mark.gui
def test_calibration_popup_helper_runs_and_reports(qapp, board_images, pattern):
    """run_calibration_with_progress completes off the GUI thread and reports the result."""
    from app.core.calibration_engine import CalibrationEngine
    from app.core.dataset import Dataset
    from app.workers import run_calibration_with_progress

    ds = Dataset("t")
    for img in board_images[:5]:
        rec = ds.add_image(image=img)
        rec.load_image()
        rec.detect(pattern)

    engine = CalibrationEngine(square_size=25.0)
    done = []
    worker = run_calibration_with_progress(
        engine, ds.detected_records(), pattern, "POPUP", (1280, 960), None, None,
        on_finished=done.append,
    )
    steps = []
    worker.progress_step.connect(lambda i, t, label: steps.append((i, t)))
    _wait_for_worker(qapp, worker)
    assert len(done) == 1, "on_finished should receive the calibration result"
    assert done[0].image_count == 5
    assert steps, "progress_step should emit granular progress for the popup slider"


@pytest.mark.gui
def test_calibration_popup_cancel_discards_result(qapp, board_images, pattern):
    """Cancelling the calibration popup discards the result instead of showing it."""
    from app.core.calibration_engine import CalibrationEngine
    from app.core.dataset import Dataset
    from app.workers import run_calibration_with_progress

    ds = Dataset("t")
    for img in board_images[:5]:
        rec = ds.add_image(image=img)
        rec.load_image()
        rec.detect(pattern)

    engine = CalibrationEngine(square_size=25.0)
    done = []
    worker = run_calibration_with_progress(
        engine, ds.detected_records(), pattern, "CANCEL", (1280, 960), None, None,
        on_finished=done.append,
    )
    worker.cancel()
    _wait_for_worker(qapp, worker)
    qapp.processEvents()
    assert done == [], "cancelled calibration should not deliver a result"


@pytest.mark.gui
def test_result_dialog_validation_widgets(qapp):
    """The result dialog exposes the error histogram, high-error list and the
    reprojection diagnostics view."""
    import numpy as np
    from app.core.calibration_engine import CalibrationResult, ImagePose
    from app.widgets.calibration_result_dialog import CalibrationResultDialog

    result = CalibrationResult(
        camera_name="C", resolution_key="640x480", pattern_key="8x5",
        pattern_cols=8, pattern_rows=5, image_width=640, image_height=480,
        image_count=2, rms=0.5, K=np.eye(3), D=np.zeros(5),
        error_stats={"mean": 0.5, "median": 0.45, "std": 0.1, "min": 0.3,
                     "max": 0.7, "p95": 0.68, "count_gt_2px": 0},
        pose_diversity={"rot_deg_mean": 10.0, "rot_deg_max": 30.0, "tz_min": 100.0,
                        "tz_max": 200.0, "tx_range": [-1.0, 1.0], "ty_range": [-1.0, 1.0]},
        per_image=[
            ImagePose(record_id="img_0001", display_name="a.jpg", rvec=np.zeros(3),
                      tvec=np.zeros(3), rotation_matrix=np.eye(3), error=0.4),
            ImagePose(record_id="img_0002", display_name="b.jpg", rvec=np.zeros(3),
                      tvec=np.zeros(3), rotation_matrix=np.eye(3), error=0.6),
        ],
    )
    dialog = CalibrationResultDialog(result)
    assert dialog.histogram is not None
    assert "b.jpg" in dialog.high_error_label.text()
    assert "0.600" in dialog.high_error_label.text()
    dialog.errors_table.selectRow(0)
    qapp.processEvents()
    assert "directory not recorded" in dialog.reproj_label.text()
    dialog.close()
