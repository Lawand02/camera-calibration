from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

import cv2
import numpy as np

from .checkerboard import (
    CheckerboardPattern, DetectionResult, detect_corners, draw_corners,
    draw_reprojection, object_points,
)
from .dataset import ImageRecord, redetect_for_pattern

# Named monocular calibration models (distortion parameterisations).
# FULL_MODEL preserves the historical behaviour (flags=0); FIX_K3 uses
# exactly cv2.CALIB_FIX_K3 and nothing else.
CALIB_MODEL_FULL = "FULL_MODEL"
CALIB_MODEL_FIX_K3 = "FIX_K3"


def calibration_model_flags(model: str) -> int:
    """OpenCV flags for a named calibration model (exactly that model's flags)."""
    if model == CALIB_MODEL_FULL:
        return 0
    if model == CALIB_MODEL_FIX_K3:
        return int(cv2.CALIB_FIX_K3)
    raise ValueError(f"Unknown calibration model: {model!r}")


def distortion_model_name(flags: int) -> str:
    """Named model for raw OpenCV flags (CALIB_FIX_K3 bit set -> FIX_K3)."""
    return CALIB_MODEL_FIX_K3 if (int(flags) & cv2.CALIB_FIX_K3) else CALIB_MODEL_FULL


@dataclass
class ImagePose:
    record_id: str
    display_name: str
    rvec: np.ndarray
    tvec: np.ndarray
    rotation_matrix: np.ndarray
    error: float

    def to_dict(self) -> dict:
        return {
            "record_id": self.record_id,
            "display_name": self.display_name,
            "rvec": self.rvec.tolist(),
            "tvec": self.tvec.tolist(),
            "rotation_matrix": self.rotation_matrix.tolist(),
            "error": float(self.error),
        }


@dataclass
class UndistortionValidation:
    record_id: str
    redetected: bool
    mean_displacement_px: float = -1.0
    message: str = ""


