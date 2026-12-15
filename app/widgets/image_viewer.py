from __future__ import annotations

from typing import List, Optional

import numpy as np
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QAction, QColor, QKeySequence, QPainter, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSlider,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from app.core.dataset import ImageRecord, ImageStatus, display_status
from app.util.imaging import ndarray_to_pixmap


class ImageCanvas(QWidget):
    """Image display area capped at a 16:9 rectangle so panels do not become
    ultra-wide strips; images stay centered and aspect-correct inside it."""

    MAX_ASPECT = 16.0 / 9.0

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(320, 240)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)
        self._pixmap: Optional[QPixmap] = None
        self._zoom = 1.0
        self._fit = True
        self._offset = QPointF(0, 0)
        self._dragging = False
        self._last_pos = QPointF(0, 0)
        self._background = QColor(30, 30, 30)

    def sizeHint(self):
        height = self.height() if self.height() > 0 else 240
        return QSize(int(height * self.MAX_ASPECT), height)

    def set_pixmap(self, pixmap: Optional[QPixmap]):
        self._pixmap = pixmap
        self._offset = QPointF(0, 0)
        self.update()

    def zoom_factor(self) -> float:
        return self._zoom

    def set_zoom(self, factor: float, anchor: Optional[QPointF] = None):
        if self._pixmap is None:
            return
        new_zoom = max(0.05, min(20.0, factor))
        if self._fit:
            self._fit = False
            self._zoom = self._compute_fit_zoom()
        old = self._zoom
        self._zoom = new_zoom
        if anchor is not None and old > 0:
            scale = self._zoom / old
            self._offset = QPointF(
                anchor.x() - scale * (anchor.x() - self._offset.x()),
                anchor.y() - scale * (anchor.y() - self._offset.y()),
            )
        self.update()

    def zoom_in(self):
        self.set_zoom(self._zoom * 1.25, QPointF(self.width() / 2, self.height() / 2))

    def zoom_out(self):
        self.set_zoom(self._zoom / 1.25, QPointF(self.width() / 2, self.height() / 2))

    def reset_zoom(self):
        self._fit = True
        self._zoom = self._compute_fit_zoom()
        self._offset = QPointF(0, 0)
        self.update()

    def actual_size(self):
        self._fit = False
        self._zoom = 1.0
        self._offset = QPointF(0, 0)
        self.update()

    def _compute_fit_zoom(self) -> float:
        if self._pixmap is None:
            return 1.0
        pw, ph = self._pixmap.width(), self._pixmap.height()
        if pw <= 0 or ph <= 0:
            return 1.0
        return min(self.width() / pw, self.height() / ph, 1.0)

    def paintEvent(self, event):
        with QPainter(self) as painter:
            if not painter.isActive():
                return
            painter.fillRect(self.rect(), self._background)
            if self._pixmap is None:
                painter.setPen(QColor(160, 160, 160))
                painter.drawText(self.rect(), Qt.AlignCenter, "No image")
                return
            if self._fit:
                self._zoom = self._compute_fit_zoom()
            pw = self._pixmap.width() * self._zoom
            ph = self._pixmap.height() * self._zoom
            if pw <= 0 or ph <= 0:
                return
            x = (self.width() - pw) / 2 + self._offset.x()
            y = (self.height() - ph) / 2 + self._offset.y()
            painter.setRenderHint(QPainter.SmoothPixmapTransform, self._zoom < 1.0)
            painter.drawPixmap(QRectF(x, y, pw, ph), self._pixmap, self._pixmap.rect())

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        if delta == 0:
            return
        factor = 1.25 if delta > 0 else 1 / 1.25
        self.set_zoom(self._zoom * factor, QPointF(event.position()))
        event.accept()

    def mousePressEvent(self, event):
        if event.button() in (Qt.LeftButton, Qt.MiddleButton):
            self._dragging = True
            self._last_pos = QPointF(event.position())
            event.accept()

    def mouseMoveEvent(self, event):
        if self._dragging:
            pos = QPointF(event.position())
            self._offset += pos - self._last_pos
            self._last_pos = pos
            self.update()
            event.accept()

    def mouseReleaseEvent(self, event):
        self._dragging = False
        event.accept()

    def resizeEvent(self, event):
        if self.height() > 0:
            self.setMaximumWidth(int(self.height() * self.MAX_ASPECT))
        if self._fit:
            self._zoom = self._compute_fit_zoom()
        self.update()
        super().resizeEvent(event)


