from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QAction, QDesktopServices, QIcon
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app import version as app_version
from app.core.storage import CalibrationStore
from app.util import paths
from app.widgets.camera_panel import CameraPanel
from app.widgets.diagnostics_dialog import DiagnosticsDialog
from app.widgets.existing_dataset_panel import ExistingDatasetPanel
from app.widgets.stereo_panel import StereoPanel
from app.widgets.upload_panel import UploadPanel

SOURCES = [
    ("Live Camera", 0),
    ("Upload Images", 1),
    ("Load Existing Calibration Dataset", 2),
    ("Stereo Calibration (Camera 1 + Camera 2)", 3),
]


class MainWindow(QMainWindow):
    def __init__(self, results_dir: Path):
        super().__init__()
        self.setWindowTitle("Camera Calibration")
        icon_path = paths.asset_path("icon.png")
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))
        self.resize(1280, 860)

        self.store = CalibrationStore(Path(results_dir))

        self.source_combo = QComboBox()
        for label, _ in SOURCES:
            self.source_combo.addItem(label)
        self.source_combo.setMinimumWidth(340)

        self.stack = QStackedWidget()
        self.camera_panel = CameraPanel(self.store)
        self.upload_panel = UploadPanel(self.store)
        self.existing_panel = ExistingDatasetPanel(self.store)
        self.stereo_panel = StereoPanel(self.store)
        self.stack.addWidget(self.camera_panel)
        self.stack.addWidget(self.upload_panel)
        self.stack.addWidget(self.existing_panel)
        self.stack.addWidget(self.stereo_panel)

        header = QWidget()
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(8, 6, 8, 6)
        header_layout.addWidget(QLabel("<b>Input source:</b>"))
        header_layout.addWidget(self.source_combo)
        header_layout.addStretch(1)

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.addWidget(header)
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(central)

        self.statusBar().showMessage("Ready")

        self._build_menus()

        self.source_combo.currentIndexChanged.connect(self._on_source_changed)
        for panel in (self.camera_panel, self.upload_panel, self.existing_panel, self.stereo_panel):
            panel.status_message.connect(self.statusBar().showMessage)

    def _build_menus(self):
        file_menu = self.menuBar().addMenu("&File")
        open_results = QAction("Open Results Folder", self)
        open_results.triggered.connect(self._open_results_folder)
        file_menu.addAction(open_results)
        file_menu.addSeparator()
        exit_action = QAction("Exit", self)
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        help_menu = self.menuBar().addMenu("&Help")
        diagnostics_action = QAction("System Diagnostics...", self)
        diagnostics_action.triggered.connect(self._show_diagnostics)
        help_menu.addAction(diagnostics_action)
        about = QAction("About", self)
        about.triggered.connect(self._about)
        help_menu.addAction(about)

    def _open_results_folder(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.store.root)))

    def _about(self):
        QMessageBox.about(
            self,
            "About Camera Calibration",
            f"{app_version.APP_NAME} {app_version.__version__}\n\n"
            "Input methods:\n"
            "  - Live USB camera capture\n"
            "  - Upload existing calibration images\n"
            "  - Load existing calibration datasets\n"
            "  - Stereo calibration from corresponding image pairs\n\n"
            "Both single-camera input methods share one calibration engine.\n"
            f"Results directory: {self.store.root}",
        )

    def _show_diagnostics(self):
        DiagnosticsDialog(self).exec()

    def _on_source_changed(self, index: int):
        if index != 0:
            self.camera_panel.shutdown_camera()
        self.stack.setCurrentIndex(index)

    def closeEvent(self, event):
        self.camera_panel.shutdown()
        self.upload_panel.shutdown()
        self.existing_panel.shutdown()
        self.stereo_panel.shutdown()
        super().closeEvent(event)