@dataclass
class CalibrationResult:
    camera_name: str
    resolution_key: str
    pattern_key: str
    pattern_cols: int
    pattern_rows: int
    image_width: int
    image_height: int
    image_count: int
    rms: float
    K: np.ndarray
    D: np.ndarray
    per_image: List[ImagePose] = field(default_factory=list)
    undistortion_validation: List[UndistortionValidation] = field(default_factory=list)
    timestamp: str = ""
    directory: Optional[str] = None
    coverage: List[Dict] = field(default_factory=list)
    square_size: float = 1.0
    square_height: Optional[float] = None
    square_unit: str = "mm"
    flags: int = 0
    distortion_model: str = ""
    opencv_version: str = ""
    error_stats: Dict = field(default_factory=dict)
    pose_diversity: Dict = field(default_factory=dict)
    undistortion_crop_fraction: float = -1.0

    @property
    def resolution(self) -> Tuple[int, int]:
        return (self.image_width, self.image_height)

    @property
    def effective_square_height(self) -> float:
        """Square height in world units; falls back to square_size for square boards."""
        return self.square_size if self.square_height is None else self.square_height

    @property
    def board_size(self) -> Tuple[float, float]:
        return (
            (self.pattern_cols + 1) * self.square_size,
            (self.pattern_rows + 1) * self.effective_square_height,
        )

    @property
    def resolution_key_property(self) -> str:
        return self.resolution_key

    def to_dict(self) -> dict:
        return {
            "camera_name": self.camera_name,
            "resolution_key": self.resolution_key,
            "pattern": self.pattern_key,
            "pattern_cols": self.pattern_cols,
            "pattern_rows": self.pattern_rows,
            "image_size": [self.image_width, self.image_height],
            "image_count": self.image_count,
            "rms": float(self.rms),
            "K": self.K.tolist(),
            "D": self.D.tolist(),
            "per_image": [p.to_dict() for p in self.per_image],
            "undistortion_validation": [
                {"record_id": v.record_id, "redetected": v.redetected,
                 "mean_displacement_px": float(v.mean_displacement_px), "message": v.message}
                for v in self.undistortion_validation
            ],
            "timestamp": self.timestamp or datetime.now().isoformat(),
            "coverage": self.coverage,
            "square_size": float(self.square_size),
            "square_height": float(self.effective_square_height),
            "square_unit": self.square_unit,
            "flags": int(self.flags),
            "distortion_model": self.distortion_model or distortion_model_name(self.flags),
            "opencv_version": self.opencv_version,
            "error_stats": self.error_stats,
            "pose_diversity": self.pose_diversity,
            "undistortion_crop_fraction": float(self.undistortion_crop_fraction),
        }

    @classmethod
    def from_dict(cls, data: dict, directory: Optional[Path] = None) -> "CalibrationResult":
        size = data.get("image_size", [0, 0])
        per_image = [
            ImagePose(
                record_id=p["record_id"],
                display_name=p.get("display_name", p["record_id"]),
                rvec=np.array(p["rvec"], dtype=np.float64),
                tvec=np.array(p["tvec"], dtype=np.float64),
                rotation_matrix=np.array(p["rotation_matrix"], dtype=np.float64),
                error=float(p["error"]),
            )
            for p in data.get("per_image", [])
        ]
        undist = [
            UndistortionValidation(**v) for v in data.get("undistortion_validation", [])
        ]
        return cls(
            camera_name=data.get("camera_name", ""),
            resolution_key=data.get("resolution_key", f"{size[0]}x{size[1]}"),
            pattern_key=data.get("pattern", ""),
            pattern_cols=int(data.get("pattern_cols", 0)),
            pattern_rows=int(data.get("pattern_rows", 0)),
            image_width=int(size[0]),
            image_height=int(size[1]),
            image_count=int(data.get("image_count", 0)),
            rms=float(data.get("rms", 0.0)),
            K=np.array(data["K"], dtype=np.float64),
            D=np.array(data["D"], dtype=np.float64),
            per_image=per_image,
            undistortion_validation=undist,
            timestamp=data.get("timestamp", ""),
            directory=str(directory) if directory else data.get("directory"),
            coverage=data.get("coverage", []),
            square_size=float(data.get("square_size", 1.0)),
            square_height=(
                float(data["square_height"])
                if data.get("square_height") is not None
                else None
            ),
            square_unit=data.get("square_unit", "mm"),
            flags=int(data.get("flags", 0)),
            distortion_model=(data.get("distortion_model", "")
                               or distortion_model_name(int(data.get("flags", 0)))),
            opencv_version=data.get("opencv_version", ""),
            error_stats=dict(data.get("error_stats") or {}),
            pose_diversity=dict(data.get("pose_diversity") or {}),
            undistortion_crop_fraction=float(data.get("undistortion_crop_fraction", -1.0)),
        )

    def summary_lines(self) -> List[str]:
        unit = self.square_unit
        board_w, board_h = self.board_size
        squares_cols, squares_rows = self.pattern_cols + 1, self.pattern_rows + 1
        square_h = self.effective_square_height
        if abs(square_h - self.square_size) < 1e-9:
            square_desc = f"{self.square_size:g} {unit} (square)"
        else:
            square_desc = f"{self.square_size:g} x {square_h:g} {unit} (W x H)"
        lines = [
            f"Camera: {self.camera_name}",
            f"Resolution: {self.image_width}x{self.image_height}",
            f"Pattern: {self.pattern_key} inner corners ({squares_cols}x{squares_rows} squares)",
            f"Square size: {square_desc}",
            f"Board size: {board_w:g} x {board_h:g} {unit}",
            f"Images used: {self.image_count}",
            f"RMS reprojection error: {self.rms:.4f} px",
        ]
        stats = self.error_stats
        if stats:
            lines.append(
                f"Per-image error: mean {stats['mean']:.4f}  median {stats['median']:.4f}  "
                f"std {stats['std']:.4f}  min {stats['min']:.4f}  max {stats['max']:.4f} px  "
                f"(>2 px: {stats['count_gt_2px']})"
            )
        pose = self.pose_diversity
        if pose:
            lines.append(
                f"Pose diversity: rotation {pose['rot_deg_mean']:.1f}-{pose['rot_deg_max']:.1f} deg, "
                f"depth {pose['tz_min']:.0f}-{pose['tz_max']:.0f} {unit}"
            )
        if self.undistortion_crop_fraction >= 0.0:
            lines.append(
                f"Undistortion crop (alpha=0): {self.undistortion_crop_fraction * 100:.1f}% of frame"
            )
        lines.append(
            f"Distortion model: {self.distortion_model or distortion_model_name(self.flags)} "
            f"(OpenCV flags: {int(self.flags)})"
        )
        if self.opencv_version:
            lines.append(f"OpenCV: {self.opencv_version}")
        lines += [
            "",
            "Intrinsics (K):",
            f"  fx={self.K[0,0]:.2f}  fy={self.K[1,1]:.2f}",
            f"  cx={self.K[0,2]:.2f}  cy={self.K[1,2]:.2f}",
            f"Distortion: {np.array2string(self.D.ravel(), precision=4)}",
            "",
            f"Per-image extrinsics (translation in {unit}):",
        ]
        for pose in self.per_image:
            lines.append(
                f"  {pose.display_name}: |t|={np.linalg.norm(pose.tvec):.3f} {unit} "
                f"reproj={pose.error:.4f} px"
            )
        return lines


