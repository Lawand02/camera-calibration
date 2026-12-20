from __future__ import annotations

import platform
import time
from collections import deque
from pathlib import Path
from typing import List, Optional

import cv2
import numpy as np
from PySide6.QtCore import QSize, Qt, Signal, Slot
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from app.core.calibration_engine import CalibrationEngine, calibration_model_flags
from app.core.camera_manager import CameraManager
from app.core.checkerboard import CheckerboardPattern, detect_corners, detect_corners_live, draw_corners
from app.core.dataset import Dataset, ImageRecord
from app.core.storage import CalibrationStore, sanitize_name
from app.util.imaging import ndarray_to_pixmap
from app.widgets.dataset_panel import DatasetPanel
from app.widgets.calibration_model import CalibrationModelControl
from app.widgets.square_size import SquareSizeControl
from app.widgets.calibration_result_dialog import CalibrationResultDialog
from app.workers import (
    CalibrationWorker,
    DiscoveryWorker,
    FormatProbeWorker,
    PatternDetectWorker,
    run_calibration_with_progress,
    run_redetect_with_progress,
)

PATTERN_PRESETS = [
    ("9x6", 9, 6),
    ("8x6", 8, 6),
    ("10x7", 10, 7),
    ("11x8", 11, 8),
    ("7x6", 7, 6),
    ("6x6", 6, 6),
    ("Custom", 0, 0),
]

DEFAULT_ENTRY_LABEL = "Default (camera native)"


def _backend_choices() -> List[tuple]:
    choices = [("Auto", None)]
    system = platform.system()
    if system == "Windows":
        choices.append(("DirectShow", cv2.CAP_DSHOW))
        choices.append(("Media Foundation", cv2.CAP_MSMF))
    elif system == "Linux":
        choices.append(("V4L2", cv2.CAP_V4L2))
    else:
        choices.append(("AVFoundation", cv2.CAP_AVFOUNDATION))
    return choices


class LiveFeedLabel(QLabel):
    """Live video area capped at a 16:9 rectangle so it never becomes an
    ultra-wide strip; the feed stays centered inside it."""

    MAX_ASPECT = 16.0 / 9.0

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumSize(320, 240)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setStyleSheet("background-color: #1e1e1e; color: #aaaaaa;")
        self.setText("Camera stopped")

    def sizeHint(self):
        height = self.height() if self.height() > 0 else 360
        return QSize(int(height * self.MAX_ASPECT), height)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.height() > 0:
            self.setMaximumWidth(int(self.height() * self.MAX_ASPECT))

    def show_frame(self, image: Optional[np.ndarray]):
        if image is None:
            return
        pixmap = ndarray_to_pixmap(image)
        if pixmap is None:
            return
        scaled = pixmap.scaled(self.size(), Qt.KeepAspectRatio, Qt.FastTransformation)
        self.setPixmap(scaled)


