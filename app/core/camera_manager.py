from __future__ import annotations

import ctypes
import platform
import re
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

import cv2
import numpy as np

try:
    from PySide6.QtCore import QThread, Signal
    _QT_AVAILABLE = True
except Exception:
    _QT_AVAILABLE = False

    class QThread:  # type: ignore
        def __init__(self, parent=None):
            self._py_thread = None

        def start(self):
            import threading
            self._py_thread = threading.Thread(target=self.run, daemon=True)
            self._py_thread.start()

        def wait(self, ms=0):
            thread = getattr(self, "_py_thread", None)
            if thread is not None and thread.is_alive():
                thread.join(max(ms, 0) / 1000.0)
            return True

        def isRunning(self):
            thread = getattr(self, "_py_thread", None)
            return thread is not None and thread.is_alive()

    class _FallbackSignal:  # type: ignore
        def __init__(self, *args, **kwargs):
            pass

        def connect(self, *args, **kwargs):
            pass

        def disconnect(self, *args, **kwargs):
            pass

        def emit(self, *args, **kwargs):
            pass

    class Signal(_FallbackSignal):  # type: ignore
        pass


CANDIDATE_FPS = [60, 50, 30, 25, 24, 20, 15, 10, 5]
CANDIDATE_RESOLUTIONS = [
    (4096, 2160), (3840, 2160), (2592, 1944), (2560, 1440),
    (1920, 1080), (1600, 1200), (1440, 1080), (1280, 1024),
    (1280, 960), (1280, 720), (1024, 768), (800, 600), (640, 480), (320, 240),
]
QUICK_RESOLUTIONS = [
    (1920, 1080), (1280, 720), (1280, 960), (1280, 1024),
    (1024, 768), (800, 600), (640, 480),
]

DEFAULT_MAX_DEVICE_PROBE = 4
MAX_SCAN_LIMIT = 8
MAX_READ_ATTEMPTS = 2
PROBE_TIME_BUDGET_QUICK = 8.0
PROBE_TIME_BUDGET_EXHAUSTIVE = 25.0

_GUID_KSCATEGORY_VIDEO_CAMERA = "{e5323777-f976-11d0-9f5b-00a0c9c439a7}"
_GUID_KSCATEGORY_VIDEO = "{6bdd1fc3-814f-11d0-bef7-00a0c9223196}"
_DIGCF_PRESENT = 0x00000002
_DIGCF_DEVICEINTERFACE = 0x00000010
_INVALID_HANDLES = (None, 0, -1, ctypes.c_void_p(-1).value, 0xFFFFFFFFFFFFFFFF)


@dataclass
class CameraFormat:
    width: int
    height: int
    fps_options: List[int] = field(default_factory=list)

    @property
    def label(self) -> str:
        return f"{self.width}x{self.height}"


@dataclass
class CameraDeviceInfo:
    index: int
    name: str
    backend: str = ""

    @property
    def label(self) -> str:
        return f"[{self.index}] {self.name}"


def _backend_preference(backend: Optional[int] = None) -> List[int]:
    if backend is not None:
        return [int(backend)]
    system = platform.system()
    if system == "Windows":
        return [cv2.CAP_DSHOW, cv2.CAP_MSMF]
    if system == "Linux":
        return [cv2.CAP_V4L2]
    return [cv2.CAP_AVFOUNDATION]


def _safe_release(cap) -> None:
    if cap is None:
        return
    try:
        cap.release()
    except Exception:
        pass


def _read_frame(cap, attempts: int = MAX_READ_ATTEMPTS):
    for _ in range(attempts):
        try:
            ok, frame = cap.read()
        except Exception:
            return None
        if ok and frame is not None:
            return frame
    return None


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_uint32),
        ("Data2", ctypes.c_uint16),
        ("Data3", ctypes.c_uint16),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class _SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_uint32),
        ("InterfaceClassGuid", _GUID),
        ("Flags", ctypes.c_uint32),
        ("Reserved", ctypes.c_size_t),
    ]


class _SP_DEVICE_INTERFACE_DETAIL_DATA_W(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_uint32),
        ("DevicePath", ctypes.c_wchar * 1024),
    ]


def _parse_guid(text: str) -> _GUID:
    text = text.strip().strip("{}")
    parts = text.split("-")
    tail = bytes.fromhex("".join(parts[3:5]))
    return _GUID(
        int(parts[0], 16),
        int(parts[1], 16),
        int(parts[2], 16),
        (ctypes.c_ubyte * 8)(*tail),
    )


