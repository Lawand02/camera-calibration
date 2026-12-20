from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from app.core.calibration_engine import (
    CALIB_MODEL_FIX_K3,
    CALIB_MODEL_FULL,
    calibration_model_flags,
)

MODEL_ITEMS = [
    (CALIB_MODEL_FULL, "Full distortion model"),
    (CALIB_MODEL_FIX_K3, "Fix k3 (recommended for UQ 367-image validation)"),
]

MODEL_DESCRIPTIONS = {
    CALIB_MODEL_FULL: "Estimates all five distortion coefficients (k1, k2, p1, p2, k3).",
    CALIB_MODEL_FIX_K3: (
        "Fixes the third radial distortion coefficient (k3) at zero. "
        "More stable when the board stays away from the image corners."
    ),
}


class CalibrationModelControl(QWidget):
    """Distortion-model selector for monocular calibration.

    Default is the full model (flags=0) so existing behaviour is unchanged;
    FIX_K3 is opt-in. Emits ``model_changed(str)`` whenever the selection
    changes; ``flags`` maps the current selection to OpenCV flags.
    """

    model_changed = Signal(str)

    def __init__(self, parent=None, default_model: str = CALIB_MODEL_FULL):
        super().__init__(parent)
        self.label = QLabel("Model:")
        self.label.setToolTip("Distortion model used for monocular calibration")
        self.combo = QComboBox()
        for model, text in MODEL_ITEMS:
            self.combo.addItem(text, model)
        self.combo.setToolTip(
            "Full distortion model: estimates k1, k2, p1, p2, k3.\n"
            "Fix k3: keeps k3 at zero (the third radial coefficient) —\n"
            "recommended for the UQ 367-image validation dataset."
        )
        self.description = QLabel(MODEL_DESCRIPTIONS.get(default_model, ""))
        self.description.setWordWrap(True)
        self.description.setMaximumWidth(460)
        self.description.setStyleSheet("color: gray; font-size: 8pt;")

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.label)
        row.addWidget(self.combo)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addLayout(row)
        layout.addWidget(self.description)

        idx = self.combo.findData(default_model)
        if idx >= 0:
            self.combo.setCurrentIndex(idx)
        self.combo.currentIndexChanged.connect(self._onIndexChanged)

    def _onIndexChanged(self, _index: int) -> None:
        self.description.setText(MODEL_DESCRIPTIONS.get(self.model(), ""))
        self.model_changed.emit(self.model())

    def model(self) -> str:
        return self.combo.currentData()

    def set_model(self, name: str) -> None:
        idx = self.combo.findData(name)
        if idx < 0:
            raise ValueError(f"Unknown calibration model: {name!r}")
        if idx != self.combo.currentIndex():
            # setCurrentIndex triggers _onIndexChanged (description + signal)
            self.combo.setCurrentIndex(idx)

    @property
    def flags(self) -> int:
        return calibration_model_flags(self.model())