from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

from app.util.atomicio import (
    atomic_copy,
    atomic_write_bytes,
    atomic_write_image,
    atomic_write_npz,
    atomic_write_text,
)
from app.util.paths import ensure_dir

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"}


def sanitize_name(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", name.strip())
    cleaned = cleaned.strip("._")
    return cleaned or "unnamed"


class CalibrationStore:
    def __init__(self, root: Path):
        self.root = Path(root)
        ensure_dir(self.root)

    def dataset_dir(self, camera_name: str, resolution: str) -> Path:
        path = self.root / sanitize_name(camera_name) / sanitize_name(resolution)
        for sub in ("images", "detected", "failed"):
            ensure_dir(path / sub)
        return path

    def next_image_index(self, directory: Path) -> int:
        images_dir = directory / "images"
        if not images_dir.exists():
            return 1
        existing = [p for p in images_dir.iterdir() if p.suffix.lower() in IMAGE_EXTENSIONS]
        return len(existing) + 1

    def import_image(self, source_path: Path, camera_name: str, resolution: str, index: Optional[int] = None) -> Path:
        directory = self.dataset_dir(camera_name, resolution)
        if index is None:
            index = self.next_image_index(directory)
        suffix = source_path.suffix.lower()
        if suffix not in IMAGE_EXTENSIONS:
            suffix = ".jpg"
        target = directory / "images" / f"image_{index:03d}{suffix}"
        atomic_copy(source_path, target)
        return target

    def import_image_bytes(self, data: bytes, camera_name: str, resolution: str, suffix: str = ".jpg", index: Optional[int] = None) -> Path:
        directory = self.dataset_dir(camera_name, resolution)
        if index is None:
            index = self.next_image_index(directory)
        target = directory / "images" / f"image_{index:03d}{suffix.lower()}"
        atomic_write_bytes(target, data)
        return target

    def save_overlay(self, camera_name: str, resolution: str, record_id: str, image: np.ndarray) -> Path:
        directory = self.dataset_dir(camera_name, resolution)
        target = directory / "detected" / f"{record_id}_overlay.jpg"
        atomic_write_image(target, image)
        return target

    def save_undistorted(self, camera_name: str, resolution: str, record_id: str, image: np.ndarray) -> Path:
        directory = self.dataset_dir(camera_name, resolution)
        target = directory / "detected" / f"{record_id}_undistorted.jpg"
        atomic_write_image(target, image)
        return target

    def save_reprojection(self, camera_name: str, resolution: str, record_id: str, image: np.ndarray) -> Path:
        directory = self.dataset_dir(camera_name, resolution)
        target = directory / "detected" / f"{record_id}_reproj.jpg"
        atomic_write_image(target, image)
        return target

    def save_failed(self, camera_name: str, resolution: str, record_id: str, source_path: Optional[Path], image: Optional[np.ndarray] = None, message: str = "") -> Optional[Path]:
        directory = self.dataset_dir(camera_name, resolution)
        if source_path is not None and Path(source_path).exists():
            target = directory / "failed" / f"{record_id}{Path(source_path).suffix.lower() or '.jpg'}"
            atomic_copy(source_path, target)
        elif image is not None:
            target = directory / "failed" / f"{record_id}.jpg"
            atomic_write_image(target, image)
        else:
            return None
        report_path = directory / "failed" / "report.json"
        entries = []
        if report_path.exists():
            try:
                entries = json.loads(report_path.read_text())
            except Exception:
                entries = []
        entries.append({"record_id": record_id, "file": target.name, "message": message, "timestamp": datetime.now().isoformat()})
        atomic_write_text(report_path, json.dumps(entries, indent=2))
        return target

    def sync_records(self, camera_name: str, resolution: str, records) -> List:
        import hashlib
        directory = self.dataset_dir(camera_name, resolution)
        index = self.next_image_index(directory)
        images_dir = directory / "images"
        existing_hashes: Dict[str, Path] = {}
        if images_dir.exists():
            for p in images_dir.iterdir():
                if p.is_file():
                    try:
                        existing_hashes[hashlib.sha256(p.read_bytes()).hexdigest()] = p
                    except OSError:
                        continue
        for record in records:
            if record.stored_path is not None and record.stored_path.exists():
                continue
            data: Optional[bytes] = None
            suffix = ".jpg"
            if record.original_path is not None and Path(record.original_path).exists():
                try:
                    data = Path(record.original_path).read_bytes()
                    suffix = Path(record.original_path).suffix.lower()
                    if suffix not in IMAGE_EXTENSIONS:
                        suffix = ".jpg"
                except OSError:
                    data = None
            elif record.image is not None:
                import cv2
                ok, buf = cv2.imencode(".jpg", record.image)
                if ok:
                    data = buf.tobytes()
            if data is None:
                continue
            digest = hashlib.sha256(data).hexdigest()
            if digest in existing_hashes:
                record.stored_path = existing_hashes[digest]
                continue
            target = images_dir / f"image_{index:03d}{suffix}"
            atomic_write_bytes(target, data)
            existing_hashes[digest] = target
            record.stored_path = target
            index += 1
        return records

    def save_calibration(self, result) -> Tuple[Path, Path]:
        directory = self.dataset_dir(result.camera_name, result.resolution_key)
        json_path = directory / "calibration.json"
        npz_path = directory / "calibration.npz"
        if json_path.exists():
            # Archive the previous calibration — never silently overwrite.
            history = ensure_dir(directory / "history")
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            atomic_copy(json_path, history / f"calibration_{stamp}.json")
            if npz_path.exists():
                atomic_copy(npz_path, history / f"calibration_{stamp}.npz")
        atomic_write_text(json_path, json.dumps(result.to_dict(), indent=2))
        atomic_write_npz(
            npz_path,
            K=result.K,
            D=result.D,
            rvecs=np.array([p.rvec for p in result.per_image], dtype=np.float64),
            tvecs=np.array([p.tvec for p in result.per_image], dtype=np.float64),
            errors=np.array([p.error for p in result.per_image], dtype=np.float64),
        )
        result.directory = str(directory)
        return json_path, npz_path

    def load_calibration(self, camera_name: str, resolution: str):
        from .calibration_engine import CalibrationResult
        directory = self.dataset_dir(camera_name, resolution)
        json_path = directory / "calibration.json"
        if not json_path.exists():
            return None
        try:
            data = json.loads(json_path.read_text())
        except (OSError, ValueError) as exc:
            raise ValueError(
                f"Calibration file is unreadable or corrupt: {json_path} ({exc})"
            ) from exc
        npz_path = directory / "calibration.npz"
        if npz_path.exists():
            arrays = np.load(str(npz_path))
            try:
                data["_npz"] = {k: arrays[k] for k in arrays.files}
            finally:
                # Release the file handle eagerly: on Windows an open NPZ
                # handle would block later os.replace()/delete operations.
                arrays.close()
        return CalibrationResult.from_dict(data, directory=directory)

    def list_datasets(self) -> List[Dict]:
        datasets = []
        if not self.root.exists():
            return datasets
        for camera_dir in sorted(self.root.iterdir()):
            if not camera_dir.is_dir():
                continue
            for res_dir in sorted(camera_dir.iterdir()):
                if not res_dir.is_dir():
                    continue
                images_dir = res_dir / "images"
                image_count = len([p for p in images_dir.iterdir() if p.suffix.lower() in IMAGE_EXTENSIONS]) if images_dir.exists() else 0
                has_calibration = (res_dir / "calibration.json").exists()
                entry = {
                    "camera_name": camera_dir.name,
                    "resolution": res_dir.name,
                    "path": str(res_dir),
                    "image_count": image_count,
                    "has_calibration": has_calibration,
                }
                if has_calibration:
                    try:
                        meta = json.loads((res_dir / "calibration.json").read_text())
                        entry["rms"] = meta.get("rms")
                        entry["image_size"] = meta.get("image_size")
                        entry["pattern"] = meta.get("pattern")
                        entry["timestamp"] = meta.get("timestamp")
                    except Exception:
                        pass
                datasets.append(entry)
        return datasets

    def list_images(self, camera_name: str, resolution: str) -> List[Path]:
        directory = self.dataset_dir(camera_name, resolution) / "images"
        if not directory.exists():
            return []
        return sorted(p for p in directory.iterdir() if p.suffix.lower() in IMAGE_EXTENSIONS)
