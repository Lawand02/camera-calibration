from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.core.calibration_engine import CalibrationEngine, CalibrationResult
from app.widgets.coverage_widget import CoverageWidget


class ErrorHistogramWidget(QWidget):
    """Bar chart of per-image reprojection errors with a mean marker line."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._errors: List[float] = []
        self.setMinimumHeight(120)

    def set_errors(self, errors) -> None:
        self._errors = [float(e) for e in errors]
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, False)
        w, h = self.width(), self.height()
        painter.setPen(QColor(200, 200, 200))
        painter.drawText(6, 14, "Per-image reprojection error")
        if not self._errors:
            painter.drawText(6, 34, "no data")
            painter.end()
            return
        plot = QRectF(6, 22, max(1.0, w - 12), max(1.0, h - 28))
        max_e = max(self._errors)
        if max_e <= 0:
            max_e = 1.0
        n_bins = min(40, len(self._errors))
        counts = [0] * n_bins
        for e in self._errors:
            counts[min(n_bins - 1, int(e / max_e * n_bins))] += 1
        peak = max(counts) or 1
        bw = plot.width() / n_bins
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(70, 130, 180))
        for i, c in enumerate(counts):
            bh = plot.height() * c / peak
            painter.drawRect(int(plot.left() + i * bw), int(plot.bottom() - bh),
                             max(1, int(bw) - 1), int(bh))
        mean = sum(self._errors) / len(self._errors)
        x = plot.left() + plot.width() * (mean / max_e)
        painter.setPen(QPen(QColor(220, 80, 80), 2))
        painter.drawLine(int(x), int(plot.top()), int(x), int(plot.bottom()))
        painter.setPen(QColor(200, 200, 200))
        painter.drawText(int(plot.left() + 4), int(plot.top() + 12),
                         f"mean {mean:.3f} px   max {max_e:.3f} px")
        painter.end()


class CalibrationResultDialog(QDialog):
    def __init__(self, result: CalibrationResult, engine: Optional[CalibrationEngine] = None, parent=None):
        super().__init__(parent)
        self._result = result
        self._engine = engine or CalibrationEngine()
        self.setWindowTitle(f"Calibration Result — {result.camera_name} @ {result.resolution_key}")
        self.resize(1080, 700)

        self.summary = QTextEdit()
        self.summary.setReadOnly(True)
        self.summary.setPlainText("\n".join(result.summary_lines()))
        self.summary.setMaximumHeight(240)

        self.extrinsics_table = QTableWidget(0, 7)
        self.extrinsics_table.setHorizontalHeaderLabels(
            ["Image", "tx", "ty", "tz", "roll°", "pitch°", "yaw°"]
        )
        self.extrinsics_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.extrinsics_table.setEditTriggers(QAbstractItemView.NoEditTriggers)

        self.errors_table = QTableWidget(0, 2)
        self.errors_table.setHorizontalHeaderLabels(["Image", "Reprojection error (px)"])
        self.errors_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.errors_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.errors_table.itemSelectionChanged.connect(self._show_reprojection)

        self.coverage = CoverageWidget()

        self.undist_label = QLabel()
        self.undist_label.setWordWrap(True)

        left = QVBoxLayout()
        left.addWidget(QLabel("<b>Summary</b>"))
        left.addWidget(self.summary)
        left.addWidget(QLabel("<b>Per-image extrinsic parameters</b>"))
        left.addWidget(self.extrinsics_table, 1)
        left.addWidget(QLabel("<b>Per-image reprojection error</b>"))
        left.addWidget(self.errors_table, 1)

        right = QVBoxLayout()
        right.addWidget(QLabel("<b>Checkerboard coverage across images</b>"))
        right.addWidget(self.coverage, 1)
        right.addWidget(QLabel("<b>Error distribution</b>"))
        self.histogram = ErrorHistogramWidget()
        right.addWidget(self.histogram)
        self.high_error_label = QLabel("")
        self.high_error_label.setWordWrap(True)
        right.addWidget(self.high_error_label)
        right.addWidget(QLabel("<b>Reprojection diagnostics (selected image)</b>"))
        self.reproj_label = QLabel("Select a row in the error table to view detected vs reprojected corners")
        self.reproj_label.setWordWrap(True)
        self.reproj_label.setAlignment(Qt.AlignCenter)
        self.reproj_label.setMinimumHeight(160)
        right.addWidget(self.reproj_label, 1)
        right.addWidget(self.undist_label)

        splitter = QSplitter(Qt.Horizontal)
        left_widget = QWidget()
        left_widget.setLayout(left)
        right_widget = QWidget()
        right_widget.setLayout(right)
        splitter.addWidget(left_widget)
        splitter.addWidget(right_widget)
        splitter.setSizes([560, 420])

        self.btn_save = QPushButton("Save Calibration...")
        self.btn_save.clicked.connect(self._save)
        self.btn_close = QPushButton("Close")
        self.btn_close.clicked.connect(self.accept)

        layout = QVBoxLayout(self)
        layout.addWidget(splitter)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(self.btn_save)
        buttons.addWidget(self.btn_close)
        layout.addLayout(buttons)

        self._populate()

    def _populate(self):
        result = self._result
        rows = self._engine.extrinsics_summary(result)
        self.extrinsics_table.setRowCount(len(rows))
        for i, row in enumerate(rows):
            self.extrinsics_table.setItem(i, 0, QTableWidgetItem(row["display_name"]))
            for col, key in enumerate(("tx", "ty", "tz", "roll_deg", "pitch_deg", "yaw_deg"), start=1):
                self.extrinsics_table.setItem(i, col, QTableWidgetItem(f"{row[key]:.3f}"))

        self.errors_table.setRowCount(len(result.per_image))
        for i, pose in enumerate(result.per_image):
            self.errors_table.setItem(i, 0, QTableWidgetItem(pose.display_name))
            self.errors_table.setItem(i, 1, QTableWidgetItem(f"{pose.error:.4f}"))

        self.coverage.set_coverage_dicts(result.coverage)

        validated = sum(1 for v in result.undistortion_validation if v.redetected)
        total = len(result.undistortion_validation)
        if total:
            self.undist_label.setText(
                f"Undistortion validation: corners re-detected in {validated}/{total} undistorted images"
            )
        else:
            self.undist_label.setText("Undistortion validation: skipped")

        self.histogram.set_errors([pose.error for pose in result.per_image])
        worst = sorted(result.per_image, key=lambda p: -p.error)[:5]
        if worst:
            self.high_error_label.setText(
                "Highest per-image errors (kept in the calibration — review before removing):\n"
                + "\n".join(f"  {p.display_name}: {p.error:.3f} px" for p in worst)
            )

    def _show_reprojection(self):
        row = self.errors_table.currentRow()
        if row < 0 or row >= len(self._result.per_image):
            return
        pose = self._result.per_image[row]
        directory = self._result.directory
        if not directory:
            self.reproj_label.setText(f"{pose.display_name}: dataset directory not recorded")
            return
        detected_dir = Path(directory) / "detected"
        for suffix in ("_reproj.jpg", "_overlay.jpg"):
            candidate = detected_dir / f"{pose.record_id}{suffix}"
            if candidate.exists():
                pix = QPixmap(str(candidate))
                if not pix.isNull():
                    self.reproj_label.setPixmap(
                        pix.scaled(self.reproj_label.size(), Qt.KeepAspectRatio,
                                   Qt.SmoothTransformation)
                    )
                    return
        self.reproj_label.setText(f"{pose.display_name}: no diagnostic image found")

    def _save(self):
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Calibration",
            f"{self._result.camera_name}_{self._result.resolution_key}.json",
            "JSON files (*.json)",
        )
        if not path:
            return
        from pathlib import Path
        target = Path(path)
        result_dict = self._result.to_dict()
        import json
        target.write_text(json.dumps(result_dict, indent=2))
        import numpy as np
        np.savez(
            str(target.with_suffix(".npz")),
            K=self._result.K,
            D=self._result.D,
            rvecs=np.array([p.rvec for p in self._result.per_image]),
            tvecs=np.array([p.tvec for p in self._result.per_image]),
            errors=np.array([p.error for p in self._result.per_image]),
        )
        self.summary.append(f"\nSaved to {target}")
