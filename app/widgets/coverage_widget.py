from __future__ import annotations

from typing import Dict, List, Optional

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QVBoxLayout, QWidget

from app.core.dataset import ImageRecord


class CoverageWidget(QWidget):
    """Scatter plot of normalized checkerboard corner positions across images."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(260, 260)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._points: List[Dict] = []
        self._grid = 12

    def set_records(self, records: List[ImageRecord]):
        self._points = []
        for record in records:
            if record.corners is None or record.width <= 0 or record.height <= 0:
                continue
            pts = np.asarray(record.corners, dtype=np.float32).reshape(-1, 2)
            normalized = np.clip(pts / np.array([record.width, record.height], np.float32), 0, 1)
            self._points.append({"record_id": record.record_id, "points": normalized})
        self.update()

    def set_coverage_dicts(self, coverage: List[Dict]):
        self._points = list(coverage)
        self.update()

    def coverage_stats(self) -> Dict[str, float]:
        all_points = np.vstack([p["points"] for p in self._points]) if self._points else np.zeros((0, 2))
        if len(all_points) == 0:
            return {"coverage_fraction": 0.0, "mean_x": 0.0, "mean_y": 0.0, "spread": 0.0}
        grid = np.zeros((self._grid, self._grid), dtype=bool)
        for x, y in all_points:
            grid[min(int(y * self._grid), self._grid - 1), min(int(x * self._grid), self._grid - 1)] = True
        return {
            "coverage_fraction": float(grid.mean()),
            "mean_x": float(all_points[:, 0].mean()),
            "mean_y": float(all_points[:, 1].mean()),
            "spread": float(all_points.std()),
        }

    def paintEvent(self, event):
        with QPainter(self) as painter:
            if not painter.isActive():
                return
            painter.setRenderHint(QPainter.Antialiasing)
            margin = 24
            rect = QRectF(margin, margin, self.width() - 2 * margin, self.height() - 2 * margin)
            if rect.width() <= 0 or rect.height() <= 0:
                return

            painter.setPen(QPen(QColor(90, 90, 90), 1))
            painter.drawRect(rect)
            painter.setPen(QPen(QColor(60, 60, 60), 1, Qt.DotLine))
            for i in range(1, 4):
                x = rect.left() + rect.width() * i / 4
                y = rect.top() + rect.height() * i / 4
                painter.drawLine(QPointF(x, rect.top()), QPointF(x, rect.bottom()))
                painter.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))

            if not self._points:
                painter.setPen(QColor(150, 150, 150))
                painter.drawText(rect, Qt.AlignCenter, "No coverage data")
                return

            colors = [QColor(0, 200, 255), QColor(255, 170, 0), QColor(120, 255, 120),
                      QColor(255, 100, 100), QColor(200, 130, 255), QColor(255, 255, 120)]
            for idx, entry in enumerate(self._points):
                color = colors[idx % len(colors)]
                painter.setPen(QPen(color, 2))
                for x, y in entry["points"]:
                    px = rect.left() + float(x) * rect.width()
                    py = rect.top() + float(y) * rect.height()
                    painter.drawPoint(QPointF(px, py))

            painter.setPen(QColor(180, 180, 180))
            painter.drawText(QPointF(margin, self.height() - 6), "normalized image coordinates (0..1)")
            stats = self.coverage_stats()
            painter.drawText(
                QPointF(margin, margin - 8),
                f"coverage {stats['coverage_fraction'] * 100:.0f}%  |  {len(self._points)} images",
            )