class CameraPanel(QWidget):
    status_message = Signal(str)

    def __init__(self, store: CalibrationStore, parent=None):
        super().__init__(parent)
        self._manager = CameraManager()
        self._engine = CalibrationEngine()
        self._store = store
        self._dataset = Dataset("captures")
        self._worker: Optional[CalibrationWorker] = None
        self._discovery_worker: Optional[DiscoveryWorker] = None
        self._probe_worker: Optional[FormatProbeWorker] = None
        self._redetect_worker = None
        self._connected_thread = None
        self._frame_count = 0
        self._last_detect_time = 0.0
        self._last_display_time = 0.0
        self._live_corners = None
        self._live_pattern = None
        self._capture_ready = False

        self.device_combo = QComboBox()
        self.device_combo.setMinimumWidth(220)
        self.btn_refresh = QPushButton("Refresh Cameras")
        self.backend_combo = QComboBox()
        for label, value in _backend_choices():
            self.backend_combo.addItem(label, value)
        self.resolution_combo = QComboBox()
        self.fps_combo = QComboBox()
        self.btn_probe = QPushButton("Probe Resolutions")
        self.btn_probe_all = QPushButton("Probe All Resolutions")
        self.btn_probe.setEnabled(False)
        self.btn_probe_all.setEnabled(False)
        self.btn_toggle = QPushButton("Start Camera")
        self.btn_toggle.setCheckable(True)
        self.btn_capture = QPushButton("Capture Image")
        self.btn_capture.setEnabled(False)
        self.chk_live_detect = QPushButton("Live Detection")
        self.chk_live_detect.setCheckable(True)
        self.chk_live_detect.setChecked(True)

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

        self.btn_auto_pattern = QPushButton("Auto Pattern")
        self.btn_auto_pattern.setToolTip("Detect the checkerboard pattern from the live view")
        self._pattern_worker = None
        self._frame_buffer = deque(maxlen=6)
        self._last_buffer_time = 0.0
        self._consecutive_failures = 0
        self._last_auto_pattern_time = 0.0

        self.capture_count_label = QLabel("Captured: 0 (0 detected)")
        self.detection_status_label = QLabel("Checkerboard: —")
        self.camera_status_label = QLabel("Camera: idle")
        self.busy_bar = QProgressBar()
        self.busy_bar.setRange(0, 0)
        self.busy_bar.setTextVisible(False)
        self.busy_bar.setFixedWidth(110)
        self.busy_bar.hide()

        self.live_label = LiveFeedLabel()

        self.dataset_panel = DatasetPanel("Captured images")
        self.dataset_panel.set_dataset(self._dataset)
        self.dataset_panel.add_requested.connect(self._add_images_dialog)
        self.dataset_panel.remove_requested.connect(self._remove_records)
        self.dataset_panel.redetect_requested.connect(self._redetect_records)
        self.dataset_panel.clear_requested.connect(self._clear_captures)
        self.dataset_panel.validate_requested.connect(self._validate_captures)
        self.dataset_panel.calibrate_requested.connect(self._start_calibration)

        top_bar = QHBoxLayout()
        top_bar.addWidget(QLabel("Camera:"))
        top_bar.addWidget(self.device_combo)
        top_bar.addWidget(self.btn_refresh)
        top_bar.addWidget(QLabel("Backend:"))
        top_bar.addWidget(self.backend_combo)
        top_bar.addStretch(1)
        top_bar.addWidget(self.camera_status_label)
        top_bar.addWidget(self.busy_bar)

        format_bar = QHBoxLayout()
        format_bar.addWidget(QLabel("Resolution:"))
        format_bar.addWidget(self.resolution_combo)
        format_bar.addWidget(QLabel("FPS:"))
        format_bar.addWidget(self.fps_combo)
        format_bar.addWidget(self.btn_probe)
        format_bar.addWidget(self.btn_probe_all)
        format_bar.addWidget(self.btn_toggle)
        format_bar.addStretch(1)
        format_bar.addWidget(QLabel("Pattern:"))
        format_bar.addWidget(self.pattern_combo)
        format_bar.addWidget(self.spin_cols)
        format_bar.addWidget(QLabel("x"))
        format_bar.addWidget(self.spin_rows)
        format_bar.addWidget(self.btn_auto_pattern)
        format_bar.addSpacing(12)
        format_bar.addWidget(self.square_size_control)
        format_bar.addSpacing(12)
        format_bar.addWidget(self.model_control)

        action_bar = QHBoxLayout()
        action_bar.addWidget(self.btn_capture)
        action_bar.addWidget(self.chk_live_detect)
        action_bar.addStretch(1)
        action_bar.addWidget(self.detection_status_label)
        action_bar.addWidget(self.capture_count_label)

        splitter = QSplitter(Qt.Vertical)
        live_container = QWidget()
        live_layout = QVBoxLayout(live_container)
        live_layout.addLayout(top_bar)
        live_layout.addLayout(format_bar)
        live_layout.addWidget(self.live_label, 1, Qt.AlignHCenter)
        live_layout.addLayout(action_bar)
        splitter.addWidget(live_container)
        splitter.addWidget(self.dataset_panel)
        splitter.setSizes([460, 300])

        layout = QVBoxLayout(self)
        layout.addWidget(splitter)

        self.btn_refresh.clicked.connect(self._start_discovery)
        self.backend_combo.currentIndexChanged.connect(self._on_backend_changed)
        self.device_combo.currentIndexChanged.connect(self._on_device_changed)
        self.resolution_combo.currentIndexChanged.connect(self._on_format_changed)
        self.fps_combo.currentIndexChanged.connect(self._on_format_changed)
        self.btn_probe.clicked.connect(lambda: self._probe_resolutions(exhaustive=False))
        self.btn_probe_all.clicked.connect(lambda: self._probe_resolutions(exhaustive=True))
        self.btn_toggle.clicked.connect(self._on_toggle)
        self.btn_capture.clicked.connect(self._capture_image)
        self.btn_auto_pattern.clicked.connect(lambda: self._auto_detect_pattern(manual=True))

        self.square_size_control.set_pattern(self.pattern())
        self._reset_resolution_combo()
        self._start_discovery()

    def pattern(self) -> CheckerboardPattern:
        index = self.pattern_combo.currentIndex()
        _, cols, rows = PATTERN_PRESETS[index]
        if cols == 0:
            cols, rows = self.spin_cols.value(), self.spin_rows.value()
        return CheckerboardPattern(cols, rows)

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

    def _set_busy(self, busy: bool, text: str = ""):
        if busy:
            self.busy_bar.show()
            self.camera_status_label.setText(text or "Working...")
        else:
            self.busy_bar.hide()
            if text:
                self.camera_status_label.setText(text)
        self.btn_refresh.setEnabled(not busy and not self._manager.is_open)
        self.btn_probe.setEnabled(not busy and not self._manager.is_open
                                  and self._selected_device_index() is not None)
        self.btn_probe_all.setEnabled(self.btn_probe.isEnabled())

    def _selected_device_index(self) -> Optional[int]:
        value = self.device_combo.currentData()
        if value is None or value < 0:
            return None
        return int(value)

    def _start_discovery(self):
        if self._discovery_worker is not None and self._discovery_worker.isRunning():
            return
        self._set_busy(True, "Discovering cameras...")
        self.device_combo.blockSignals(True)
        self.device_combo.clear()
        self.device_combo.addItem("Discovering cameras...", -1)
        self.device_combo.blockSignals(False)
        self._reset_resolution_combo()
        self._discovery_worker = DiscoveryWorker(
            self._manager, self.backend_combo.currentData(), self
        )
        self._discovery_worker.device_found.connect(self._on_device_found)
        self._discovery_worker.devices_ready.connect(self._on_discovery_done)
        self._discovery_worker.error.connect(self._on_discovery_error)
        self._discovery_worker.start()

    def _on_device_found(self, device):
        if self.device_combo.count() == 1 and self.device_combo.currentData() == -1:
            self.device_combo.removeItem(0)
        self.device_combo.addItem(device.label, device.index)

    def _on_discovery_done(self, devices):
        if not devices:
            self.device_combo.blockSignals(True)
            self.device_combo.clear()
            self.device_combo.addItem("No camera found", -1)
            self.device_combo.blockSignals(False)
            self._reset_resolution_combo()
            errors = self._manager.last_errors
            tooltip = "; ".join(errors[:4]) if errors else ""
            self.camera_status_label.setText(
                "No camera detected — Upload Images and existing datasets still work"
            )
            self.camera_status_label.setToolTip(tooltip)
            self.status_message.emit("No USB camera detected")
        else:
            self.camera_status_label.setText(f"Found {len(devices)} camera(s)")
            self.camera_status_label.setToolTip(
                "; ".join(self._manager.last_errors[:4]) if self._manager.last_errors else ""
            )
            self.status_message.emit(f"Found {len(devices)} camera(s)")
        self._set_busy(False)
        self._update_running_ui()

    def _on_discovery_error(self, message: str):
        self._set_busy(False, "Camera discovery failed")
        self.status_message.emit(f"Camera discovery failed: {message}")

    def _on_backend_changed(self, index: int):
        self._manager.set_backend(self.backend_combo.currentData())
        self._start_discovery()

    def _reset_resolution_combo(self):
        self.resolution_combo.blockSignals(True)
        self.fps_combo.blockSignals(True)
        self.resolution_combo.clear()
        self.resolution_combo.addItem(DEFAULT_ENTRY_LABEL, None)
        self.fps_combo.clear()
        self.fps_combo.addItem("Default", None)
        self.resolution_combo.blockSignals(False)
        self.fps_combo.blockSignals(False)

    def _on_device_changed(self, index: int):
        device_index = self._selected_device_index()
        if device_index is None:
            return
        if self._manager.is_open:
            self._manager.close()
            self.btn_toggle.setChecked(False)
            self._update_running_ui()
        self._reset_resolution_combo()
        cached = self._manager.cached_formats(device_index)
        if cached:
            self._populate_resolution_combo(cached)
        self._set_busy(False)
        self._update_running_ui()

    def _populate_resolution_combo(self, formats):
        self.resolution_combo.blockSignals(True)
        self.resolution_combo.clear()
        self.resolution_combo.addItem(DEFAULT_ENTRY_LABEL, None)
        for fmt in formats:
            self.resolution_combo.addItem(fmt.label, fmt)
        self.resolution_combo.blockSignals(False)
        self._populate_fps()

    def _populate_fps(self):
        fmt = self.resolution_combo.currentData()
        self.fps_combo.blockSignals(True)
        self.fps_combo.clear()
        self.fps_combo.addItem("Default", None)
        if fmt is not None:
            for fps in fmt.fps_options:
                self.fps_combo.addItem(f"{fps}", fps)
        self.fps_combo.blockSignals(False)

    def _probe_resolutions(self, exhaustive: bool):
        device_index = self._selected_device_index()
        if device_index is None:
            QMessageBox.information(self, "No camera selected", "Select a camera first.")
            return
        if self._manager.is_streaming(device_index):
            self.status_message.emit(
                f"Camera [{device_index}] is streaming — stop it before probing formats"
            )
            return
        if self._probe_worker is not None and self._probe_worker.isRunning():
            return
        mode = "all" if exhaustive else "common"
        self._set_busy(True, f"Probing {mode} resolutions on camera [{device_index}]...")
        self._probe_worker = FormatProbeWorker(
            self._manager, device_index, exhaustive=exhaustive, parent=self
        )
        self._probe_worker.formats_ready.connect(self._on_formats_ready)
        self._probe_worker.error.connect(self._on_probe_error)
        self._probe_worker.start()

    def _on_formats_ready(self, formats):
        if formats:
            self._populate_resolution_combo(formats)
            self.camera_status_label.setText(f"Probed {len(formats)} resolution(s)")
            self.status_message.emit(f"Found {len(formats)} resolution(s)")
        else:
            self._reset_resolution_combo()
            errors = self._manager.last_errors
            self.camera_status_label.setText("No formats accepted by the camera")
            self.camera_status_label.setToolTip("; ".join(errors[:4]) if errors else "")
            self.status_message.emit("Resolution probe found no accepted formats")
        self._set_busy(False)
        self._update_running_ui()

    def _on_probe_error(self, message: str):
        self._set_busy(False, "Resolution probe failed")
        self.status_message.emit(f"Resolution probe failed: {message}")

    def _on_format_changed(self, index: int):
        self._populate_fps()
        if self._manager.is_open:
            self._apply_current_config()

    def _current_config(self):
        device_index = self._selected_device_index()
        if device_index is None:
            return None
        fmt = self.resolution_combo.currentData()
        fps = self.fps_combo.currentData()
        if fmt is not None:
            return (device_index, fmt.width, fmt.height, int(fps) if fps else None)
        return (device_index, 0, 0, int(fps) if fps else None)

    def _camera_name(self) -> str:
        device_index = self._selected_device_index()
        if device_index is None:
            return "LIVE_CAMERA"
        text = self.device_combo.currentText()
        base = text.split("]", 1)[-1].strip() if "]" in text else text.strip()
        return sanitize_name(base or f"camera_{device_index}")

    def _apply_current_config(self) -> bool:
        config = self._current_config()
        if config is None:
            return False
        index, width, height, fps = config
        ok = self._manager.apply_config(index, width, height, fps)
        if ok:
            self._sync_thread_connections()
        else:
            errors = "; ".join(self._manager.last_errors[-3:])
            QMessageBox.warning(
                self, "Camera error",
                f"Could not open camera [{index}]"
                + (f" at {width}x{height} @ {fps}" if width else "")
                + (f"\n\nDetails: {errors}" if errors else ""),
            )
            self.btn_toggle.setChecked(False)
        return ok

    def _sync_thread_connections(self):
        thread = self._manager.stream_thread
        if thread is None:
            self._teardown_thread_connections()
            return
        if thread is self._connected_thread:
            return
        self._teardown_thread_connections()
        try:
            thread.frame_ready.connect(self._on_frame)
            thread.error.connect(self._on_stream_error)
            self._connected_thread = thread
        except RuntimeError:
            self._connected_thread = None

    def _teardown_thread_connections(self):
        thread = self._connected_thread
        self._connected_thread = None
        if thread is None:
            return
        for signal, slot in (
            (thread.frame_ready, self._on_frame),
            (thread.error, self._on_stream_error),
        ):
            try:
                signal.disconnect(slot)
            except (RuntimeError, TypeError):
                pass

    def _on_toggle(self, checked: bool):
        if checked:
            if self._apply_current_config():
                self.status_message.emit("Camera started")
            self._update_running_ui()
        else:
            self._teardown_thread_connections()
            self._manager.close()
            self.live_label.setText("Camera stopped")
            self.live_label.clear()
            self._reset_detection_ui()
            self.status_message.emit("Camera released")
            self._update_running_ui()

    def _reset_detection_ui(self):
        self._live_corners = None
        self._live_pattern = None
        self._capture_ready = False
        self.btn_capture.setStyleSheet("")
        self.detection_status_label.setText("Checkerboard: —")
        self.detection_status_label.setStyleSheet("")

    def _update_running_ui(self):
        running = self._manager.is_open
        self.btn_toggle.setChecked(running)
        self.btn_toggle.setText("Stop Camera" if running else "Start Camera")
        self.btn_capture.setEnabled(running)
        self.device_combo.setEnabled(not running)
        self.resolution_combo.setEnabled(not running)
        self.fps_combo.setEnabled(not running)
        self.btn_refresh.setEnabled(not running)
        self.backend_combo.setEnabled(not running)
        device_ok = self._selected_device_index() is not None
        self.btn_probe.setEnabled(not running and device_ok)
        self.btn_probe_all.setEnabled(not running and device_ok)

    @Slot(object)
    def _on_frame(self, frame: np.ndarray):
        self._frame_count += 1
        now = time.monotonic()
        if self.chk_live_detect.isChecked():
            if now - self._last_detect_time > 0.15:
                self._last_detect_time = now
                pattern = self.pattern()
                result = detect_corners_live(frame, pattern)
                if result.success:
                    self._live_corners = result.corners
                    self._live_pattern = pattern
                    self._consecutive_failures = 0
                else:
                    self._live_corners = None
                    self._live_pattern = None
                    self._consecutive_failures += 1
                    self._maybe_auto_pattern(now)
        else:
            self._live_corners = None
            self._live_pattern = None
        self._update_detection_ui(self._live_corners is not None)
        if now - self._last_buffer_time > 0.4 and frame is not None:
            self._last_buffer_time = now
            self._frame_buffer.append(self._downscale_for_buffer(frame))
        if now - self._last_display_time < 0.033:
            return
        self._last_display_time = now
        display = frame
        if self._live_corners is not None:
            display = draw_corners(frame, self._live_corners, self._live_pattern)
        self.live_label.show_frame(display)

    def _update_detection_ui(self, detected: bool):
        """Update capture-ready notification; only reacts to state transitions."""
        if detected == self._capture_ready:
            return
        self._capture_ready = detected
        if detected:
            self.btn_capture.setStyleSheet(
                "QPushButton { background-color: #2e7d32; color: white; font-weight: bold; }"
            )
            self.detection_status_label.setText("Checkerboard: detected — ready to capture")
            self.detection_status_label.setStyleSheet("color: #2e7d32; font-weight: bold;")
            self.status_message.emit("Checkerboard detected — ready to capture")
        else:
            self.btn_capture.setStyleSheet("")
            if self.chk_live_detect.isChecked():
                self.detection_status_label.setText("Checkerboard: not found")
                self.detection_status_label.setStyleSheet("color: #c62828;")
            else:
                self.detection_status_label.setText("Checkerboard: —")
                self.detection_status_label.setStyleSheet("")

    def _maybe_auto_pattern(self, now: float):
        if self._pattern_worker is not None and self._pattern_worker.isRunning():
            return
        if self._consecutive_failures < 20:
            return
        if now - self._last_auto_pattern_time < 6.0:
            return
        if len(self._frame_buffer) < 3:
            return
        self._last_auto_pattern_time = now
        self._consecutive_failures = 0
        self.status_message.emit(
            "Checkerboard not detected — auto-detecting the pattern from the live view..."
        )
        self._auto_detect_pattern(manual=False)

    @staticmethod
    def _downscale_for_buffer(frame: np.ndarray, max_width: int = 720) -> np.ndarray:
        height, width = frame.shape[:2]
        scale = min(1.0, max_width / float(max(width, height)))
        if scale >= 1.0:
            return frame
        return cv2.resize(
            frame,
            (max(1, int(width * scale)), max(1, int(height * scale))),
            interpolation=cv2.INTER_AREA,
        )

    def _set_pattern(self, pattern: CheckerboardPattern):
        index = self.pattern_combo.findText(pattern.key())
        if index >= 0:
            self.pattern_combo.setCurrentIndex(index)
        else:
            self.pattern_combo.setCurrentIndex(self.pattern_combo.findText("Custom"))
            self.spin_cols.setValue(pattern.inner_cols)
            self.spin_rows.setValue(pattern.inner_rows)

    def _auto_detect_pattern(self, manual: bool = True):
        if self._pattern_worker is not None and self._pattern_worker.isRunning():
            return
        images = list(self._frame_buffer)
        if not images:
            if manual:
                QMessageBox.information(
                    self, "No live frames",
                    "Start the camera and point it at the checkerboard, then click Auto Pattern."
                )
            return
        self.btn_auto_pattern.setEnabled(False)
        self._pattern_worker = PatternDetectWorker(images, self)
        self._pattern_worker.finished_with_pattern.connect(self._on_pattern_detected)
        self._pattern_worker.error.connect(self._on_pattern_detect_error)
        self._pattern_worker.start()

    def _on_pattern_detected(self, pattern):
        self.btn_auto_pattern.setEnabled(True)
        if pattern is None:
            self.status_message.emit(
                "Could not auto-detect the pattern — make sure the board fills the view, "
                "or select it manually"
            )
            return
        self._set_pattern(pattern)
        self.status_message.emit(f"Pattern auto-detected: {pattern.key()} inner corners")

    def _on_pattern_detect_error(self, message: str):
        self.btn_auto_pattern.setEnabled(True)
        self.status_message.emit(f"Pattern auto-detection failed: {message}")

    def _on_stream_error(self, message: str):
        self._teardown_thread_connections()
        self.status_message.emit(f"Camera stream error: {message}")
        self._update_running_ui()
        self.live_label.setText("Camera stream lost")

    def _capture_image(self):
        frame = self._manager.grab_frame()
        if frame is None:
            QMessageBox.warning(self, "Capture failed", "No frame available from the camera")
            return
        pattern = self.pattern()
        record = self._dataset.add_image(image=frame, source="capture")
        record.load_image()
        result = record.detect(pattern)
        if not result.success:
            # Keep the image so it can be re-detected (after fixing the pattern) or removed.
            self._update_capture_count()
            self.dataset_panel.refresh()
            self.status_message.emit(
                f"Captured {record.display_name}, but no checkerboard was found — "
                "fix the pattern and click Re-detect, or remove the image"
            )
            return
        camera_name = self._camera_name()
        resolution = record.resolution_key
        record.stored_path = self._store.import_image_bytes(
            cv2.imencode(".jpg", frame)[1].tobytes(), camera_name, resolution, ".jpg"
        )
        self._update_capture_count()
        self.dataset_panel.refresh()
        self.status_message.emit(f"Captured {record.display_name} ({resolution})")

    def _add_images_dialog(self):
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Select Calibration Images",
            "",
            "Images (*.jpg *.jpeg *.png *.bmp *.tif *.tiff)",
        )
        if not files:
            return
        for path in files:
            record = self._dataset.add_image(path=Path(path), source="upload")
            record.load_image()
            record.detect(self.pattern())
        self._update_capture_count()
        self.dataset_panel.refresh()

    def _remove_records(self, record_ids: List[str]):
        self._dataset.remove_records(record_ids)
        self._update_capture_count()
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
        self._update_capture_count()
        if cancelled:
            self.status_message.emit(f"Re-detect cancelled after {processed} image(s)")
        else:
            self.status_message.emit(
                f"Re-detected {processed} image(s) with pattern {self.pattern().key()}: "
                f"{detected} now detected"
            )

    def _clear_captures(self):
        self._dataset.clear()
        self._update_capture_count()
        self.dataset_panel.refresh()

    def _validate_captures(self):
        from app.core.validation import validate_records
        report = validate_records(self._dataset, self.pattern())
        from app.widgets.validation_dialog import ValidationReportDialog
        dialog = ValidationReportDialog(report, self)
        dialog.inspect_failed.connect(self._inspect_record)
        dialog.exec()

    def _inspect_record(self, result):
        record = self._dataset.get(result.record_id)
        if record is not None:
            self.dataset_panel.show_record(record)

    def _update_capture_count(self):
        total = len(self._dataset.records)
        detected = len(self._dataset.detected_records())
        self.capture_count_label.setText(f"Captured: {total} ({detected} detected)")

    def _start_calibration(self):
        records = self._dataset.detected_records()
        if len(records) < 3:
            QMessageBox.information(self, "Not enough images",
                                    f"Need at least 3 detected images, have {len(records)}.")
            return
        groups = {}
        for record in records:
            groups.setdefault(record.resolution_key, []).append(record)
        if len(groups) > 1:
            selected, ok = self._ask_group(list(groups.keys()))
            if not ok:
                return
            records = groups[selected]
        camera_name = self._camera_name()
        resolution = (records[0].width, records[0].height)

        self._store.sync_records(camera_name, f"{resolution[0]}x{resolution[1]}", records)
        self._engine.square_size = self.square_size_control.square_size()
        self._engine.square_height = self.square_size_control.square_height()
        self._engine.flags = self.model_control.flags
        self.btn_calibrate_disabled(True)
        self._worker = run_calibration_with_progress(
            self._engine, records, self.pattern(), camera_name, resolution, self._store, self,
            on_finished=self._on_calibration_done,
            on_error=self._on_calibration_error,
        )
        self._worker.progress.connect(self.status_message)

    def _ask_group(self, group_keys: List[str]):
        from PySide6.QtWidgets import QInputDialog
        group, ok = QInputDialog.getItem(
            self, "Multiple resolutions",
            "Images have different resolutions. Calibrate which group?",
            group_keys, 0, False,
        )
        return group, ok

    def btn_calibrate_disabled(self, disabled: bool):
        self.dataset_panel.btn_calibrate.setEnabled(not disabled)

    def _on_calibration_done(self, result):
        self.btn_calibrate_disabled(False)
        self._store.save_calibration(result)
        dialog = CalibrationResultDialog(result, self._engine, self)
        dialog.exec()
        self.status_message.emit(f"Calibration saved for {result.camera_name} @ {result.resolution_key}")

    def _on_calibration_error(self, message: str):
        self.btn_calibrate_disabled(False)
        QMessageBox.critical(self, "Calibration error", message)

    def shutdown_camera(self):
        self._teardown_thread_connections()
        self._manager.close()
        self.live_label.setText("Camera stopped")
        self.live_label.clear()
        self._reset_detection_ui()
        self._update_running_ui()

    def shutdown(self):
        self.shutdown_camera()
        if self._redetect_worker is not None:
            self._redetect_worker.cancel()
        for worker in (self._discovery_worker, self._probe_worker, self._worker,
                       self._pattern_worker, self._redetect_worker):
            if worker is not None and worker.isRunning():
                worker.wait(3000)
