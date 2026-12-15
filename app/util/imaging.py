from __future__ import annotations

from typing import Optional, Tuple

import cv2
import numpy as np
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtCore import Qt


def bgr_to_rgb(image: np.ndarray) -> np.ndarray:
    if image is None:
        return None
    if image.ndim == 2:
        return cv2.cvtColor(image, cv2.COLOR_GRAY2RGB)
    return cv2.cvtColor(image, cv2.COLOR_BGR2RGB)


def ndarray_to_qimage(image: np.ndarray) -> Optional[QImage]:
    if image is None or image.size == 0:
        return None
    rgb = bgr_to_rgb(image)
    if rgb.ndim == 2:
        rgb = cv2.cvtColor(rgb, cv2.COLOR_GRAY2RGB)
    height, width = rgb.shape[:2]
    bytes_per_line = 3 * width
    qimg = QImage(rgb.data, width, height, bytes_per_line, QImage.Format_RGB888)
    return qimg.copy()


def ndarray_to_pixmap(image: np.ndarray, max_size: Optional[Tuple[int, int]] = None) -> Optional[QPixmap]:
    qimg = ndarray_to_qimage(image)
    if qimg is None:
        return None
    pixmap = QPixmap.fromImage(qimg)
    if max_size is not None:
        pixmap = pixmap.scaled(max_size[0], max_size[1], Qt.KeepAspectRatio, Qt.SmoothTransformation)
    return pixmap


def thumbnail(image: np.ndarray, size: int = 64) -> Optional[np.ndarray]:
    if image is None:
        return None
    height, width = image.shape[:2]
    scale = size / max(height, width)
    if scale >= 1.0:
        return image.copy()
    return cv2.resize(image, (max(1, int(width * scale)), max(1, int(height * scale))), interpolation=cv2.INTER_AREA)


def overlay_on(image: np.ndarray, overlay: np.ndarray, alpha: float = 0.9) -> np.ndarray:
    out = image.copy()
    mask = np.any(overlay != image, axis=2) if overlay.ndim == 3 else overlay != image
    if overlay.ndim == 3 and out.ndim == 3:
        out[mask] = (alpha * overlay[mask] + (1 - alpha) * out[mask]).astype(np.uint8)
    return out
