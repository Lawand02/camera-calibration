from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

import cv2
import numpy as np

from app.util.atomicio import atomic_copy, atomic_write_npz, atomic_write_text

from .checkerboard import CheckerboardPattern, detect_corners, object_points
from .dataset import Dataset, ImageRecord, ImageStatus, redetect_for_pattern


@dataclass
class StereoPair:
    pair_id: str
    left_record_id: str
    right_record_id: str
    left_record: Optional[ImageRecord] = None
    right_record: Optional[ImageRecord] = None
    status: str = "unvalidated"
    message: str = ""

    @property
    def identifier(self) -> str:
        left = self.left_record.display_name if self.left_record else self.left_record_id
        right = self.right_record.display_name if self.right_record else self.right_record_id
        return f"{self.pair_id}: {left} <-> {right}"

    def to_dict(self) -> dict:
        return {
            "pair_id": self.pair_id,
            "left_record_id": self.left_record_id,
            "right_record_id": self.right_record_id,
            "left_name": self.left_record.display_name if self.left_record else None,
            "right_name": self.right_record.display_name if self.right_record else None,
            "status": self.status,
            "message": self.message,
        }


@dataclass
class StereoCalibrationResult:
    left_camera: str
    right_camera: str
    pattern_key: str
    left_size: Tuple[int, int]
    right_size: Tuple[int, int]
    pair_count: int
    rms: float
    R: np.ndarray
    T: np.ndarray
    E: np.ndarray
    F: np.ndarray
    R1: np.ndarray = field(default_factory=lambda: np.eye(3))
    R2: np.ndarray = field(default_factory=lambda: np.eye(3))
    P1: np.ndarray = field(default_factory=lambda: np.zeros((3, 4)))
    P2: np.ndarray = field(default_factory=lambda: np.zeros((3, 4)))
    Q: np.ndarray = field(default_factory=lambda: np.zeros((4, 4)))
    K1: Optional[np.ndarray] = None
    D1: Optional[np.ndarray] = None
    K2: Optional[np.ndarray] = None
    D2: Optional[np.ndarray] = None
    timestamp: str = ""
    square_size: float = 1.0
    square_height: Optional[float] = None
    square_unit: str = "mm"
    flags: int = 0
    opencv_version: str = ""

    @property
    def effective_square_height(self) -> float:
        return self.square_size if self.square_height is None else self.square_height

    def to_dict(self) -> dict:
        def enc(x):
            return None if x is None else np.asarray(x).tolist()
        return {
            "left_camera": self.left_camera,
            "right_camera": self.right_camera,
            "pattern": self.pattern_key,
            "left_size": list(self.left_size),
            "right_size": list(self.right_size),
            "pair_count": self.pair_count,
            "rms": float(self.rms),
            "R": enc(self.R), "T": enc(self.T), "E": enc(self.E), "F": enc(self.F),
            "R1": enc(self.R1), "R2": enc(self.R2), "P1": enc(self.P1), "P2": enc(self.P2), "Q": enc(self.Q),
            "K1": enc(self.K1), "D1": enc(self.D1), "K2": enc(self.K2), "D2": enc(self.D2),
            "timestamp": self.timestamp or datetime.now().isoformat(),
            "square_size": float(self.square_size),
            "square_height": float(self.effective_square_height),
            "square_unit": self.square_unit,
            "flags": int(self.flags),
            "opencv_version": self.opencv_version,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "StereoCalibrationResult":
        def dec(key):
            value = data.get(key)
            return None if value is None else np.array(value, dtype=np.float64)
        return cls(
            left_camera=data["left_camera"],
            right_camera=data["right_camera"],
            pattern_key=data.get("pattern", ""),
            left_size=tuple(data.get("left_size", [0, 0])),
            right_size=tuple(data.get("right_size", [0, 0])),
            pair_count=int(data.get("pair_count", 0)),
            rms=float(data.get("rms", 0.0)),
            R=dec("R"), T=dec("T"), E=dec("E"), F=dec("F"),
            R1=dec("R1") if dec("R1") is not None else np.eye(3),
            R2=dec("R2") if dec("R2") is not None else np.eye(3),
            P1=dec("P1") if dec("P1") is not None else np.zeros((3, 4)),
            P2=dec("P2") if dec("P2") is not None else np.zeros((3, 4)),
            Q=dec("Q") if dec("Q") is not None else np.zeros((4, 4)),
            K1=dec("K1"), D1=dec("D1"), K2=dec("K2"), D2=dec("D2"),
            timestamp=data.get("timestamp", ""),
            square_size=float(data.get("square_size", 1.0)),
            square_height=(
                float(data["square_height"])
                if data.get("square_height") is not None
                else None
            ),
            square_unit=data.get("square_unit", "mm"),
            flags=int(data.get("flags", 0)),
            opencv_version=data.get("opencv_version", ""),
        )

    def save(self, path: Path) -> Path:
        path = Path(path)
        if path.exists():
            # Archive the previous result — never silently overwrite
            # (mirrors the monocular CalibrationStore behaviour).
            history = path.parent / "history"
            history.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            atomic_copy(path, history / f"{path.stem}_{stamp}.json")
            previous_npz = path.with_suffix(".npz")
            if previous_npz.exists():
                atomic_copy(previous_npz, history / f"{path.stem}_{stamp}.npz")
        atomic_write_text(path, json.dumps(self.to_dict(), indent=2))
        atomic_write_npz(
            path.with_suffix(".npz"),
            R=self.R, T=self.T, E=self.E, F=self.F, R1=self.R1, R2=self.R2,
            P1=self.P1, P2=self.P2, Q=self.Q,
            K1=self.K1 if self.K1 is not None else np.zeros((3, 3)),
            D1=self.D1 if self.D1 is not None else np.zeros(5),
            K2=self.K2 if self.K2 is not None else np.zeros((3, 3)),
            D2=self.D2 if self.D2 is not None else np.zeros(5),
        )
        return path

    @classmethod
    def load(cls, path: Path) -> "StereoCalibrationResult":
        data = json.loads(Path(path).read_text())
        return cls.from_dict(data)


class StereoPairManager:
    def __init__(self):
        self.pairs: List[StereoPair] = []
        self._counter = 0

    def add_pair(self, left: ImageRecord, right: ImageRecord) -> StereoPair:
        self._counter += 1
        pair = StereoPair(
            pair_id=f"pair_{self._counter:03d}",
            left_record_id=left.record_id,
            right_record_id=right.record_id,
            left_record=left,
            right_record=right,
        )
        self.pairs.append(pair)
        return pair

    def remove_pair(self, pair_id: str) -> bool:
        for i, pair in enumerate(self.pairs):
            if pair.pair_id == pair_id:
                self.pairs.pop(i)
                return True
        return False

    def clear(self) -> None:
        self.pairs.clear()
        self._counter = 0

    def auto_pair(self, left_dataset: Dataset, right_dataset: Dataset) -> int:
        self.clear()
        left_records = [r for r in left_dataset.records if r.is_detected]
        right_records = [r for r in right_dataset.records if r.is_detected]
        count = min(len(left_records), len(right_records))
        for i in range(count):
            self.add_pair(left_records[i], right_records[i])
        return count

    def validate(
        self,
        pattern: CheckerboardPattern,
        left_size: Optional[Tuple[int, int]] = None,
        right_size: Optional[Tuple[int, int]] = None,
    ) -> List[StereoPair]:
        records = []
        for pair in self.pairs:
            for rec in (pair.left_record, pair.right_record):
                if rec is not None:
                    records.append(rec)
        redetect_for_pattern(records, pattern)
        for pair in self.pairs:
            problems = []
            left, right = pair.left_record, pair.right_record
            if left is None or right is None:
                problems.append("Pair is missing one of its two images")
            else:
                if not left.is_detected:
                    problems.append("Checkerboard not detected in left image")
                if not right.is_detected:
                    problems.append("Checkerboard not detected in right image")
                if left.is_detected and right.is_detected:
                    lc = left.corners
                    rc = right.corners
                    if lc is None or rc is None or lc.shape != rc.shape:
                        problems.append("Corner layouts do not match between pair members")
                    elif lc.shape[0] != pattern.square_count:
                        problems.append(
                            f"Corner count mismatch: left={lc.shape[0]}, right={rc.shape[0]}, "
                            f"expected={pattern.square_count}"
                        )
                if left_size is not None and (left.width, left.height) != tuple(left_size):
                    problems.append(
                        f"Left image is {left.width}x{left.height}, expected {left_size[0]}x{left_size[1]}"
                    )
                if right_size is not None and (right.width, right.height) != tuple(right_size):
                    problems.append(
                        f"Right image is {right.width}x{right.height}, expected {right_size[0]}x{right_size[1]}"
                    )
            if problems:
                pair.status = "invalid"
                pair.message = "; ".join(problems)
            else:
                pair.status = "valid"
                pair.message = "OK"
        return self.pairs

    def valid_pairs(self) -> List[StereoPair]:
        return [p for p in self.pairs if p.status == "valid"]


class StereoCalibrationEngine:
    """Stereo calibration over validated pairs; detector is injectable for RGB-thermal targets."""

    def __init__(
        self,
        flags: int = 0,
        square_size: float = 1.0,
        square_unit: str = "mm",
        square_height: Optional[float] = None,
    ):
        self.flags = flags
        self.square_size = square_size
        self.square_unit = square_unit
        self.square_height = square_height

    @property
    def effective_square_height(self) -> float:
        return self.square_size if self.square_height is None else self.square_height

    def run(
        self,
        pairs: List[StereoPair],
        pattern: CheckerboardPattern,
        left_size: Tuple[int, int],
        right_size: Tuple[int, int],
        left_camera: str = "CAM1",
        right_camera: str = "CAM2",
        K1: Optional[np.ndarray] = None,
        D1: Optional[np.ndarray] = None,
        K2: Optional[np.ndarray] = None,
        D2: Optional[np.ndarray] = None,
    ) -> StereoCalibrationResult:
        expected_corners = pattern.square_count

        def _corners_ok(rec) -> bool:
            return (
                rec is not None and rec.corners is not None
                and int(rec.corners.shape[0]) == expected_corners
            )

        usable = [
            p for p in pairs
            if p.status == "valid" and _corners_ok(p.left_record) and _corners_ok(p.right_record)
        ]
        if len(usable) < 3:
            raise ValueError(f"Need at least 3 valid pairs for stereo calibration, got {len(usable)}")

        objpoints, left_pts, right_pts = [], [], []
        for pair in usable:
            objpoints.append(object_points(pattern, self.square_size, self.effective_square_height))
            left_pts.append(pair.left_record.corners.reshape(-1, 1, 2).astype(np.float64))
            right_pts.append(pair.right_record.corners.reshape(-1, 1, 2).astype(np.float64))

        rms, K1o, D1o, K2o, D2o, R, T, E, F = cv2.stereoCalibrate(
            objpoints, left_pts, right_pts,
            K1, D1, K2, D2,
            left_size,
            flags=self.flags,
        )

        rect = cv2.stereoRectify(K1o, D1o, K2o, D2o, left_size, R, T, flags=cv2.CALIB_ZERO_DISPARITY)
        R1, R2, P1, P2, Q = rect[0], rect[1], rect[2], rect[3], rect[4]

        return StereoCalibrationResult(
            left_camera=left_camera,
            right_camera=right_camera,
            pattern_key=pattern.key(),
            left_size=left_size,
            right_size=right_size,
            pair_count=len(usable),
            rms=float(rms),
            R=R, T=T, E=E, F=F, R1=R1, R2=R2, P1=P1, P2=P2, Q=Q,
            K1=K1o, D1=D1o, K2=K2o, D2=D2o,
            square_size=float(self.square_size),
            square_height=(
                float(self.square_height) if self.square_height is not None else None
            ),
            square_unit=self.square_unit,
            flags=int(self.flags),
            opencv_version=cv2.__version__,
        )
