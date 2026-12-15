from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR))

from app.core.checkerboard import CheckerboardPattern
from app.core.dataset import Dataset
from app.core.synthetic import render_checkerboard_image


@pytest.fixture
def pattern():
    return CheckerboardPattern(8, 5)


@pytest.fixture
def qapp():
    """Shared offscreen QApplication (reused if one already exists)."""
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def board_images():
    """A set of synthetic checkerboard images with varied poses."""
    images = []
    for i in range(10):
        img = render_checkerboard_image(
            inner_cols=8, inner_rows=5, square_px=50,
            warp=0.1 + 0.12 * (i % 4),
            rotation_deg=i * 11.0,
            seed=100 + i,
            canvas=(1280, 960),
        )
        canvas = np.full((960, 1280), 180, np.uint8)
        bh, bw = img.shape[:2]
        canvas[(960 - bh) // 2:(960 - bh) // 2 + bh, (1280 - bw) // 2:(1280 - bw) // 2 + bw] = img
        images.append(canvas)
    return images


def project_board(K, R, t, img_size, inner=(8, 5), square_m=0.025):
    """Render a checkerboard projected by a known camera pose (ground truth)."""
    W, H = img_size
    canvas = np.full((H, W), 160, np.uint8)
    cols, rows = inner[0] + 1, inner[1] + 1
    for i in range(rows):
        for j in range(cols):
            if (i + j) % 2:
                continue
            corners3d = np.array([
                [j * square_m, i * square_m, 0],
                [(j + 1) * square_m, i * square_m, 0],
                [(j + 1) * square_m, (i + 1) * square_m, 0],
                [j * square_m, (i + 1) * square_m, 0],
            ], np.float64)
            X = (R @ corners3d.T).T + t.reshape(1, 3)
            xh = (K @ X.T).T
            z = xh[:, 2:3]
            z[np.abs(z) < 1e-9] = 1e-9
            pts = xh[:, :2] / z
            if np.any(pts[:, 0] < 0) or np.any(pts[:, 0] >= W) or np.any(pts[:, 1] < 0) or np.any(pts[:, 1] >= H):
                continue
            cv2.fillPoly(canvas, [pts.astype(np.int32)], 255)
    return cv2.GaussianBlur(canvas, (3, 3), 0)


def make_K(f, cx, cy):
    return np.array([[f, 0, cx], [0, f, cy], [0, 0, 1]], np.float64)
