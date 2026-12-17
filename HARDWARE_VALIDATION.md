# Hardware Validation — Camera Support

Status date: 2026-12-17 · Phase 6F.

**Rule: physical camera support is NEVER claimed as validated unless the
device was actually tested and the result recorded below.** Automated
(mocked) camera tests live in `tests/` and always pass without hardware;
they prove application logic, not device behavior. This file separates the
two.

- Automated hardware-independent tests: `pytest tests/` (mocked camera
  discovery/capture/error paths) — part of the 172-test suite.
- Automated hardware probe tool: `tools/hardware_camera_test.py` (cv2
  VideoCapture — the same API the app uses). Run it on any machine with a
  physical camera; it records enumeration, open, capture, resolution
  probing (actual driver read-back, never assumed), measured FPS + frame
  stability, release, reconnect (close→reopen), and graceful unavailability.
- Manual app-level procedures: below (GUI workflows, unplug handling,
  See3CAM/AXIS specifics).

Raw evidence: `hardware-reports/*.json` (committed).

---

## 1. RECORDED RESULTS

### 1.1 Windows — Integrated Camera (laptop webcam) — TESTED 2026-12-17

| Field | Value |
|---|---|
| Device | "Integrated Camera" (Windows PnP, status OK; laptop built-in) |
| OS | Windows 11 (build 26300), x64 |
| OpenCV / Python | 5.1.0 (opencv-python 5.1.0.95) / repo dev venv |
| Connection | internal (built-in) |
| Evidence | `hardware-reports/windows-integrated-camera-2026-12-17.json` |

| Metric | DirectShow (index 0) | MediaFoundation (index 0) |
|---|---|---|
| Enumeration | opens (indices 1–3: no device) | opens (indices 1–3: no device) |
| Open | ok | ok |
| Capture @1920×1080 | 46 frames, **0 failed reads** | 154 frames, **0 failed reads** |
| Measured FPS | **7.55** | **25.64** (driver reports 30.0) |
| Frame interval | mean 132.4 ms, stdev 21.7 ms, jitter 0.16 → **stable** | mean 39.0 ms, stdev 50.6 ms, jitter 1.30 → **bursty delivery** |
| Supported resolutions (probed, read back) | 1920×1080, 1280×720, 640×480 | 1920×1080, 1280×720, 640×480 |
| Driver default resolution | 640×480 | 640×480 |
| Frame sanity | mean brightness 15.9 (not black) | mean brightness 16.0 (not black) |
| Release | ok | ok |
| Reconnect (close→reopen→frame) | ok | ok |
| Unavailable index (99) | graceful (no exception) | graceful (no exception) |

Findings (recorded, app NOT modified — per project rules):

1. **MSMF delivers ~3.4× the FPS of DirectShow at 1080p on this camera**
   (25.6 vs 7.6). The application's backend preference is
   `[CAP_DSHOW, CAP_MSMF]` (DirectShow first) — unchanged; recorded here as
   hardware behavior knowledge for users (the app falls back gracefully, and
   `--diagnostics` lists both backends).
2. MSMF frame delivery is bursty on this device (jitter 1.30) — relevant if
   users time-capture; DSHOW at 1080p is slow but very stable.
3. `CAP_PROP_FPS` is unreliable via DirectShow (reported -1.0); MSMF reports
   30.0. Never trust driver-reported FPS as measured FPS — the tool measures.
4. All three probed resolutions are genuinely supported by this device
   (verified by read-back + matched frames, not by assumption).

### 1.2 Linux/WSL — V4L2 graceful-failure path — TESTED 2026-12-17

WSL2 has no `/dev/video*` devices. The tool run recorded: enumeration finds
no device at indices 0–3, no exception, `graceful_unavailable: true`.
Evidence: `hardware-reports/linux-wsl-v4l2-no-device-2026-12-17.json`.
This validates the **error path only** — NOT V4L2 hardware support.

### 1.3 Frozen-application backend visibility — RECORDED (Phase 4/5)

`--diagnostics` from both frozen bundles lists compiled-in backends
(Windows: "default DirectShow (fallback: MediaFoundation)"; available:
DirectShow, MediaFoundation, V4L2, AVFoundation, FFMPEG). Backend selection
logic is unit-tested with mocks.

---

## 2. PENDING — devices not available to the coding agent

