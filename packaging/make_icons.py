#!/usr/bin/env python3
"""Generate assets/icon.png + assets/icon.ico — checkerboard/calibration motif.

No Pillow: drawing uses OpenCV (already a runtime dependency); the ICO is
assembled manually with PNG-compressed entries (supported since Windows
Vista). Original artwork — no external/copyrighted logos.

Usage:  python packaging/make_icons.py
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
S = 512  # supersampled master; downscaled for every output size

BG = (42, 23, 15)        # BGR — dark navy #0f172a
WHITE = (255, 255, 255)
BOARD_DARK = (17, 17, 17)
RED = (68, 68, 239)      # BGR — #ef4444
SIZES = (16, 24, 32, 48, 64, 128, 256)


def rounded_mask(size: int, radius: int) -> np.ndarray:
    mask = np.zeros((size, size), np.uint8)
    cv2.rectangle(mask, (radius, 0), (size - radius, size), 255, -1)
    cv2.rectangle(mask, (0, radius), (size, size - radius), 255, -1)
    for cx, cy in ((radius, radius), (size - radius - 1, radius),
                   (radius, size - radius - 1), (size - radius - 1, size - radius - 1)):
        cv2.circle(mask, (cx, cy), radius, 255, -1)
    return mask


def draw_master() -> np.ndarray:
    """Dark rounded tile + 6x4 checkerboard + red crosshair target."""
    img = np.zeros((S, S, 4), np.uint8)
    mask = rounded_mask(S, int(S * 0.18))
    img[mask > 0] = (*BG, 255)

    sq = 64
    bw, bh = 6 * sq, 4 * sq
    x0, y0 = (S - bw) // 2, (S - bh) // 2 - 16
    cv2.rectangle(img, (x0 - 10, y0 - 10), (x0 + bw + 10, y0 + bh + 10), WHITE, -1)
    for r in range(4):
        for c in range(6):
            color = BOARD_DARK if (r + c) % 2 == 0 else WHITE
            cv2.rectangle(img, (x0 + c * sq, y0 + r * sq),
                          (x0 + (c + 1) * sq, y0 + (r + 1) * sq), color, -1)

    cx, cy = S // 2, y0 + bh // 2
    cv2.circle(img, (cx, cy), 92, RED, 10, cv2.LINE_AA)
    cv2.line(img, (cx - 132, cy), (cx + 132, cy), RED, 10, cv2.LINE_AA)
    cv2.line(img, (cx, cy - 132), (cx, cy + 132), RED, 10, cv2.LINE_AA)
    cv2.circle(img, (cx, cy), 22, RED, -1, cv2.LINE_AA)
    return img


def save_ico(path: Path, pngs: dict) -> None:
    """Minimal ICO container with PNG-compressed entries (Vista+)."""
    entries = sorted(pngs.items())
    header = struct.pack("<HHH", 0, 1, len(entries))
    offset = len(header) + 16 * len(entries)
    directory = b""
    blobs = b""
    for size, data in entries:
        dim = 0 if size >= 256 else size
        directory += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32,
                                 len(data), offset)
        blobs += data
        offset += len(data)
    path.write_bytes(header + directory + blobs)


def main() -> int:
    master = draw_master()
    ASSETS.mkdir(exist_ok=True)

    png256 = cv2.resize(master, (256, 256), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".png", png256)
    if not ok:
        print("failed to encode icon.png", file=sys.stderr)
        return 1
    (ASSETS / "icon.png").write_bytes(buf.tobytes())

    pngs = {}
    for size in SIZES:
        small = cv2.resize(master, (size, size), interpolation=cv2.INTER_AREA)
        ok, b = cv2.imencode(".png", small)
        if not ok:
            print(f"failed to encode {size}px", file=sys.stderr)
            return 1
        pngs[size] = b.tobytes()
    save_ico(ASSETS / "icon.ico", pngs)

    print(f"wrote {ASSETS / 'icon.png'} (256px)")
    print(f"wrote {ASSETS / 'icon.ico'} ({', '.join(map(str, SIZES))}px)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())