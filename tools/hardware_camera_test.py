#!/usr/bin/env python3
"""Physical camera hardware test (Phase 6F).

Validates the REAL device/backend stack through the same OpenCV VideoCapture
API the application uses (app/core/camera_manager.py):

  * backend enumeration probes (index 0..N per backend)
  * camera open / frame capture
  * resolution selection — requested resolutions are PROBED and the ACTUAL
    driver-reported resolution is read back (never assumed available)
  * measured FPS over a sampling window + frame-timestamp stability
  * frame sanity (non-empty, non-black)
  * camera release and reconnect (close -> reopen cycle; a physical
    unplug test remains a manual procedure — see HARDWARE_VALIDATION.md)
  * graceful error handling when no camera is available at an index

The tool never touches calibration data and prints/records a JSON report.
It is a HARDWARE test: results are only meaningful on a machine with a
physical camera. Automated (mocked) camera coverage lives in tests/.

Usage (Windows dev venv):
    venv\\Scripts\\python.exe tools\\hardware_camera_test.py --seconds 6
    venv\\Scripts\\python.exe tools\\hardware_camera_test.py --backends dshow,msmf --json-out hardware-reports\\run.json
Usage (Linux):
    python3 tools/hardware_camera_test.py --backends v4l2 --json-out /tmp/v4l2.json
"""
from __future__ import annotations

import argparse
import json
import platform
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

try:
    import cv2
except ImportError:  # pragma: no cover
    sys.exit("ERROR: OpenCV is required (pip install opencv-python[-headless])")

BACKENDS = {
    "dshow": ("DirectShow", "cv2.CAP_DSHOW"),
    "msmf": ("MediaFoundation", "cv2.CAP_MSMF"),
    "v4l2": ("V4L2", "cv2.CAP_V4L2"),
}

# Resolutions to PROBE. Support is read back from the driver; a requested
# resolution that does not stick is recorded as unsupported, never assumed.
PROBE_RESOLUTIONS = [(1920, 1080), (1280, 720), (640, 480)]


def _api(backend: str) -> int:
    name = {"dshow": "CAP_DSHOW", "msmf": "CAP_MSMF", "v4l2": "CAP_V4L2"}[backend]
    value = getattr(cv2, name, None)
    if value is None:
        raise RuntimeError(f"this OpenCV build lacks {name}")
    return int(value)


def _open(backend: str, index: int) -> cv2.VideoCapture:
    return cv2.VideoCapture(index, _api(backend))


def _wait_for_shape(cap: cv2.VideoCapture, shape, timeout_s: float = 1.5):
    """Read frames until the frame shape matches (or timeout)."""
    deadline = time.perf_counter() + timeout_s
    frame = None
    while time.perf_counter() < deadline:
        ok, candidate = cap.read()
        if ok and candidate is not None:
            frame = candidate
            if frame.shape[:2] == shape:
                return True, frame
    return False, frame


def measure(cap: cv2.VideoCapture, seconds: float) -> dict:
    """Capture for `seconds` wall time; return FPS + stability + sanity."""
    intervals: list[float] = []
    brightness: list[float] = []
    frames = 0
    failed_reads = 0
    shape = None
    start = time.perf_counter()
    last = start
    while time.perf_counter() - start < seconds:
        ok, frame = cap.read()
        now = time.perf_counter()
        if last is not None and now > last:
            intervals.append((now - last) * 1000.0)
        last = now
        if ok and frame is not None:
            frames += 1
            shape = list(frame.shape)
            if frames % 5 == 1:
                brightness.append(float(frame.mean()))
        else:
            failed_reads += 1
    elapsed = max(time.perf_counter() - start, 1e-9)
    measured_fps = frames / elapsed
    stab = {
        "interval_mean_ms": round(statistics.fmean(intervals), 2) if intervals else None,
        "interval_stdev_ms": round(statistics.pstdev(intervals), 2) if len(intervals) > 1 else None,
        "interval_min_ms": round(min(intervals), 2) if intervals else None,
        "interval_max_ms": round(max(intervals), 2) if intervals else None,
    }
    if stab["interval_mean_ms"] and stab["interval_stdev_ms"] is not None:
        stab["jitter_ratio"] = round(stab["interval_stdev_ms"] / stab["interval_mean_ms"], 4)
    return {
        "frames_captured": frames,
        "failed_reads": failed_reads,
        "measured_fps": round(measured_fps, 2),
        "frame_shape": shape,
        "brightness_mean": round(statistics.fmean(brightness), 2) if brightness else None,
        "brightness_min": round(min(brightness), 2) if brightness else None,
        "stability": stab,
        "suspected_black_feed": bool(brightness) and statistics.fmean(brightness) < 2.0,
    }


def probe_resolution(cap: cv2.VideoCapture, width: int, height: int) -> dict:
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
    matched, _frame = _wait_for_shape(cap, (height, width))
    actual_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    actual_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    return {
        "requested": [width, height],
        "driver_actual": [actual_w, actual_h],
        "frames_matched_request": bool(matched),
        "supported": bool(matched and actual_w == width and actual_h == height),
    }


