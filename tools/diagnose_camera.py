"""Scan for usable cameras and report why each device index fails.

Run inside the project folder:
    Windows:  python tools/diagnose_camera.py
    WSL:      python3 tools/diagnose_camera.py   (expected: no cameras - see hints)
"""
from __future__ import annotations

import platform
import sys

import cv2


def backends():
    system = platform.system()
    if system == "Windows":
        return [("DirectShow", cv2.CAP_DSHOW), ("MediaFoundation", cv2.CAP_MSMF)]
    if system == "Linux":
        return [("V4L2", cv2.CAP_V4L2)]
    return [("AVFoundation", cv2.CAP_AVFOUNDATION)]


def main() -> int:
    print(f"Platform : {platform.system()} {platform.release()}")
    print(f"Python   : {sys.version.split()[0]} ({sys.executable})")
    print(f"OpenCV   : {cv2.__version__}")
    print("-" * 62)
    found = 0
    for index in range(8):
        for name, backend in backends():
            cap = cv2.VideoCapture(index, backend)
            if not cap.isOpened():
                cap.release()
                continue
            ok, frame = cap.read()
            cap.release()
            if ok and frame is not None:
                h, w = frame.shape[:2]
                print(f"[{index}] {name}: OK  {w}x{h}")
                found += 1
                break
            print(f"[{index}] {name}: opened but produced NO frame")
    print("-" * 62)
    if found == 0:
        print("No camera returned a frame. Check:")
        print("  * Windows Settings > Privacy & security > Camera >")
        print("    'Camera access' ON and 'Let desktop apps access your camera' ON")
        print("  * No other app (Teams / Zoom / browser) is holding the camera")
        print("  * Antivirus 'ransomware protection' is not blocking python.exe")
        print("  * Running inside WSL? The Windows webcam is NOT visible from WSL;")
        print("    install PySide6 in Windows Python and run the app natively:")
        print('    "C:\\Program Files\\Python313\\python.exe" -m pip install PySide6')
        return 1
    print(f"{found} usable camera(s) - the app's Live Camera tab should list them.")
    return 0


if __name__ == "__main__":
    sys.exit(main())