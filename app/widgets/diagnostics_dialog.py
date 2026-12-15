"""Read-only system diagnostics dialog with Copy / Save actions."""
from __future__ import annotations

from typing import Optional

from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
)

from app.util import diagnostics


class DiagnosticsDialog(QDialog):
    def __init__(self, parent=None, info: Optional[dict] = None):
        super().__init__(parent)
        self.setWindowTitle("System Diagnostics")
        self.resize(760, 560)
        info = info if info is not None else diagnostics.collect()

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(
            "Environment and storage information — contains no image or "
            "calibration content."
        ))
        self.text_edit = QTextEdit()
        self.text_edit.setReadOnly(True)
        self.text_edit.setLineWrapMode(QTextEdit.NoWrap)
        self.text_edit.setPlainText(diagnostics.format_report(info))
        layout.addWidget(self.text_edit, 1)

        buttons = QHBoxLayout()
        copy_button = QPushButton("Copy")
        copy_button.clicked.connect(self._copy)
        save_button = QPushButton("Save...")
        save_button.clicked.connect(self._save)
        close_button = QPushButton("Close")
        close_button.clicked.connect(self.accept)
        buttons.addStretch(1)
        buttons.addWidget(copy_button)
        buttons.addWidget(save_button)
        buttons.addWidget(close_button)
        layout.addLayout(buttons)

    def _copy(self) -> None:
        QGuiApplication.clipboard().setText(self.text_edit.toPlainText())

    def _save(self) -> None:
        target, _ = QFileDialog.getSaveFileName(
            self, "Save diagnostics report", "diagnostics.txt",
            "Text files (*.txt)")
        if not target:
            return
        try:
            diagnostics.write_report(target)
        except Exception as exc:
            QMessageBox.warning(self, "Save failed", str(exc))