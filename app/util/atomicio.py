"""Atomic file writes for JSON, NPZ, images and raw bytes.

Pattern: write to ``<name>.part`` in the same directory, then ``os.replace``
onto the final path. ``os.replace`` is atomic on both Windows and Linux, so
readers never observe a partially written file and an interrupted write
leaves the previous content intact (a stale ``.part`` is overwritten by the
next attempt).
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Union

import numpy as np

PathLike = Union[str, Path]


def _cleanup(tmp: Path) -> None:
    try:
        if tmp.exists():
            tmp.unlink()
    except OSError:
        pass


def atomic_write_bytes(target: PathLike, data: bytes) -> Path:
    target = Path(target)
    tmp = target.with_name(target.name + ".part")
    try:
        tmp.write_bytes(data)
        os.replace(tmp, target)
    except BaseException:
        _cleanup(tmp)
        raise
    return target


def atomic_write_text(target: PathLike, text: str) -> Path:
    return atomic_write_bytes(target, text.encode("utf-8"))


def atomic_write_npz(target: PathLike, **arrays) -> Path:
    target = Path(target)
    tmp = target.with_name(target.name + ".part")
    try:
        with open(tmp, "wb") as fh:
            np.savez(fh, **arrays)
        os.replace(tmp, target)
    except BaseException:
        _cleanup(tmp)
        raise
    return target


def atomic_write_image(target: PathLike, image) -> Path:
    """Encode via OpenCV, then write atomically (same encoder as cv2.imwrite)."""
    import cv2

    target = Path(target)
    ok, buf = cv2.imencode(target.suffix or ".jpg", image)
    if not ok:
        raise IOError(f"Failed to encode image for '{target}'")
    return atomic_write_bytes(target, buf.tobytes())


def atomic_copy(source: PathLike, target: PathLike) -> Path:
    source, target = Path(source), Path(target)
    tmp = target.with_name(target.name + ".part")
    try:
        shutil.copy2(source, tmp)
        os.replace(tmp, target)
    except BaseException:
        _cleanup(tmp)
        raise
    return target