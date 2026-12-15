from __future__ import annotations

from pathlib import Path
from typing import Optional, Tuple

import cv2
import numpy as np


def render_checkerboard_image(
    inner_cols: int = 8,
    inner_rows: int = 5,
    square_px: int = 60,
    border_squares: int = 1,
    warp: float = 0.0,
    rotation_deg: float = 0.0,
    noise: int = 4,
    seed: Optional[int] = None,
    canvas: Optional[Tuple[int, int]] = None,
) -> np.ndarray:
    rng = np.random.default_rng(seed)
    cols, rows = inner_cols + 1, inner_rows + 1
    board_w, board_h = cols * square_px, rows * square_px
    bw = board_w + 2 * border_squares * square_px
    bh = board_h + 2 * border_squares * square_px
    if canvas is not None:
        bw, bh = max(bw, canvas[0]), max(bh, canvas[1])

    img = np.full((bh, bw), 200, dtype=np.uint8)
    ox = (bw - board_w) // 2
    oy = (bh - board_h) // 2
    for i in range(rows):
        for j in range(cols):
            value = 255 if (i + j) % 2 == 0 else 0
            img[oy + i * square_px : oy + (i + 1) * square_px,
                ox + j * square_px : ox + (j + 1) * square_px] = value

    if rotation_deg:
        M = cv2.getRotationMatrix2D((bw / 2, bh / 2), rotation_deg, 1.0)
        img = cv2.warpAffine(img, M, (bw, bh), borderMode=cv2.BORDER_REPLICATE)

    if warp > 0:
        d = warp * square_px
        src = np.float32([[0, 0], [bw, 0], [bw, bh], [0, bh]])
        dst = np.float32([
            [d * 0.5, d], [bw - d, d * 0.3],
            [bw - d * 0.4, bh - d * 0.6], [d, bh - d * 0.2],
        ])
        M = cv2.getPerspectiveTransform(src, dst)
        img = cv2.warpPerspective(img, M, (bw, bh), borderMode=cv2.BORDER_REPLICATE)

    img = cv2.GaussianBlur(img, (3, 3), 0)
    if noise > 0:
        pert = rng.integers(-noise, noise + 1, img.shape, dtype=np.int16)
        img = np.clip(img.astype(np.int16) + pert, 0, 255).astype(np.uint8)
    return img


def generate_sample_set(
    out_dir: Path,
    count: int = 12,
    inner_cols: int = 8,
    inner_rows: int = 5,
    width: int = 1280,
    height: int = 960,
    seed: int = 0,
) -> list:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for i in range(count):
        board = render_checkerboard_image(
            inner_cols=inner_cols,
            inner_rows=inner_rows,
            square_px=50,
            warp=0.15 + 0.1 * ((i * 7) % 5) / 4.0,
            rotation_deg=(i * 37) % 360 * 0.15,
            seed=seed + i,
            canvas=(width, height),
        )
        bh, bw = board.shape[:2]
        canvas = np.full((height, width), 180, dtype=np.uint8)
        x = (width - bw) // 2
        y = (height - bh) // 2
        canvas[y : y + bh, x : x + bw] = board
        path = out_dir / f"sample_{i:03d}.png"
        cv2.imwrite(str(path), canvas)
        paths.append(path)
    return paths
