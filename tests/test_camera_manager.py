from __future__ import annotations

import numpy as np
import pytest

import cv2

import app.core.camera_manager as cm
from app.core.camera_manager import (
    CameraFormat,
    CameraManager,
    QUICK_RESOLUTIONS,
    CANDIDATE_RESOLUTIONS,
    backend_label,
    device_name,
)


class FakeCapture:
    instances: list = []
    existing: set = set()
    frame_size: tuple = (640, 480)
    read_fails: bool = False
    read_raises: bool = False

    def __init__(self, source, backend=None):
        self.source = source
        self.backend = backend
        self.released = False
        self.set_calls: list = []
        self.read_calls = 0
        self._w, self._h = 640, 480
        self._fps = 30.0
        FakeCapture.instances.append(self)

    def isOpened(self):
        return self.source in FakeCapture.existing

    def read(self):
        self.read_calls += 1
        if FakeCapture.read_raises:
            raise RuntimeError("simulated read failure")
        if FakeCapture.read_fails:
            return False, None
        w, h = FakeCapture.frame_size
        return True, np.zeros((h, w, 3), np.uint8)

    def set(self, prop, value):
        self.set_calls.append((prop, value))
        if prop == cv2.CAP_PROP_FRAME_WIDTH:
            self._w = int(value)
        elif prop == cv2.CAP_PROP_FRAME_HEIGHT:
            self._h = int(value)
        return True

    def get(self, prop):
        if prop == cv2.CAP_PROP_FRAME_WIDTH:
            return float(self._w)
        if prop == cv2.CAP_PROP_FRAME_HEIGHT:
            return float(self._h)
        if prop == cv2.CAP_PROP_FPS:
            return self._fps
        return 0.0

    def release(self):
        self.released = True


@pytest.fixture
def fake_cv2(monkeypatch):
    FakeCapture.instances = []
    FakeCapture.existing = set()
    FakeCapture.frame_size = (640, 480)
    FakeCapture.read_fails = False
    FakeCapture.read_raises = False
    monkeypatch.setattr(cv2, "VideoCapture", FakeCapture)
    monkeypatch.setattr(cm, "device_name", lambda index: f"FakeCam {index}")
    yield FakeCapture


def test_no_camera_connected(fake_cv2):
    manager = CameraManager(backend=cv2.CAP_V4L2)
    devices = manager.list_devices(force=True)
    assert devices == []
    assert FakeCapture.instances, "discovery should have attempted opens"
    assert all(cap.released for cap in FakeCapture.instances), "every capture must be released"
    assert manager.last_errors, "failures must be reported with camera/backend detail"
    assert any("Camera [" in e for e in manager.last_errors)


def test_one_camera_connected(fake_cv2):
    fake_cv2.existing = {0}
    manager = CameraManager(backend=cv2.CAP_V4L2)
    devices = manager.list_devices(force=True)
    assert len(devices) == 1
    assert devices[0].index == 0
    assert all(cap.released for cap in FakeCapture.instances)


def test_scan_is_bounded_and_configurable(fake_cv2):
    manager = CameraManager(max_device_probe=2, backend=cv2.CAP_V4L2)
    manager.list_devices(force=True)
    attempted = {cap.source for cap in FakeCapture.instances}
    assert attempted <= {0, 1}

    FakeCapture.instances = []
    manager2 = CameraManager(backend=cv2.CAP_V4L2)
    manager2.list_devices(force=True)
    attempted2 = {cap.source for cap in FakeCapture.instances}
    assert attempted2 <= {0, 1, 2, 3}
    assert manager2.max_device_probe == cm.DEFAULT_MAX_DEVICE_PROBE == 4


def test_nonexistent_indexes_do_not_loop_unbounded(fake_cv2):
    manager = CameraManager(max_device_probe=3, backend=cv2.CAP_V4L2)
    devices = manager.list_devices(force=True)
    assert devices == []
    assert len(FakeCapture.instances) <= 3
    assert all(cap.released for cap in FakeCapture.instances)


