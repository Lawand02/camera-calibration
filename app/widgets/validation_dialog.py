from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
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

from app.core.validation import ValidationReport


class ValidationReportDialog(QDialog):
    inspect_failed = Signal(object)

    def __init__(self, report: ValidationReport, parent=None):
        super().__init__(parent)
        self._report = report
        self.setWindowTitle("Validation Report")
        self.resize(760, 560)

        self.summary = QTextEdit()
        self.summary.setReadOnly(True)
        self.summary.setMaximumHeight(180)
        self.summary.setText("\n".join(report.summary_lines()))

        self.failures_table = QTableWidget(0, 4)
        self.failures_table.setHorizontalHeaderLabels(["Image", "Resolution", "Reason", ""])
        self.failures_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.failures_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.failures_table.setEditTriggers(QAbstractItemView.NoEditTriggers)

        self.duplicates_table = QTableWidget(0, 3)
        self.duplicates_table.setHorizontalHeaderLabels(["First", "Second", "Kind"])
        self.duplicates_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.duplicates_table.setEditTriggers(QAbstractItemView.NoEditTriggers)

        tabs = QVBoxLayout()
        tabs.addWidget(QLabel("<b>Failed detections</b>"))
        tabs.addWidget(self.failures_table, 1)
        tabs.addWidget(QLabel("<b>Duplicates / near duplicates</b>"))
        tabs.addWidget(self.duplicates_table, 1)

        splitter = QSplitter(Qt.Vertical)
        splitter.addWidget(self.summary)
        container = QWidget()
        container.setLayout(tabs)
        splitter.addWidget(container)
        splitter.setSizes([180, 380])

        self.btn_close = QPushButton("Close")
        self.btn_close.clicked.connect(self.accept)

        layout = QVBoxLayout(self)
        layout.addWidget(splitter)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(self.btn_close)
        layout.addLayout(buttons)

        self._populate()

    def _populate(self):
        report = self._report
        for result in report.results:
            if result.detected:
                continue
            row = self.failures_table.rowCount()
            self.failures_table.insertRow(row)
            self.failures_table.setItem(row, 0, QTableWidgetItem(result.display_name))
            self.failures_table.setItem(row, 1, QTableWidgetItem(f"{result.width}x{result.height}"))
            self.failures_table.setItem(row, 2, QTableWidgetItem(f"{result.status.value}: {result.message}"))
            btn = QPushButton("Inspect")
            btn.clicked.connect(lambda _=False, r=result: self._inspect(r))
            self.failures_table.setCellWidget(row, 3, btn)

        for first, second, kind in report.duplicates:
            row = self.duplicates_table.rowCount()
            self.duplicates_table.insertRow(row)
            self.duplicates_table.setItem(row, 0, QTableWidgetItem(first))
            self.duplicates_table.setItem(row, 1, QTableWidgetItem(second))
            self.duplicates_table.setItem(row, 2, QTableWidgetItem(kind))

    def _inspect(self, result):
        self.inspect_failed.emit(result)
        self.accept()
