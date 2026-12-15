from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Tuple

import cv2
import numpy as np

TERMINATION = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 1e-4)


@dataclass(frozen=True)
class CheckerboardPattern:
    inner_cols: int
    inner_rows: int

    def __post_init__(self):
        if self.inner_cols < 2 or self.inner_rows < 2:
            raise ValueError("Pattern must have at least 2x2 inner corners")

    @property
    def square_count(self) -> int:
        return self.inner_cols * self.inner_rows

    @property
    def board_squares(self) -> Tuple[int, int]:
        return (self.inner_cols + 1, self.inner_rows + 1)

    def board_size(self, square_size: float = 1.0, square_height: Optional[float] = None) -> Tuple[float, float]:
        cols, rows = self.board_squares
        w = float(square_size)
        h = w if square_height is None else float(square_height)
        return (cols * w, rows * h)

    def key(self) -> str:
        return f"{self.inner_cols}x{self.inner_rows}"

    def __str__(self) -> str:
        return f"{self.inner_cols}x{self.inner_rows}"


@dataclass
class DetectionResult:
    success: bool
    corners: Optional[np.ndarray] = None
    strategy: str = ""
    message: str = ""
    refined: bool = False


def object_points(
    pattern: CheckerboardPattern,
    square_size: float = 1.0,
    square_height: Optional[float] = None,
) -> np.ndarray:
    """3D object points for the board.

    ``square_size`` is the square width (x spacing) and ``square_height`` the
    square height (y spacing); when ``square_height`` is None the squares are
    treated as square (width == height). The board origin is its first corner.
    """
    obj = np.zeros((pattern.square_count, 3), dtype=np.float32)
    obj[:, :2] = np.mgrid[0 : pattern.inner_cols, 0 : pattern.inner_rows].T.reshape(-1, 2)
    w = float(square_size)
    h = w if square_height is None else float(square_height)
    obj[:, 0] = obj[:, 0] * w
    obj[:, 1] = obj[:, 1] * h
    return obj


def detect_corners(
    image: np.ndarray,
    pattern: CheckerboardPattern,
    refine: bool = True,
) -> DetectionResult:
    if image is None or image.size == 0:
        return DetectionResult(False, message="Empty image")

    gray = image if image.ndim == 2 else cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    target = (pattern.inner_cols, pattern.inner_rows)

    found, corners = cv2.findChessboardCornersSB(gray, target, flags=cv2.CALIB_CB_EXHAUSTIVE | cv2.CALIB_CB_ACCURACY)
    strategy = "findChessboardCornersSB"
    sb_order = bool(found and corners is not None)
    if not found or corners is None:
        found, corners = cv2.findChessboardCorners(
            gray,
            target,
            flags=cv2.CALIB_CB_ADAPTIVE_THRESH | cv2.CALIB_CB_NORMALIZE_IMAGE | cv2.CALIB_CB_FAST_CHECK,
        )
        strategy = "findChessboardCorners"

    if not found or corners is None:
        return DetectionResult(False, strategy=strategy, message="Checkerboard not found")

    corners = np.asarray(corners, dtype=np.float32).reshape(-1, 1, 2)
    if sb_order:
        # findChessboardCornersSB returns corners in the reversed (rot180)
        # order relative to the canonical x-fastest ordering of
        # findChessboardCorners that object_points() uses. Verified on
        # 225/225 comparable images of the 1024x768 dataset (ordering audit in
        # tools/calibration_experiments.py). Reverse so detected points always
        # correspond 1:1 with the object points.
        corners = corners[::-1]

    refined = False
    if refine:
        refined_corners = cv2.cornerSubPix(gray, corners.copy(), (11, 11), (-1, -1), TERMINATION)
        if refined_corners is not None:
            corners = refined_corners
            refined = True

    return DetectionResult(True, corners.astype(np.float32), strategy, "Detected", refined)


LIVE_DETECT_MAX_WIDTH = 720


def detect_corners_live(
    image: np.ndarray,
    pattern: CheckerboardPattern,
    max_width: int = LIVE_DETECT_MAX_WIDTH,
) -> DetectionResult:
    if image is None or image.size == 0:
        return DetectionResult(False, message="Empty image")

    height, width = image.shape[:2]
    scale = min(1.0, max_width / float(max(width, height)))
    if scale < 1.0:
        small = cv2.resize(
            image,
            (max(1, int(width * scale)), max(1, int(height * scale))),
            interpolation=cv2.INTER_AREA,
        )
    else:
        small = image

    gray = small if small.ndim == 2 else cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    found, corners = cv2.findChessboardCornersSB(
        gray,
        (pattern.inner_cols, pattern.inner_rows),
        flags=cv2.CALIB_CB_EXHAUSTIVE,
    )
    if not found or corners is None:
        return DetectionResult(False, strategy="findChessboardCornersSB(live)", message="Checkerboard not found")

    corners = np.asarray(corners, dtype=np.float32).reshape(-1, 1, 2)
    # Same canonical ordering as detect_corners: findChessboardCornersSB
    # returns corners in the reversed (rot180) order relative to the
    # x-fastest convention used by object_points().
    corners = corners[::-1]
    if scale < 1.0:
        corners = corners / scale
    return DetectionResult(True, corners, "findChessboardCornersSB(live)", "Detected", False)


