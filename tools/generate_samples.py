#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR))

import cv2
import numpy as np

from app.core.synthetic import generate_sample_set


def main():
    parser = argparse.ArgumentParser(description="Generate sample checkerboard images for testing")
    parser.add_argument("--out", type=Path, default=PROJECT_DIR / "samples", help="Output directory")
    parser.add_argument("--count", type=int, default=12)
    parser.add_argument("--cols", type=int, default=8, help="Inner corners X")
    parser.add_argument("--rows", type=int, default=5, help="Inner corners Y")
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=960)
    parser.add_argument("--mixed-resolution", action="store_true",
                        help="Also generate a second resolution group")
    parser.add_argument("--with-defects", action="store_true",
                        help="Also generate a corrupted file and a no-checkerboard image")
    args = parser.parse_args()

    out_main = args.out / f"{args.width}x{args.height}"
    paths = generate_sample_set(
        out_main,
        count=args.count,
        inner_cols=args.cols,
        inner_rows=args.rows,
        width=args.width,
        height=args.height,
    )
    print(f"Generated {len(paths)} images in {out_main}")

    if args.mixed_resolution:
        other = generate_sample_set(
            args.out / "640x480",
            count=max(4, args.count // 2),
            inner_cols=args.cols,
            inner_rows=args.rows,
            width=640,
            height=480,
            seed=99,
        )
        print(f"Generated {len(other)} images at 640x480")

    if args.with_defects:
        defect_dir = args.out / "defects"
        defect_dir.mkdir(parents=True, exist_ok=True)
        corrupt = defect_dir / "corrupted.png"
        corrupt.write_bytes(b"this is not a valid image file")
        rng = np.random.default_rng(5)
        noise_canvas = rng.integers(0, 255, (480, 640, 3), dtype=np.uint8)
        no_board = defect_dir / "no_checkerboard.png"
        cv2.imwrite(str(no_board), noise_canvas)
        print(f"Generated defect samples in {defect_dir}")


if __name__ == "__main__":
    main()
