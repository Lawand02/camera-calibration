from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QDoubleSpinBox,
    QHBoxLayout,
    QLabel,
    QWidget,
)

from app.core.checkerboard import CheckerboardPattern


class SquareSizeControl(QWidget):
    """Physical checkerboard square-size input plus a live board-size readout.

    Supports square squares (width == height, the default "link" behaviour) and
    rectangular squares with an independent width and height.
    """

    changed = Signal(float)

    def __init__(self, parent=None, default_size: float = 25.0, unit: str = "mm"):
        super().__init__(parent)
        self._unit = unit
        self._pattern: CheckerboardPattern | None = None
        self._link = True
        self._syncing = False

        self.label = QLabel("Square:")
        self.spin_w = self._make_spin(default_size, "Checkerboard square width")
        self.times_label = QLabel("x")
        self.spin_h = self._make_spin(default_size, "Checkerboard square height")
        self.spin_h.setEnabled(False)
        self.link_check = QCheckBox("link")
        self.link_check.setChecked(True)
        self.link_check.setToolTip(
            "Keep the square height equal to its width (square squares).\n"
            "Uncheck to use a rectangular square with a different width and height."
        )
        self.board_label = QLabel("")
        self.board_label.setToolTip(
            "Overall board dimensions computed from the pattern and square size"
        )

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.label)
        layout.addWidget(self.spin_w)
        layout.addWidget(self.times_label)
        layout.addWidget(self.spin_h)
        layout.addWidget(self.link_check)
        layout.addSpacing(8)
        layout.addWidget(self.board_label)

        self.spin_w.valueChanged.connect(self._on_width_changed)
        self.spin_h.valueChanged.connect(self._on_height_changed)
        self.link_check.toggled.connect(self._on_link_toggled)

    def _make_spin(self, value: float, tooltip: str) -> QDoubleSpinBox:
        spin = QDoubleSpinBox()
        spin.setRange(0.1, 5000.0)
        spin.setDecimals(2)
        spin.setSingleStep(0.5)
        spin.setValue(float(value))
        spin.setSuffix(f" {self._unit}")
        spin.setToolTip(
            tooltip + "\nMust match your printed board. Sets the real-world scale of "
            "extrinsic parameters (intrinsics are unaffected)."
        )
        return spin

    def set_unit(self, unit: str) -> None:
        self._unit = unit
        self.spin_w.setSuffix(f" {unit}")
        self.spin_h.setSuffix(f" {unit}")
        self.update_board(self._pattern)

    def unit(self) -> str:
        return self._unit

    def is_linked(self) -> bool:
        return self._link

    def square_size(self) -> float:
        """Square width (x spacing) in world units."""
        return float(self.spin_w.value())

    def square_height(self) -> float:
        """Square height (y spacing); equals the width while linked."""
        if self._link:
            return float(self.spin_w.value())
        return float(self.spin_h.value())

    def set_square_size(self, value: float, height: float | None = None) -> None:
        self._syncing = True
        self.spin_w.setValue(float(value))
        if height is None:
            self.spin_h.setValue(float(value))
        else:
            self._link = False
            self.link_check.blockSignals(True)
            self.link_check.setChecked(False)
            self.link_check.blockSignals(False)
            self.spin_h.setEnabled(True)
            self.spin_h.setValue(float(height))
        self._syncing = False
        self.update_board(self._pattern)
        self.changed.emit(self.square_size())

    def set_pattern(self, pattern: CheckerboardPattern | None) -> None:
        self._pattern = pattern
        self.update_board(pattern)

    def update_board(self, pattern: CheckerboardPattern | None = None) -> None:
        if pattern is not None:
            self._pattern = pattern
        if self._pattern is None:
            self.board_label.setText("")
            return
        width, height = self._pattern.board_size(self.square_size(), self.square_height())
        cols, rows = self._pattern.board_squares
        self.board_label.setText(
            f"→ board {width:g} x {height:g} {self._unit}  ({cols}x{rows} squares)"
        )

    def _on_width_changed(self, value: float) -> None:
        if self._syncing:
            return
        if self._link:
            self._syncing = True
            self.spin_h.setValue(value)
            self._syncing = False
        self.update_board(self._pattern)
        self.changed.emit(float(value))

    def _on_height_changed(self, value: float) -> None:
        if self._syncing:
            return
        self.update_board(self._pattern)
        self.changed.emit(self.square_size())

    def _on_link_toggled(self, checked: bool) -> None:
        if self._syncing:
            return
        self._link = checked
        self.spin_h.setEnabled(not checked)
        if checked:
            self._syncing = True
            self.spin_h.setValue(self.spin_w.value())
            self._syncing = False
        self.update_board(self._pattern)
        self.changed.emit(self.square_size())