def test_camera_open_failure_releases_and_reports(fake_cv2):
    manager = CameraManager(backend=cv2.CAP_V4L2)
    ok = manager.open(99, 640, 480)
    assert not ok
    assert not manager.is_open
    assert all(cap.released for cap in FakeCapture.instances)
    assert any("Camera [99]" in e for e in manager.last_errors)


def test_read_exception_does_not_leak_capture(fake_cv2):
    fake_cv2.existing = {0}
    fake_cv2.read_raises = True
    manager = CameraManager(backend=cv2.CAP_V4L2)
    devices = manager.list_devices(force=True)
    assert devices == []
    assert all(cap.released for cap in FakeCapture.instances)

    FakeCapture.instances = []
    ok = manager.open(0, 640, 480)
    assert not ok
    assert all(cap.released for cap in FakeCapture.instances)


def test_format_probe_failure_returns_empty_and_releases(fake_cv2):
    fake_cv2.existing = {0}
    fake_cv2.read_fails = True
    manager = CameraManager(backend=cv2.CAP_V4L2)
    formats = manager.supported_formats(0)
    assert formats == []
    assert all(cap.released for cap in FakeCapture.instances)
    assert any("no requested format" in e for e in manager.last_errors)


def test_format_probe_verifies_actual_frame_dimensions(fake_cv2):
    fake_cv2.existing = {0}
    fake_cv2.frame_size = (640, 480)
    manager = CameraManager(backend=cv2.CAP_V4L2)
    formats = manager.supported_formats(0)
    assert len(formats) == 1
    assert (formats[0].width, formats[0].height) == (640, 480), (
        "set() may report 1920x1080 but the captured frame is 640x480; "
        "the actual frame dimensions must win"
    )
    assert all(cap.released for cap in FakeCapture.instances)


def test_quick_probe_does_not_set_fps(fake_cv2):
    fake_cv2.existing = {0}
    manager = CameraManager(backend=cv2.CAP_V4L2)
    manager.supported_formats(0, exhaustive=False)
    fps_sets_quick = sum(
        1 for cap in FakeCapture.instances for prop, _ in cap.set_calls
        if prop == cv2.CAP_PROP_FPS
    )
    assert fps_sets_quick == 0, "quick probe must not loop CAP_PROP_FPS"

    FakeCapture.instances = []
    manager.clear_format_cache()
    manager.supported_formats(0, exhaustive=True)
    fps_sets_exhaustive = sum(
        1 for cap in FakeCapture.instances for prop, _ in cap.set_calls
        if prop == cv2.CAP_PROP_FPS
    )
    assert fps_sets_exhaustive > 0, "exhaustive probe should try FPS values"


def test_quick_probe_uses_small_resolution_set(fake_cv2):
    fake_cv2.existing = {0}
    manager = CameraManager(backend=cv2.CAP_V4L2)
    manager.supported_formats(0, exhaustive=False)
    res_sets = {
        (value, ) for cap in FakeCapture.instances
        for prop, value in cap.set_calls if prop == cv2.CAP_PROP_FRAME_WIDTH
    }
    quick_widths = {w for (w,) in res_sets}
    assert quick_widths <= {w for w, _ in QUICK_RESOLUTIONS}
    assert len(QUICK_RESOLUTIONS) < len(CANDIDATE_RESOLUTIONS)


def test_index_probing_never_uses_ffmpeg_any_backend(fake_cv2):
    manager = CameraManager(backend=None)
    manager.list_devices(force=True)
    used = {cap.backend for cap in FakeCapture.instances}
    assert cv2.CAP_ANY not in used
    assert all(cap.backend != cv2.CAP_ANY for cap in FakeCapture.instances)