class ImageViewer(QWidget):
    current_changed = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._records: List[ImageRecord] = []
        self._index = -1
        self._compare = False
        self._show_overlay = True

        self.canvas = ImageCanvas(self)
        self.status_label = QLabel("No image selected")
        self.status_label.setWordWrap(True)

        toolbar = QHBoxLayout()
        self.btn_prev = QPushButton("◀ Prev")
        self.btn_next = QPushButton("Next ▶")
        self.btn_zoom_in = QPushButton("+")
        self.btn_zoom_out = QPushButton("−")
        self.btn_fit = QPushButton("Fit")
        self.btn_actual = QPushButton("1:1")
        self.chk_overlay = QPushButton("Overlay")
        self.chk_overlay.setCheckable(True)
        self.chk_overlay.setChecked(True)
        self.chk_compare = QPushButton("Compare")
        self.chk_compare.setCheckable(True)
        self.lbl_index = QLabel("0 / 0")

        for button in (self.btn_prev, self.btn_next, self.btn_zoom_in, self.btn_zoom_out,
                       self.btn_fit, self.btn_actual, self.chk_overlay, self.chk_compare):
            toolbar.addWidget(button)
        toolbar.addStretch(1)
        toolbar.addWidget(self.lbl_index)

        layout = QVBoxLayout(self)
        layout.addLayout(toolbar)
        layout.addWidget(self.canvas, 1, Qt.AlignHCenter)
        layout.addWidget(self.status_label)

        self.btn_prev.clicked.connect(self.previous_image)
        self.btn_next.clicked.connect(self.next_image)
        self.btn_zoom_in.clicked.connect(self.canvas.zoom_in)
        self.btn_zoom_out.clicked.connect(self.canvas.zoom_out)
        self.btn_fit.clicked.connect(self.canvas.reset_zoom)
        self.btn_actual.clicked.connect(self.canvas.actual_size)
        self.chk_overlay.toggled.connect(self._render)
        self.chk_compare.toggled.connect(self._on_compare_toggled)

    def _on_compare_toggled(self, checked: bool):
        self._compare = checked
        self._render()

    def set_records(self, records: List[ImageRecord], index: int = 0):
        self._records = list(records)
        if self._records:
            self.set_index(min(max(index, 0), len(self._records) - 1))
        else:
            self._index = -1
            self.canvas.set_pixmap(None)
            self.status_label.setText("No image selected")
            self.lbl_index.setText("0 / 0")

    def set_index(self, index: int):
        if not self._records:
            return
        self._index = max(0, min(index, len(self._records) - 1))
        self._render()
        self.current_changed.emit(self.current_record())

    def next_image(self):
        if self._index < len(self._records) - 1:
            self.set_index(self._index + 1)

    def previous_image(self):
        if self._index > 0:
            self.set_index(self._index - 1)

    def current_record(self) -> Optional[ImageRecord]:
        if 0 <= self._index < len(self._records):
            return self._records[self._index]
        return None

    def _render(self):
        record = self.current_record()
        if record is None or record.image is None:
            self.canvas.set_pixmap(None)
            self.status_label.setText("No image data")
            self.lbl_index.setText(f"{self._index + 1} / {len(self._records)}")
            return

        original = record.image
        overlay = record.overlay_image() if (self._show_overlay and record.is_detected) else None

        if self._compare and overlay is not None:
            combined = np.hstack([original, overlay])
            pixmap = ndarray_to_pixmap(combined)
        elif overlay is not None:
            pixmap = ndarray_to_pixmap(overlay)
        else:
            pixmap = ndarray_to_pixmap(original)
        self.canvas.set_pixmap(pixmap)

        status = display_status(record)
        self.status_label.setText(
            f"{record.display_name}  |  {record.width}x{record.height}  |  {status}"
            + (f"  |  {record.message}" if record.message else "")
        )
        self.lbl_index.setText(f"{self._index + 1} / {len(self._records)}")

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Left:
            self.previous_image()
        elif event.key() == Qt.Key_Right:
            self.next_image()
        elif event.key() in (Qt.Key_Plus, Qt.Key_Equal):
            self.canvas.zoom_in()
        elif event.key() == Qt.Key_Minus:
            self.canvas.zoom_out()
        elif event.key() == Qt.Key_0:
            self.canvas.reset_zoom()
        else:
            super().keyPressEvent(event)