def _detail_cb_size() -> int:
    size = ctypes.sizeof(ctypes.c_uint32) + ctypes.sizeof(ctypes.c_wchar)
    if ctypes.sizeof(ctypes.c_void_p) == 8:
        size = 8
    return size


def _setupapi():
    setupapi = ctypes.WinDLL("setupapi", use_last_error=True)
    setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p
    setupapi.SetupDiGetClassDevsW.argtypes = [
        ctypes.POINTER(_GUID), ctypes.c_wchar_p, ctypes.c_void_p, ctypes.c_uint32,
    ]
    setupapi.SetupDiEnumDeviceInterfaces.restype = ctypes.c_bool
    setupapi.SetupDiEnumDeviceInterfaces.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(_GUID),
        ctypes.c_uint32, ctypes.POINTER(_SP_DEVICE_INTERFACE_DATA),
    ]
    setupapi.SetupDiGetDeviceInterfaceDetailW.restype = ctypes.c_bool
    setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(_SP_DEVICE_INTERFACE_DATA),
        ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32),
        ctypes.POINTER(ctypes.c_uint32),
    ]
    setupapi.SetupDiDestroyDeviceInfoList.restype = ctypes.c_bool
    setupapi.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]
    return setupapi


def _enumerate_device_interfaces(guid_text: str) -> Optional[List[str]]:
    if not sys.platform.startswith("win"):
        return None
    try:
        setupapi = _setupapi()
        guid = _parse_guid(guid_text)
        handle = setupapi.SetupDiGetClassDevsW(
            ctypes.byref(guid), None, None,
            _DIGCF_PRESENT | _DIGCF_DEVICEINTERFACE,
        )
        if handle in _INVALID_HANDLES:
            return []
        paths: List[str] = []
        try:
            member = 0
            while member < 512:
                data = _SP_DEVICE_INTERFACE_DATA()
                data.cbSize = ctypes.sizeof(data)
                ok = setupapi.SetupDiEnumDeviceInterfaces(
                    handle, None, ctypes.byref(guid), member, ctypes.byref(data),
                )
                if not ok:
                    break
                detail = _SP_DEVICE_INTERFACE_DETAIL_DATA_W()
                detail.cbSize = _detail_cb_size()
                needed = ctypes.c_uint32(0)
                ok_detail = setupapi.SetupDiGetDeviceInterfaceDetailW(
                    handle, ctypes.byref(data), ctypes.byref(detail),
                    ctypes.sizeof(detail), ctypes.byref(needed), None,
                )
                if ok_detail and detail.DevicePath:
                    paths.append(str(detail.DevicePath))
                member += 1
        finally:
            setupapi.SetupDiDestroyDeviceInfoList(handle)
        return paths
    except Exception:
        return None


def _windows_camera_devices() -> Optional[List[str]]:
    """Enumerate present camera device interfaces via SetupDi (advisory).

    Returns None when enumeration is unavailable (non-Windows or failure).
    Note: some cameras do not register KSCATEGORY_VIDEO interfaces, so an
    empty result does NOT prove that no camera is present.
    """
    paths: List[str] = []
    any_result = False
    for guid_text in (_GUID_KSCATEGORY_VIDEO_CAMERA, _GUID_KSCATEGORY_VIDEO):
        found = _enumerate_device_interfaces(guid_text)
        if found is None:
            continue
        any_result = True
        paths.extend(found)
    if not any_result:
        return None
    seen = set()
    unique: List[str] = []
    for path in paths:
        if path not in seen:
            seen.add(path)
            unique.append(path)
    return unique


_GUID_KSCATEGORY_CAPTURE = "{65e8773d-8f56-11d0-a3b9-00a0c9223196}"
_VID_PID_RE = re.compile(r"(vid_[0-9a-f]{4}&pid_[0-9a-z]{4})")


def _extract_vid_pid(device_path: str) -> Optional[str]:
    match = _VID_PID_RE.search(device_path.lower())
    return match.group(1).upper() if match else None


def _windows_friendly_name_for_usb(vid_pid: str) -> Optional[str]:
    try:
        import winreg
        root = winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            rf"SYSTEM\CurrentControlSet\Enum\USB\{vid_pid}",
        )
        i = 0
        while True:
            try:
                inst = winreg.EnumKey(root, i)
            except OSError:
                break
            i += 1
            try:
                prop_key = winreg.OpenKey(root, inst)
                friendly, _ = winreg.QueryValueEx(prop_key, "FriendlyName")
                return str(friendly)
            except Exception:
                continue
    except Exception:
        pass
    return None


_windows_capture_names_cache: Optional[List[str]] = None


