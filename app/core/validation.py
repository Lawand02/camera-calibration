from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from .checkerboard import CheckerboardPattern
from .dataset import Dataset, ImageRecord, ImageStatus, _hamming


@dataclass
class ValidationResult:
    record_id: str
    display_name: str
    width: int
    height: int
    status: ImageStatus
    message: str
    detected: bool
    corner_count: int = 0
    expected_corners: int = 0
    duplicate_of: Optional[str] = None


@dataclass
class ResolutionGroupReport:
    width: int
    height: int
    record_ids: List[str] = field(default_factory=list)
    detected_count: int = 0
    valid_for_calibration: int = 0


@dataclass
class ValidationReport:
    total_images: int = 0
    detected_count: int = 0
    failed_count: int = 0
    duplicate_count: int = 0
    near_duplicate_count: int = 0
    valid_for_calibration: int = 0
    pattern: str = ""
    results: List[ValidationResult] = field(default_factory=list)
    resolution_groups: List[ResolutionGroupReport] = field(default_factory=list)
    duplicates: List[Tuple[str, str, str]] = field(default_factory=list)

    @property
    def failed_results(self) -> List[ValidationResult]:
        return [r for r in self.results if not r.detected and r.status not in (ImageStatus.DUPLICATE, ImageStatus.NEAR_DUPLICATE)]

    def summary_lines(self) -> List[str]:
        lines = [
            f"Total images: {self.total_images}",
            f"Checkerboards detected: {self.detected_count}",
            f"Failed detections: {self.failed_count}",
            f"Exact duplicates: {self.duplicate_count}",
            f"Near duplicates: {self.near_duplicate_count}",
            f"Valid images available for calibration: {self.valid_for_calibration}",
            f"Checkerboard pattern: {self.pattern}",
        ]
        if self.duplicate_count + self.near_duplicate_count > 0:
            lines.append(
                "Note: duplicates are detected but excluded from calibration "
                "to avoid over-weighting repeated views."
            )
        for group in self.resolution_groups:
            lines.append(
                f"  Resolution {group.width}x{group.height}: "
                f"{len(group.record_ids)} images, {group.detected_count} detected, "
                f"{group.valid_for_calibration} valid"
            )
        return lines

    def to_dict(self) -> dict:
        return {
            "total_images": self.total_images,
            "detected_count": self.detected_count,
            "failed_count": self.failed_count,
            "duplicate_count": self.duplicate_count,
            "near_duplicate_count": self.near_duplicate_count,
            "valid_for_calibration": self.valid_for_calibration,
            "pattern": self.pattern,
            "results": [
                {
                    "record_id": r.record_id,
                    "display_name": r.display_name,
                    "width": r.width,
                    "height": r.height,
                    "status": r.status.value,
                    "message": r.message,
                    "detected": r.detected,
                    "corner_count": r.corner_count,
                    "expected_corners": r.expected_corners,
                    "duplicate_of": r.duplicate_of,
                }
                for r in self.results
            ],
            "resolution_groups": [
                {
                    "width": g.width,
                    "height": g.height,
                    "record_ids": g.record_ids,
                    "detected_count": g.detected_count,
                    "valid_for_calibration": g.valid_for_calibration,
                }
                for g in self.resolution_groups
            ],
            "duplicates": [{"first": a, "second": b, "kind": k} for a, b, k in self.duplicates],
        }


def validate_records(dataset: Dataset, pattern: Optional[CheckerboardPattern] = None) -> ValidationReport:
    if pattern is not None:
        dataset.pattern = pattern
    pattern = dataset.pattern
    report = ValidationReport(pattern=str(pattern) if pattern else "")
    expected_corners = pattern.square_count if pattern else 0

    for record in dataset.records:
        if record.image is None:
            record.load_image()
        if record.status in (ImageStatus.FAILED_OPEN, ImageStatus.FAILED_CORRUPTED):
            pass
        elif record.width <= 0 or record.height <= 0:
            record.status = ImageStatus.FAILED_DIMENSIONS
            record.message = "Invalid image dimensions"
        elif pattern is not None and (
            record.detection is None or record.detected_pattern != pattern
        ):
            record.detect(pattern)

    dup_map: Dict[str, str] = {}
    for record in dataset.records:
        if record.file_hash and record.file_hash in dup_map:
            record.status = ImageStatus.DUPLICATE
            record.message = f"Duplicate of {dup_map[record.file_hash]}"
            report.duplicates.append((dup_map[record.file_hash], record.record_id, "exact"))
        elif record.file_hash:
            dup_map[record.file_hash] = record.record_id

    near_groups = dataset.duplicate_groups()
    for group in near_groups:
        primary = group[0]
        for member in group[1:]:
            if member.status not in (ImageStatus.DUPLICATE,):
                member.status = ImageStatus.NEAR_DUPLICATE
                member.message = f"Near duplicate of {primary.record_id}"
                report.duplicates.append((primary.record_id, member.record_id, "near"))

    for record in dataset.records:
        corners = record.corners
        corner_count = int(corners.shape[0]) if corners is not None else 0
        report.results.append(
            ValidationResult(
                record_id=record.record_id,
                display_name=record.display_name,
                width=record.width,
                height=record.height,
                status=record.status,
                message=record.message,
                detected=record.is_detected,
                corner_count=corner_count,
                expected_corners=expected_corners,
                duplicate_of=None,
            )
        )
        if record.is_detected and expected_corners and corner_count != expected_corners:
            record.message = f"Corner count mismatch: got {corner_count}, expected {expected_corners}"
            record.status = ImageStatus.FAILED_DETECTION

    report.total_images = len(dataset.records)
    report.detected_count = sum(1 for r in dataset.records if r.is_detected)
    report.failed_count = sum(
        1 for r in dataset.records
        if r.status in (ImageStatus.FAILED_OPEN, ImageStatus.FAILED_DIMENSIONS,
                        ImageStatus.FAILED_CORRUPTED, ImageStatus.FAILED_DETECTION)
    )
    report.duplicate_count = sum(1 for r in dataset.records if r.status == ImageStatus.DUPLICATE)
    report.near_duplicate_count = sum(1 for r in dataset.records if r.status == ImageStatus.NEAR_DUPLICATE)
    report.valid_for_calibration = sum(
        1 for r in dataset.records
        if r.is_detected and r.status not in (ImageStatus.DUPLICATE, ImageStatus.NEAR_DUPLICATE)
    )

    for (width, height), records in sorted(dataset.resolution_groups().items()):
        group = ResolutionGroupReport(width=width, height=height, record_ids=[r.record_id for r in records])
        group.detected_count = sum(1 for r in records if r.is_detected)
        group.valid_for_calibration = sum(
            1 for r in records
            if r.is_detected and r.status not in (ImageStatus.DUPLICATE, ImageStatus.NEAR_DUPLICATE)
        )
        report.resolution_groups.append(group)

    return report