COMMON_PATTERNS: Tuple[Tuple[int, int], ...] = (
    (10, 7), (9, 6), (8, 6), (11, 8), (7, 6), (6, 6),
    (8, 5), (9, 5), (10, 6), (11, 7), (12, 8), (12, 9),
    (7, 5), (6, 5), (6, 4), (5, 5), (8, 7), (9, 7),
    (10, 8), (11, 9), (13, 9), (14, 10), (15, 11), (16, 12),
)


def _grid_is_regular(corners: np.ndarray, cols: int, rows: int) -> bool:
    if corners is None:
        return False
    try:
        grid = np.asarray(corners, dtype=np.float64).reshape(rows, cols, 2)
    except ValueError:
        return False
    horiz = np.diff(grid[:, :, 0], axis=1).ravel()
    vert = np.diff(grid[:, :, 1], axis=0).ravel()
    med_h = float(np.median(np.abs(horiz))) if horiz.size else 0.0
    med_v = float(np.median(np.abs(vert))) if vert.size else 0.0
    if med_h < 6 or med_v < 6:
        return False
    uni_h = float(np.std(horiz)) / (med_h + 1e-9)
    uni_v = float(np.std(vert)) / (med_v + 1e-9)
    return (uni_h + uni_v) < 0.8


def auto_detect_pattern(
    images: List[np.ndarray],
    candidates: Tuple[Tuple[int, int], ...] = COMMON_PATTERNS,
    sample_limit: int = 6,
    max_width: int = LIVE_DETECT_MAX_WIDTH,
) -> Optional[CheckerboardPattern]:
    """Infer the checkerboard inner-corner pattern from sample images.

    Tries each candidate pattern on downscaled samples using the fast
    exhaustive detector and returns the pattern detected on the most
    samples, requiring agreement from at least half of them.
    """
    if not images:
        return None

    samples: List[np.ndarray] = []
    for image in images[:sample_limit]:
        if image is None or getattr(image, "size", 0) == 0:
            continue
        height, width = image.shape[:2]
        scale = min(1.0, max_width / float(max(width, height)))
        if scale < 1.0:
            image = cv2.resize(
                image,
                (max(1, int(width * scale)), max(1, int(height * scale))),
                interpolation=cv2.INTER_AREA,
            )
        gray = image if image.ndim == 2 else cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        samples.append(gray)

    if not samples:
        return None

    best: Optional[Tuple[int, CheckerboardPattern]] = None
    best_count = 0
    for cols, rows in candidates:
        count = 0
        for gray in samples:
            found, corners = cv2.findChessboardCornersSB(
                gray, (cols, rows), flags=cv2.CALIB_CB_EXHAUSTIVE
            )
            if found and _grid_is_regular(corners, cols, rows):
                count += 1
        if count > best_count:
            best_count = count
            best = (count, CheckerboardPattern(cols, rows))
        if best_count >= len(samples):
            break

    if best is None:
        return None
    threshold = max(1, (len(samples) + 1) // 2)
    if best_count < threshold:
        return None
    return best[1]


def draw_corners(
    image: np.ndarray,
    corners: Optional[np.ndarray],
    pattern: Optional[CheckerboardPattern] = None,
    color: Tuple[int, int, int] = (0, 255, 0),
) -> np.ndarray:
    out = image.copy()
    if corners is None or len(corners) == 0:
        return out
    if pattern is not None:
        cv2.drawChessboardCorners(out, (pattern.inner_cols, pattern.inner_rows), corners.astype(np.float32), True)
    else:
        for pt in corners.reshape(-1, 2):
            cv2.drawMarker(out, tuple(int(round(v)) for v in pt), color, cv2.MARKER_CROSS, 12, 2)
    return out


def draw_reprojection(
    image: np.ndarray,
    detected: np.ndarray,
    reprojected: np.ndarray,
) -> np.ndarray:
    """Diagnostic overlay: detected corners (green dots), reprojected corners
    (red crosses) and reprojection-error vectors (yellow lines)."""
    out = image.copy()
    det = np.asarray(detected, dtype=np.float32).reshape(-1, 2)
    rep = np.asarray(reprojected, dtype=np.float32).reshape(-1, 2)
    for p in det:
        cv2.circle(out, tuple(int(round(v)) for v in p), 3, (0, 200, 0), -1)
    for p in rep:
        cv2.drawMarker(out, tuple(int(round(v)) for v in p), (0, 0, 255), cv2.MARKER_CROSS, 9, 1)
    for a, b in zip(det, rep):
        cv2.line(out, tuple(int(round(v)) for v in a), tuple(int(round(v)) for v in b), (0, 220, 220), 1)
    return out


def corner_coverage(corners: np.ndarray, width: int, height: int) -> np.ndarray:
    if width <= 0 or height <= 0:
        return np.zeros((0, 2), dtype=np.float32)
    pts = np.asarray(corners, dtype=np.float32).reshape(-1, 2)
    return np.clip(pts / np.array([width, height], dtype=np.float32), 0.0, 1.0)