def test_backend(report: dict, backend: str, index: int, seconds: float) -> None:
    entry: dict = {"backend": backend, "label": BACKENDS[backend][0], "index": index}
    report["backend_results"].append(entry)
    cap = None
    try:
        cap = _open(backend, index)
        if not cap.isOpened():
            entry["open"] = "failed (no device or backend unavailable)"
            return
        entry["open"] = "ok"
        entry["default_resolution"] = [
            int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
            int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
        ]
        entry["driver_reported_fps"] = round(float(cap.get(cv2.CAP_PROP_FPS)), 2)

        entry["resolution_probe"] = [
            probe_resolution(cap, w, h) for (w, h) in PROBE_RESOLUTIONS
        ]
        supported = [r for r in entry["resolution_probe"] if r["supported"]]
        if supported:
            best = supported[0]  # first supported probe (largest first)
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, best["requested"][0])
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, best["requested"][1])
            _wait_for_shape(cap, (best["requested"][1], best["requested"][0]))
            entry["measured_at_resolution"] = best["requested"]
        else:
            entry["measured_at_resolution"] = "default (no probe resolution matched)"

        entry["capture"] = measure(cap, seconds)

        cap.release()
        cap = None
        entry["release"] = "ok"

        # Reconnect cycle: close -> reopen -> one frame -> release.
        time.sleep(0.5)
        cap2 = _open(backend, index)
        if cap2.isOpened():
            ok, frame = cap2.read()
            entry["reconnect"] = "ok" if (ok and frame is not None) else "opened-but-no-frame"
            cap2.release()
        else:
            entry["reconnect"] = "failed"
    except Exception as exc:  # record, never crash the run
        entry["exception"] = f"{type(exc).__name__}: {exc}"
    finally:
        if cap is not None:
            try:
                cap.release()
            except Exception:
                pass


def test_unavailable(report: dict, backend: str) -> None:
    """Graceful failure when no camera exists at a bogus index."""
    entry: dict = {"backend": backend, "index": 99, "purpose": "unavailable-camera error handling"}
    report["unavailable_results"].append(entry)
    try:
        cap = _open(backend, 99)
        entry["opened"] = bool(cap.isOpened())
        entry["graceful"] = not cap.isOpened()  # must fail cleanly, not raise
        cap.release()
    except Exception as exc:
        entry["opened"] = None
        entry["graceful"] = False
        entry["exception"] = f"{type(exc).__name__}: {exc}"


def main() -> int:
    parser = argparse.ArgumentParser(description="Physical camera hardware test")
    default_backends = "dshow,msmf" if platform.system() == "Windows" else "v4l2"
    parser.add_argument("--backends", default=default_backends,
                        help=f"comma list of {','.join(BACKENDS)} (default: {default_backends})")
    parser.add_argument("--index", type=int, default=0, help="camera index to test in depth")
    parser.add_argument("--probe-indices", default="0,1,2,3",
                        help="indices probed for openability (enumeration evidence)")
    parser.add_argument("--seconds", type=float, default=6.0, help="capture window per test")
    parser.add_argument("--json-out", default=None, help="write the JSON report here")
    args = parser.parse_args()

    backends = [b.strip().lower() for b in args.backends.split(",") if b.strip()]
    unknown = [b for b in backends if b not in BACKENDS]
    if unknown:
        parser.error(f"unknown backend(s): {unknown}; choose from {list(BACKENDS)}")
    probe_indices = [int(x) for x in args.probe_indices.split(",") if x.strip()]

    report = {
        "tool": "tools/hardware_camera_test.py",
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "platform": platform.platform(),
        "python": platform.python_version(),
        "opencv": cv2.__version__,
        "backends_requested": backends,
        "enumeration": {},
        "backend_results": [],
        "unavailable_results": [],
        "note": ("Physical-hardware evidence only. 'reconnect' verifies a "
                 "close/reopen cycle; a physical unplug test is a manual "
                 "procedure (HARDWARE_VALIDATION.md)."),
    }

    for backend in backends:
        try:
            _api(backend)
        except RuntimeError as exc:
            report["enumeration"][backend] = f"unavailable in this OpenCV build: {exc}"
            continue
        probes = {}
        for index in probe_indices:
            cap = None
            try:
                cap = _open(backend, index)
                probes[str(index)] = "opens" if cap.isOpened() else "no-device"
            except Exception as exc:
                probes[str(index)] = f"exception: {type(exc).__name__}"
            finally:
                if cap is not None:
                    try:
                        cap.release()
                    except Exception:
                        pass
        report["enumeration"][backend] = probes
        test_backend(report, backend, args.index, args.seconds)
        test_unavailable(report, backend)

    report["summary"] = {
        "backends_with_device": sorted({
            r["backend"] for r in report["backend_results"] if r.get("open") == "ok"
        }),
        "any_capture": any(
            (r.get("capture") or {}).get("frames_captured", 0) > 0
            for r in report["backend_results"]
        ),
        "graceful_unavailable": all(
            r.get("graceful") for r in report["unavailable_results"]
        ) if report["unavailable_results"] else None,
    }

    text = json.dumps(report, indent=2)
    print(text)
    if args.json_out:
        out = Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text + "\n", encoding="utf-8")
        print(f"\nwrote {out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())