def _windows_capture_device_names() -> List[str]:
    """Best-effort friendly names of USB capture devices, in enumeration order.

    Entries are empty strings when the device driver does not provide a
    FriendlyName; callers should fall back to an indexed generic name.
    """
    global _windows_capture_names_cache
    if _windows_capture_names_cache is not None:
        return _windows_capture_names_cache
    names: List[str] = []
    if sys.platform.startswith("win"):
        paths = _enumerate_device_interfaces(_GUID_KSCATEGORY_CAPTURE) or []
        for path in paths:
            if not path.lower().startswith("\\\\?\\usb#"):
                continue
            vid_pid = _extract_vid_pid(path)
            name = _windows_friendly_name_for_usb(vid_pid) if vid_pid else None
            names.append(name or "")
    _windows_capture_names_cache = names
    return names


def _linux_device_name(index: int) -> Optional[str]:
    base = Path("/sys/class/video4linux")
    if not base.exists():
        return None
    for video in sorted(base.glob("video*")):
        name_file = video / "name"
        try:
            parts = video.name.replace("video", "").split(".")
            if parts and parts[0].isdigit() and int(parts[0]) == index and name_file.exists():
                return name_file.read_text().strip()
        except Exception:
            continue
    return None


_BACKEND_NAMES = {
    int(getattr(cv2, "CAP_DSHOW", -1)): "DirectShow",
    int(getattr(cv2, "CAP_MSMF", -2)): "MediaFoundation",
    int(getattr(cv2, "CAP_V4L2", -3)): "V4L2",
    int(getattr(cv2, "CAP_AVFOUNDATION", -4)): "AVFoundation",
    int(getattr(cv2, "CAP_ANY", -5)): "Any",
}


def backend_label(backend: int) -> str:
    return _BACKEND_NAMES.get(int(backend), str(backend))


def device_name(index: int) -> str:
    if platform.system() == "Linux":
        name = _linux_device_name(index)
        if name:
            return name
    if sys.platform.startswith("win"):
        names = _windows_capture_device_names()
        if index < len(names) and names[index]:
            return names[index]
    return f"USB Camera {index}"


class CameraStreamThread(QThread):
    frame_ready = Signal(object)
    error = Signal(str)

    def __init__(self, capture, parent=None):
        super().__init__(parent)
        self._capture = capture
        self._running = False
        self._lock = threading.Lock()
        self._latest: Optional[np.ndarray] = None

    def run(self):
        self._running = True
        consecutive_failures = 0
        while self._running:
            try:
                ok, frame = self._capture.read()
            except Exception:
                ok, frame = False, None
            if ok and frame is not None:
                consecutive_failures = 0
                with self._lock:
                    self._latest = frame
                self.frame_ready.emit(frame)
            else:
                consecutive_failures += 1
                if consecutive_failures >= 30:
                    self.error.emit("Lost video feed from camera")
                    break
                time.sleep(0.01)

    def stop(self):
        self._running = False

    def latest_frame(self) -> Optional[np.ndarray]:
        with self._lock:
            return None if self._latest is None else self._latest.copy()


