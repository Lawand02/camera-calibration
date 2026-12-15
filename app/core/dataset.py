from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

from .checkerboard import CheckerboardPattern, DetectionResult, detect_corners, draw_corners


class ImageStatus(str, Enum):
    PENDING = "pending"
    VALID = "valid"
    DETECTED = "detected"
    FAILED_OPEN = "failed_open"
    FAILED_DIMENSIONS = "failed_dimensions"
    FAILED_CORRUPTED = "failed_corrupted"
    FAILED_DETECTION = "failed_detection"
    DUPLICATE = "duplicate"
    NEAR_DUPLICATE = "near_duplicate"


def _file_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _dhash(gray: np.ndarray, hash_size: int = 8) -> int:
    resized = cv2.resize(gray, (hash_size + 1, hash_size))
    diff = resized[:, 1:] > resized[:, :-1]
    value = 0
    for bit in diff.flatten():
        value = (value << 1) | int(bit)
    return value


def _hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


def display_status(record: "ImageRecord") -> str:
    if record.is_detected:
        if record.status in (ImageStatus.DUPLICATE, ImageStatus.NEAR_DUPLICATE):
            return "detected (duplicate)"
        return "detected"
    return record.status.value


def redetect_for_pattern(records: List["ImageRecord"], pattern: CheckerboardPattern) -> int:
    """Re-detect any record whose stored corners do not match ``pattern``.

    Corners become stale when the user changes the board pattern after the
    images were detected; feeding them to OpenCV with object points built for
    the new pattern raises a point-count mismatch error. Records that already
    match are left untouched. Returns the number of records re-detected.
    """
    expected = pattern.square_count
    redetected = 0
    for record in records:
        corners = record.corners
        count = int(corners.shape[0]) if corners is not None else 0
        if count == expected and record.detected_pattern == pattern:
            continue
        if record.image is None and not record.load_image():
            continue
        record.detect(pattern)
        redetected += 1
    return redetected


@dataclass
class ImageRecord:
    record_id: str
    source: str = "upload"
    original_path: Optional[Path] = None
    stored_path: Optional[Path] = None
    image: Optional[np.ndarray] = None
    width: int = 0
    height: int = 0
    status: ImageStatus = ImageStatus.PENDING
    detection: Optional[DetectionResult] = None
    detected_pattern: Optional[CheckerboardPattern] = None
    file_hash: str = ""
    perceptual_hash: int = 0
    message: str = ""
    overlay_path: Optional[Path] = None

    @property
    def display_name(self) -> str:
        if self.stored_path is not None:
            return self.stored_path.name
        if self.original_path is not None:
            return self.original_path.name
        return self.record_id

    @property
    def resolution(self) -> Tuple[int, int]:
        return (self.width, self.height)

    @property
    def resolution_key(self) -> str:
        return f"{self.width}x{self.height}"

    @property
    def corners(self) -> Optional[np.ndarray]:
        return self.detection.corners if self.detection is not None else None

    @property
    def is_detected(self) -> bool:
        return self.detection is not None and self.detection.success

    def load_image(self) -> bool:
        if self.image is not None:
            return True
        path = self.stored_path or self.original_path
        if path is None:
            self.status = ImageStatus.FAILED_OPEN
            self.message = "No image source"
            return False
        data = Path(path).read_bytes() if Path(path).exists() else None
        if data is None:
            self.status = ImageStatus.FAILED_OPEN
            self.message = f"File not found: {path}"
            return False
        self.file_hash = _file_hash(data)
        image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            self.status = ImageStatus.FAILED_CORRUPTED
            self.message = "Image data could not be decoded"
            return False
        self.image = image
        self.height, self.width = image.shape[:2]
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
        self.perceptual_hash = _dhash(gray)
        return True

    def detect(self, pattern: CheckerboardPattern) -> DetectionResult:
        if self.image is None and not self.load_image():
            self.detection = DetectionResult(False, message=self.message)
            return self.detection
        if self.width <= 0 or self.height <= 0:
            self.status = ImageStatus.FAILED_DIMENSIONS
            self.detection = DetectionResult(False, message="Invalid image dimensions")
            return self.detection
        result = detect_corners(self.image, pattern)
        self.detection = result
        self.detected_pattern = pattern
        if result.success:
            self.status = ImageStatus.DETECTED
        else:
            self.status = ImageStatus.FAILED_DETECTION
            self.message = result.message
        return result

    def overlay_image(self) -> Optional[np.ndarray]:
        if self.image is None or self.detection is None or not self.detection.success:
            return None
        return draw_corners(self.image, self.detection.corners)

    def to_meta(self) -> dict:
        return {
            "record_id": self.record_id,
            "source": self.source,
            "original_path": str(self.original_path) if self.original_path else None,
            "stored_path": str(self.stored_path) if self.stored_path else None,
            "width": self.width,
            "height": self.height,
            "status": self.status.value,
            "detected": self.is_detected,
            "message": self.message,
            "file_hash": self.file_hash,
        }