| Camera | Interface | Intended test | Status |
|---|---|---|---|
| See3CAM_CU30 | USB (UVC) | RGB acquisition | **PENDING** — PnP-registered on the test Windows machine but NOT currently connected (Status "Unknown" in `Get-PnpDevice`). Re-run §3.3 when connected. |
| iGS612 | USB | LWIR acquisition | **PENDING** — not detected on any interface of the test machine. |
| AXIS Q8752-E | Network (bispectral RGB+LWIR) | Independent RGB and LWIR acquisition; **verify the app does not assume identical dimensions/aspect between the two streams** | **PENDING** — device not present; network probing out of scope without the device. |
| Linux V4L2 physical device | USB/PCI | Full §3.2 procedure | **PENDING** — no `/dev/video*` in WSL; requires a real Linux machine. |

No result above may be marked "passed" until filled in from an actual run.

---

## 3. Manual test procedures (repeatable)

### 3.1 Windows — app-level camera workflow (any UVC camera)

1. Settings → Privacy & security → Camera: "Let apps access your camera" =
   On (Windows privacy settings silently block enumeration otherwise).
2. Launch the app → Camera tab. The device list should show the camera
   (DirectShow is tried first, MediaFoundation as fallback).
3. Select the device → probe resolution/format → live preview with corner
   overlay → "checkerboard detected" status when a board is in view.
4. Capture one image; switch resolution; capture again (verify the app
   handles the format change).
5. **Unplug test**: disconnect the USB camera during preview — expect a
   graceful error/status message, no crash. Replug → device re-enumerates
   and can be opened again (resource release verified).
6. Close the app while streaming → reopening must work immediately
   (exclusive-access release).
7. Automated backend probe: `venv\Scripts\python.exe tools\hardware_camera_test.py --seconds 6`.

### 3.2 Linux — V4L2

1. `ls /dev/video*` and `v4l2-ctl --list-devices` (if v4l-utils installed).
2. Permissions: user in `video` group or ACL access (`ls -l /dev/video*`).
3. App → Camera tab → V4L2 backend enumerates the device; probe formats;
   preview; capture; resolution switch.
4. Unplug/replug + close-while-streaming checks as §3.1 steps 5–6.
5. Automated probe: `python3 tools/hardware_camera_test.py --backends v4l2 --seconds 6`.
6. DEB-installed app: `/usr/bin/camera-calibration --diagnostics` must list
   V4L2; GUI needs the X11/Wayland runtime deps (launcher error message is
   actionable when they are missing).

### 3.3 See3CAM_CU30 (USB RGB)

1. Confirm Device Manager → *Imaging devices* → See3CAM_CU30 (no warning
   icon). If a "DFU Device" appears instead, the camera is in firmware mode —
   reconnect/power-cycle.
2. Try a direct USB port (avoid hubs); USB 3.0 port preferred for 1080p.
3. Run §3.1 (app) + the automated tool; record **actually supported**
   resolutions from the probe read-back (do not assume 1080p/30 is available
   at every USB tier).
4. Measure FPS at the chosen resolution; check frame stability over ≥30 s.

### 3.4 iGS612 (USB LWIR)

1. As §3.3 (enumerate, port, permissions).
2. LWIR streams are typically 12-bit delivered as 8/16-bit mono — verify the
   app's detection/capture path handles the actual pixel format (grayscale
   vs BGR conversion) and record the observed frame shape.
3. Record supported resolutions/FPS from the tool probe; stability ≥30 s.

### 3.5 AXIS Q8752-E (network, bispectral)

1. Reachability: ping/RTSP from the test machine; confirm both RGB and LWIR
   streams are independently addressable.
2. Acquire **each stream separately** through the app; record resolution,
   aspect ratio and FPS of each.
3. **Dimension-independence check**: confirm RGB and LWIR streams have
   different (or at least independently reported) dimensions where the
   device differs, and that no app step assumes identical dimensions/aspect
   between the two streams (stereo pair validation must handle mismatched
   sizes per its existing geometry rules — do not "fix" the app to force
   matching sizes; record actual behavior).
4. Network-drop test: unplug Ethernet mid-stream → graceful error, no crash;
   reconnect → streams recoverable.

---

## 4. Recording template (copy per device/run)

```
Device/model:
Interface (USB/network/internal):
OS + version / build:
Backend(s) tested:
Connection details (port, IP, driver version):
Date/time (UTC):
Enumerated resolutions (actual, read back):
Measured FPS per resolution:
Frame stability (interval mean/stdev/jitter, ≥30 s):
Frame sanity (shape, brightness/black-feed check):
Release / reconnect:
Unplug/reconnect behavior:
Error messages observed:
App logs / evidence file(s):
Pass/Fail per check:
Tester:
```

---

## 5. Privacy & safety notes

- Testing a webcam lights its privacy/indicator LED — owner consent was
  obtained for the 2026-12-17 Integrated Camera run.
- The tools never store images; only numeric metrics + JSON reports.
- Run hardware tests only on machines you are allowed to use.