def test_empty_enumeration_does_not_skip_bounded_scan(monkeypatch, fake_cv2):
    """Some cameras do not register KSCATEGORY_VIDEO interfaces, so an empty
    SetupDi result must never suppress the bounded index scan."""
    monkeypatch.setattr(cm, "_windows_camera_devices", lambda: [])
    manager = CameraManager(max_device_probe=3, backend=cv2.CAP_V4L2)
    devices = manager.list_devices(force=True)
    assert devices == []
    attempted = {cap.source for cap in FakeCapture.instances}
    assert attempted == {0, 1, 2}, "bounded scan must still run"
    assert all(cap.released for cap in FakeCapture.instances)


def test_nonempty_enumeration_widens_scan_bounded(monkeypatch, fake_cv2):
    monkeypatch.setattr(
        cm, "_windows_camera_devices",
        lambda: [f"\\\\?\\usb#vid_04f2&pid_b7b6#{i}" for i in range(6)],
    )
    manager = CameraManager(max_device_probe=2, backend=cv2.CAP_V4L2)
    manager.list_devices(force=True)
    attempted = {cap.source for cap in FakeCapture.instances}
    assert attempted <= set(range(cm.MAX_SCAN_LIMIT))
    assert 5 in attempted, "scan should widen to cover enumerated devices"


def test_probe_skipped_while_streaming(fake_cv2):
    class _StubCapture:
        def isOpened(self):
            return True

        def release(self):
            pass

    manager = CameraManager(backend=cv2.CAP_V4L2)
    manager._capture = _StubCapture()
    manager._active_config = (0, 640, 480, 30)
    assert manager.is_streaming(0)

    FakeCapture.instances = []
    formats = manager.supported_formats(0)
    assert FakeCapture.instances == [], "must not probe while the stream holds the camera"
    assert formats == []
    assert any("streaming" in e for e in manager.last_errors)


def test_formats_are_cached(fake_cv2):
    fake_cv2.existing = {0}
    manager = CameraManager(backend=cv2.CAP_V4L2)
    first = manager.supported_formats(0)
    count_after_first = len(FakeCapture.instances)
    second = manager.supported_formats(0)
    assert len(FakeCapture.instances) == count_after_first, "cached formats must not re-probe"
    assert first == second


def test_manager_starts_closed():
    manager = CameraManager(max_device_probe=2)
    assert not manager.is_open
    assert manager.active_config is None


def test_close_is_idempotent():
    manager = CameraManager()
    manager.close()
    manager.close()
    assert not manager.is_open


def test_apply_config_noop_when_unchanged():
    class _StubCapture:
        def isOpened(self):
            return True

        def release(self):
            pass

    manager = CameraManager()
    manager._capture = _StubCapture()
    manager._active_config = (0, 640, 480, 30)
    ok = manager.apply_config(0, 640, 480, 30)
    assert ok
    assert manager.active_config == (0, 640, 480, 30)
    manager.close()
    assert not manager.is_open


def test_device_name_falls_back():
    name = device_name(123)
    assert isinstance(name, str) and name


def test_backend_label():
    assert backend_label(cv2.CAP_ANY) == "Any"


def test_camera_format_label():
    fmt = CameraFormat(1920, 1080, [30, 60])
    assert fmt.label == "1920x1080"


def test_device_name_windows_friendly(monkeypatch):
    monkeypatch.setattr(cm.sys, "platform", "win32")
    monkeypatch.setattr(cm.platform, "system", lambda: "Windows")
    monkeypatch.setattr(cm, "_windows_capture_device_names", lambda: ["See3CAM_CU30", ""])
    assert device_name(0) == "See3CAM_CU30"
    assert device_name(1) == "USB Camera 1"
    assert device_name(5) == "USB Camera 5"


def test_device_name_windows_generic_fallback(monkeypatch):
    monkeypatch.setattr(cm.sys, "platform", "win32")
    monkeypatch.setattr(cm.platform, "system", lambda: "Windows")
    monkeypatch.setattr(cm, "_windows_capture_device_names", lambda: [])
    assert device_name(2) == "USB Camera 2"


def test_windows_enumeration_advisory_none_on_non_windows(monkeypatch):
    monkeypatch.setattr(cm.sys, "platform", "linux")
    assert cm._windows_camera_devices() is None