class Dataset:
    def __init__(self, name: str = "dataset", pattern: Optional[CheckerboardPattern] = None):
        self.name = name
        self.pattern = pattern
        self.records: List[ImageRecord] = []
        self._counter = 0

    def __len__(self) -> int:
        return len(self.records)

    def add_record(self, record: ImageRecord) -> ImageRecord:
        if not record.record_id:
            self._counter += 1
            record.record_id = f"img_{self._counter:04d}"
        self.records.append(record)
        return record

    def next_id(self) -> str:
        self._counter += 1
        return f"img_{self._counter:04d}"

    def add_image(
        self,
        path: Optional[Path] = None,
        image: Optional[np.ndarray] = None,
        source: str = "upload",
        record_id: str = "",
    ) -> ImageRecord:
        record = ImageRecord(record_id=record_id or self.next_id(), source=source, original_path=Path(path) if path else None)
        if image is not None:
            record.image = image.copy()
            record.height, record.width = image.shape[:2]
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
            record.perceptual_hash = _dhash(gray)
            import hashlib as _hl
            record.file_hash = _hl.sha256(image.tobytes()).hexdigest()
        return self.add_record(record)

    def remove(self, record_id: str) -> bool:
        for i, record in enumerate(self.records):
            if record.record_id == record_id:
                self.records.pop(i)
                return True
        return False

    def remove_records(self, record_ids: List[str]) -> int:
        removed = 0
        for rid in record_ids:
            if self.remove(rid):
                removed += 1
        return removed

    def clear(self) -> None:
        self.records.clear()
        self._counter = 0

    def get(self, record_id: str) -> Optional[ImageRecord]:
        for record in self.records:
            if record.record_id == record_id:
                return record
        return None

    def detected_records(self) -> List[ImageRecord]:
        return [r for r in self.records if r.is_detected]

    def failed_records(self) -> List[ImageRecord]:
        return [r for r in self.records if r.status in (
            ImageStatus.FAILED_OPEN, ImageStatus.FAILED_DIMENSIONS,
            ImageStatus.FAILED_CORRUPTED, ImageStatus.FAILED_DETECTION,
        )]

    def resolution_groups(self) -> Dict[Tuple[int, int], List[ImageRecord]]:
        groups: Dict[Tuple[int, int], List[ImageRecord]] = {}
        for record in self.records:
            if record.width > 0 and record.height > 0:
                groups.setdefault((record.width, record.height), []).append(record)
        return groups

    def duplicate_groups(self, near_threshold: int = 5) -> List[List[ImageRecord]]:
        groups: List[List[ImageRecord]] = []
        seen_exact: Dict[str, List[ImageRecord]] = {}
        for record in self.records:
            if record.file_hash:
                seen_exact.setdefault(record.file_hash, []).append(record)
        for group in seen_exact.values():
            if len(group) > 1:
                groups.append(group)
        used = {id(r) for group in groups for r in group}
        near: Dict[int, List[ImageRecord]] = {}
        for record in self.records:
            if id(record) in used or not record.perceptual_hash:
                continue
            placed = False
            for base_hash, members in near.items():
                if _hamming(record.perceptual_hash, base_hash) <= near_threshold:
                    members.append(record)
                    placed = True
                    break
            if not placed:
                near[record.perceptual_hash] = [record]
        for members in near.values():
            if len(members) > 1:
                groups.append(members)
        return groups

    def validate_all(self, pattern: Optional[CheckerboardPattern] = None) -> None:
        if pattern is not None:
            self.pattern = pattern
        for record in self.records:
            record.load_image()
            if record.status not in (ImageStatus.FAILED_OPEN, ImageStatus.FAILED_CORRUPTED, ImageStatus.FAILED_DIMENSIONS):
                if self.pattern is not None:
                    record.detect(self.pattern)