class CalibrationEngine:
    """Single calibration implementation shared by live-camera and upload workflows."""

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

    def calibrate(
        self,
        records: List[ImageRecord],
        pattern: CheckerboardPattern,
        camera_name: str,
        resolution: Optional[Tuple[int, int]] = None,
        validate_undistortion: bool = True,
        store=None,
        progress: Optional[Callable[[int, int, str], None]] = None,
    ) -> CalibrationResult:
        redetect_for_pattern(records, pattern)
        expected_corners = pattern.square_count
        usable = [
            r for r in records
            if r.is_detected and r.image is not None
            and r.corners is not None and int(r.corners.shape[0]) == expected_corners
        ]
        if len(usable) < 3:
            raise ValueError(f"Need at least 3 valid images for calibration, got {len(usable)}")

        resolutions = {(r.width, r.height) for r in usable}
        if len(resolutions) > 1:
            raise ValueError(f"Refusing to mix resolutions in one calibration: {sorted(resolutions)}")
        image_size = next(iter(resolutions))

        objpoints, imgpoints = [], []
        for record in usable:
            objpoints.append(object_points(pattern, self.square_size, self.effective_square_height))
            imgpoints.append(record.corners.reshape(-1, 1, 2).astype(np.float64))

        total = len(usable)
        steps = total * (2 if validate_undistortion else 1)
        if progress is not None:
            progress(0, steps, f"Calibrating {total} images...")

        rms, K, D, rvecs, tvecs = cv2.calibrateCamera(
            objpoints, imgpoints, image_size, None, None, flags=self.flags
        )

        done = 0
        per_image: List[ImagePose] = []
        total_errors = []
        for record, rvec, tvec in zip(usable, rvecs, tvecs):
            done += 1
            if progress is not None:
                progress(done, steps, f"Reprojection check {done}/{steps}: {record.display_name}")
            if store is not None:
                try:
                    overlay = draw_corners(record.image, record.corners, pattern)
                    store.save_overlay(camera_name, f"{image_size[0]}x{image_size[1]}", record.record_id, overlay)
                except Exception:
                    pass
            projected, _ = cv2.projectPoints(
                object_points(pattern, self.square_size, self.effective_square_height), rvec, tvec, K, D
            )
            error = float(cv2.norm(record.corners.reshape(-1, 1, 2), projected, cv2.NORM_L2) / np.sqrt(len(projected)))
            if store is not None:
                try:
                    diag = draw_reprojection(record.image, record.corners, projected)
                    store.save_reprojection(camera_name, f"{image_size[0]}x{image_size[1]}", record.record_id, diag)
                except Exception:
                    pass
            rotation, _ = cv2.Rodrigues(rvec)
            per_image.append(
                ImagePose(
                    record_id=record.record_id,
                    display_name=record.display_name,
                    rvec=rvec.reshape(3),
                    tvec=tvec.reshape(3),
                    rotation_matrix=rotation,
                    error=error,
                )
            )
            total_errors.append(error * error)

        overall_rms = float(np.sqrt(np.mean(total_errors))) if total_errors else float(rms)

        errors_arr = np.asarray([p.error for p in per_image], dtype=np.float64)
        error_stats: Dict = {}
        if errors_arr.size:
            error_stats = {
                "mean": float(errors_arr.mean()),
                "median": float(np.median(errors_arr)),
                "std": float(errors_arr.std()),
                "min": float(errors_arr.min()),
                "max": float(errors_arr.max()),
                "p95": float(np.percentile(errors_arr, 95)),
                "count_gt_2px": int((errors_arr > 2.0).sum()),
            }
        rvec_arr = np.asarray([p.rvec for p in per_image], dtype=np.float64).reshape(-1, 3)
        tvec_arr = np.asarray([p.tvec for p in per_image], dtype=np.float64).reshape(-1, 3)
        rot_deg = np.degrees(np.linalg.norm(rvec_arr, axis=1)) if rvec_arr.size else np.zeros(0)
        pose_diversity: Dict = {}
        if rot_deg.size:
            pose_diversity = {
                "rot_deg_mean": float(rot_deg.mean()),
                "rot_deg_max": float(rot_deg.max()),
                "tz_min": float(tvec_arr[:, 2].min()),
                "tz_max": float(tvec_arr[:, 2].max()),
                "tx_range": [float(tvec_arr[:, 0].min()), float(tvec_arr[:, 0].max())],
                "ty_range": [float(tvec_arr[:, 1].min()), float(tvec_arr[:, 1].max())],
            }

        undist_results: List[UndistortionValidation] = []
        resolution_key = f"{image_size[0]}x{image_size[1]}"
        crop_fraction = -1.0
        if validate_undistortion:
            new_K, roi = cv2.getOptimalNewCameraMatrix(K, D, image_size, alpha=0)
            crop_fraction = 1.0 - (float(roi[2]) * float(roi[3])) / float(image_size[0] * image_size[1])
            for record, rvec, tvec in zip(usable, rvecs, tvecs):
                done += 1
                if progress is not None:
                    progress(done, steps, f"Undistortion check {done}/{steps}: {record.display_name}")
                undistorted = cv2.undistort(record.image, K, D, None, new_K)
                if store is not None:
                    try:
                        store.save_undistorted(camera_name, resolution_key, record.record_id, undistorted)
                    except Exception:
                        pass
                redetect = detect_corners(undistorted, pattern, refine=False)
                if redetect.success:
                    projected, _ = cv2.projectPoints(
                        object_points(pattern, self.square_size, self.effective_square_height), rvec, tvec, new_K, np.zeros_like(D)
                    )
                    disp = float(
                        cv2.norm(redetect.corners.reshape(-1, 1, 2), projected, cv2.NORM_L2)
                        / np.sqrt(len(projected))
                    )
                    undist_results.append(UndistortionValidation(record.record_id, True, disp, "OK"))
                else:
                    undist_results.append(UndistortionValidation(record.record_id, False, -1.0, "Redetection failed"))

        coverage = []
        for record in usable:
            pts = record.corners.reshape(-1, 2)
            normalized = pts / np.array([image_size[0], image_size[1]], dtype=np.float32)
            coverage.append({
                "record_id": record.record_id,
                "points": normalized.tolist(),
            })

        return CalibrationResult(
            camera_name=camera_name,
            resolution_key=f"{image_size[0]}x{image_size[1]}",
            pattern_key=pattern.key(),
            pattern_cols=pattern.inner_cols,
            pattern_rows=pattern.inner_rows,
            image_width=image_size[0],
            image_height=image_size[1],
            image_count=len(usable),
            rms=overall_rms,
            K=K,
            D=D,
            per_image=per_image,
            undistortion_validation=undist_results,
            timestamp=datetime.now().isoformat(),
            coverage=coverage,
            square_size=float(self.square_size),
            square_height=(
                float(self.square_height) if self.square_height is not None else None
            ),
            square_unit=self.square_unit,
            flags=int(self.flags),
            distortion_model=distortion_model_name(int(self.flags)),
            opencv_version=cv2.__version__,
            error_stats=error_stats,
            pose_diversity=pose_diversity,
            undistortion_crop_fraction=crop_fraction,
        )

    def extrinsics_summary(self, result: CalibrationResult) -> List[Dict]:
        rows = []
        for pose in result.per_image:
            yaw, pitch, roll = cv2.RQDecomp3x3(pose.rotation_matrix)[0]
            rows.append({
                "record_id": pose.record_id,
                "display_name": pose.display_name,
                "tx": float(pose.tvec[0]),
                "ty": float(pose.tvec[1]),
                "tz": float(pose.tvec[2]),
                "roll_deg": float(roll),
                "pitch_deg": float(pitch),
                "yaw_deg": float(yaw),
                "reprojection_error_px": float(pose.error),
            })
        return rows