class CameraManager:
    """Owns the VideoCapture lifecycle.

    - Device discovery is bounded (indexes 0..max_device_probe-1, default 0-3)
      and never uses CAP_ANY/FFmpeg for physical indexes.
    - On Windows, SetupDi enumeration short-circuits discovery when no camera
      device interfaces are present.
    - Resolution/FPS probing is lazy, cached, time-budgeted, and verifies the
      dimensions of actually captured frames.
    - Every VideoCapture is released in a finally block; a camera is never
      probed while the live stream holds it.
    """

    def __init__(self, max_device_probe: int = DEFAULT_MAX_DEVICE_PROBE,
                 backend: Optional[int] = None):
        self.max_device_probe = max(1, min(int(max_device_probe), MAX_SCAN_LIMIT))
        self._backend = backend
        self._devices: List[CameraDeviceInfo] = []
        self._formats_cache: Dict[Tuple[int, bool], List[CameraFormat]] = {}
        self._capture = None
        self._thread: Optional[CameraStreamThread] = None
        self._active_config: Optional[Tuple[int, int, int, int]] = None
        self._lock = threading.RLock()
        self._probe_locks: Dict[int, threading.Lock] = {}
        self.last_errors: List[str] = []

    @property
    def is_open(self) -> bool:
        return self._capture is not None and self._capture.isOpened()

    @property
    def active_config(self) -> Optional[Tuple[int, int, int, int]]:
        return self._active_config

    def set_backend(self, backend: Optional[int]) -> None:
        with self._lock:
            self._backend = backend

    def _backends(self) -> List[int]:
        return _backend_preference(self._backend)

    def is_streaming(self, index: int) -> bool:
        return (
            self._active_config is not None
            and self._active_config[0] == index
            and self.is_open
        )

    def list_devices(self, force: bool = False,
                     on_found: Optional[Callable[[CameraDeviceInfo], None]] = None) -> List[CameraDeviceInfo]:
        with self._lock:
            if self._devices and not force:
                return list(self._devices)
            self.last_errors = []
            devices: List[CameraDeviceInfo] = []

            # SetupDi enumeration is advisory only: some cameras (notably
            # MediaFoundation/legacy UVC devices) do not register
            # KSCATEGORY_VIDEO interfaces, so an empty result must never
            # skip the bounded index scan. A non-empty result widens the
            # scan range (still capped) so no present camera is missed.
            enumerated = _windows_camera_devices()
            scan_limit = self.max_device_probe
            if enumerated:
                scan_limit = min(MAX_SCAN_LIMIT, max(scan_limit, len(enumerated)))
            for index in range(scan_limit):
                info = self._probe_device(index)
                if info is not None:
                    devices.append(info)
                    if on_found is not None:
                        try:
                            on_found(info)
                        except Exception:
                            pass
            self._devices = devices
            return list(devices)

    def _probe_device(self, index: int) -> Optional[CameraDeviceInfo]:
        for backend in self._backends():
            cap = None
            try:
                cap = cv2.VideoCapture(index, backend)
                if not cap.isOpened():
                    self.last_errors.append(
                        f"Camera [{index}]: {backend_label(backend)} could not be opened"
                    )
                    continue
                frame = _read_frame(cap)
                if frame is not None:
                    return CameraDeviceInfo(
                        index=index,
                        name=device_name(index),
                        backend=backend_label(backend),
                    )
                self.last_errors.append(
                    f"Camera [{index}]: {backend_label(backend)} opened but produced no frame"
                )
            except Exception as exc:
                self.last_errors.append(
                    f"Camera [{index}]: {backend_label(backend)} error: {exc}"
                )
            finally:
                _safe_release(cap)
        return None

    def cached_formats(self, index: int) -> List[CameraFormat]:
        with self._lock:
            exhaustive = self._formats_cache.get((index, True))
            quick = self._formats_cache.get((index, False))
            return list(exhaustive or quick or [])

    def clear_format_cache(self, index: Optional[int] = None) -> None:
        with self._lock:
            if index is None:
                self._formats_cache.clear()
            else:
                for key in list(self._formats_cache.keys()):
                    if key[0] == index:
                        del self._formats_cache[key]

    def _probe_lock_for(self, index: int) -> threading.Lock:
        with self._lock:
            if index not in self._probe_locks:
                self._probe_locks[index] = threading.Lock()
            return self._probe_locks[index]

    def supported_formats(self, index: int, exhaustive: bool = False,
                          force: bool = False) -> List[CameraFormat]:
        key = (index, bool(exhaustive))
        with self._lock:
            if self.is_streaming(index):
                self.last_errors.append(
                    f"Camera [{index}]: streaming — stop the camera before probing formats"
                )
                return list(self._formats_cache.get(key, []))
            if not force:
                cached = self._formats_cache.get(key)
                if cached is not None:
                    return list(cached)

        probe_lock = self._probe_lock_for(index)
        with probe_lock:
            with self._lock:
                if not force:
                    cached = self._formats_cache.get(key)
                    if cached is not None:
                        return list(cached)
            formats = self._probe_formats(index, exhaustive)
            with self._lock:
                self._formats_cache[key] = formats
            return list(formats)

    def _probe_formats(self, index: int, exhaustive: bool) -> List[CameraFormat]:
        formats: List[CameraFormat] = []
        budget = PROBE_TIME_BUDGET_EXHAUSTIVE if exhaustive else PROBE_TIME_BUDGET_QUICK
        deadline = time.monotonic() + budget
        resolutions = CANDIDATE_RESOLUTIONS if exhaustive else QUICK_RESOLUTIONS

        for backend in self._backends():
            if time.monotonic() > deadline:
                break
            cap = None
            try:
                cap = cv2.VideoCapture(index, backend)
                if not cap.isOpened():
                    self.last_errors.append(
                        f"Format probe — camera [{index}]: {backend_label(backend)} could not be opened"
                    )
                    continue
                seen = set()
                for width, height in resolutions:
                    if time.monotonic() > deadline:
                        break
                    actual = self._try_resolution(cap, width, height)
                    if actual is None or actual in seen:
                        continue
                    seen.add(actual)
                    fps_options = self._probe_fps(cap, actual, exhaustive)
                    formats.append(CameraFormat(actual[0], actual[1], fps_options))
            except Exception as exc:
                self.last_errors.append(
                    f"Format probe — camera [{index}]: {backend_label(backend)} error: {exc}"
                )
            finally:
                _safe_release(cap)
            if formats:
                break

        if not formats:
            self.last_errors.append(
                f"Format probe — camera [{index}]: no requested format was accepted"
            )
        return formats

    @staticmethod
    def _try_resolution(cap, width: int, height: int) -> Optional[Tuple[int, int]]:
        try:
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
            reported_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
            reported_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
            frame = _read_frame(cap)
            if frame is None:
                return None
            fh, fw = frame.shape[:2]
            if fw <= 0 or fh <= 0:
                return None
            if (reported_w, reported_h) != (fw, fh):
                pass
            return (fw, fh)
        except Exception:
            return None

    @staticmethod
    def _probe_fps(cap, size: Tuple[int, int], exhaustive: bool) -> List[int]:
        options: List[int] = []
        try:
            current = int(round(cap.get(cv2.CAP_PROP_FPS) or 0))
            if current > 0:
                options.append(current)
        except Exception:
            pass
        if not exhaustive:
            return sorted(set(options), reverse=True) or [30]
        for fps in CANDIDATE_FPS:
            try:
                cap.set(cv2.CAP_PROP_FPS, fps)
                applied = cap.get(cv2.CAP_PROP_FPS) or 0
                if applied <= 0 or abs(applied - fps) > 1.0:
                    continue
                frame = _read_frame(cap)
                if frame is None:
                    continue
                fh, fw = frame.shape[:2]
                if (fw, fh) != tuple(size):
                    continue
                options.append(int(round(applied)))
            except Exception:
                continue
        return sorted(set(options), reverse=True) or [30]

    def open(self, index: int, width: int, height: int, fps: Optional[int] = None) -> bool:
        with self._lock:
            config = (index, width or 0, height or 0, fps or 0)
            if self._active_config == config and self.is_open:
                return True
            self.close()
            for backend in self._backends():
                cap = None
                try:
                    cap = cv2.VideoCapture(index, backend)
                    if not cap.isOpened():
                        self.last_errors.append(
                            f"Camera [{index}]: {backend_label(backend)} could not be opened"
                        )
                        continue
                    if width and height:
                        cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
                        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
                    if fps:
                        cap.set(cv2.CAP_PROP_FPS, fps)
                    frame = _read_frame(cap)
                    if frame is None:
                        self.last_errors.append(
                            f"Camera [{index}]: {backend_label(backend)} opened but produced no frame"
                        )
                        continue
                    self._capture = cap
                    self._active_config = config
                    self._thread = CameraStreamThread(cap)
                    self._thread.error.connect(self._on_stream_error)
                    self._thread.start()
                    return True
                except Exception as exc:
                    self.last_errors.append(
                        f"Camera [{index}]: {backend_label(backend)} error: {exc}"
                    )
                finally:
                    if cap is not None and self._capture is not cap:
                        _safe_release(cap)
            self._capture = None
            self._active_config = None
            return False

    def apply_config(self, index: int, width: int, height: int, fps: Optional[int]) -> bool:
        config = (index, width or 0, height or 0, fps or 0)
        if self._active_config == config and self.is_open:
            return True
        return self.open(index, width, height, fps)

    def close(self) -> None:
        with self._lock:
            thread = self._thread
            self._thread = None
            if thread is not None:
                thread.stop()
                thread.wait(2000)
            capture = self._capture
            self._capture = None
            self._active_config = None
            _safe_release(capture)

    @property
    def frame_signal(self):
        return self._thread.frame_ready if self._thread is not None else None

    @property
    def error_signal(self):
        return self._thread.error if self._thread is not None else None

    @property
    def stream_thread(self):
        return self._thread

    def grab_frame(self) -> Optional[np.ndarray]:
        if self._thread is not None:
            return self._thread.latest_frame()
        return None

    def capture_still(self) -> Optional[np.ndarray]:
        with self._lock:
            if self._capture is None:
                return None
            frame = _read_frame(self._capture, attempts=1)
            return frame

    def current_size(self) -> Tuple[int, int]:
        if self._capture is None:
            return (0, 0)
        return (int(self._capture.get(cv2.CAP_PROP_FRAME_WIDTH)),
                int(self._capture.get(cv2.CAP_PROP_FRAME_HEIGHT)))

    def _on_stream_error(self, message: str) -> None:
        self.close()

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass
