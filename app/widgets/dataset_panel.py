from __future__ import annotations

from typing import List, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.core.dataset import Dataset, ImageRecord, ImageStatus, display_status
from app.util.imaging import thumbnail

STATUS_COLORS = {
    ImageStatus.DETECTED: (120, 255, 120),
    ImageStatus.VALID: (120, 255, 120),
    ImageStatus.FAILED_OPEN: (255, 120, 120),
    ImageStatus.FAILED_DIMENSIONS: (255, 160, 80),
    ImageStatus.FAILED_CORRUPTED: (255, 80, 80),
    ImageStatus.FAILED_DETECTION: (255, 160, 80),
    ImageStatus.DUPLICATE: (160, 160, 255),
    ImageStatus.NEAR_DUPLICATE: (160, 160, 255),
    ImageStatus.PENDING: (200, 200, 200),
}


class DatasetPanel(QWidget):
    """Shared dataset table + viewer used by upload, capture and existing-dataset modes."""

    add_requested = Signal()
    remove_requested = Signal(list)
    redetect_requested = Signal(list)
    clear_requested = Signal()
    validate_requested = Signal()
    calibrate_requested = Signal()
    record_selected = Signal(object)

    def __init__(self, title: str = "Dataset", show_add: bool = True, parent=None):
        super().__init__(parent)
        self._dataset: Optional[Dataset] = None
        self._group_filter: Optional[str] = None
        self._show_add = show_add

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["", "Image", "Resolution", "Status", "Message"])
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)

        self.viewer = None
        from app.widgets.image_viewer import ImageViewer
        self.viewer = ImageViewer(self)

        splitter = QSplitter(Qt.Vertical)
        splitter.addWidget(self._build_table_section())
        splitter.addWidget(self.viewer)
        splitter.setSizes([260, 420])

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"<b>{title}</b>"))
        layout.addWidget(splitter)

    def _build_table_section(self) -> QWidget:
        widget = QWidget()
        section_layout = QVBoxLayout(widget)
        section_layout.setContentsMargins(0, 0, 0, 0)

        toolbar = QHBoxLayout()
        toolbar.setContentsMargins(0, 0, 0, 0)

        self.btn_add = QPushButton("Add Images...")
        self.btn_add.setVisible(self._show_add)
        self.btn_add.clicked.connect(self.add_requested)
        self.btn_remove = QPushButton("Remove Selected")
        self.btn_remove.clicked.connect(self._emit_remove)
        self.btn_redetect = QPushButton("Re-detect")
        self.btn_redetect.setToolTip(
            "Re-run checkerboard detection on the selected images "
            "(or all images if none are selected) using the current pattern"
        )
        self.btn_redetect.clicked.connect(self._emit_redetect)
        self.btn_clear = QPushButton("Clear All")
        self.btn_clear.clicked.connect(self._emit_clear)
        self.btn_validate = QPushButton("Validate")
        self.btn_validate.clicked.connect(self.validate_requested)
        self.btn_calibrate = QPushButton("Start Calibration")
        self.btn_calibrate.clicked.connect(self.calibrate_requested)

        self.group_combo = QComboBox()
        self.group_combo.addItem("All resolutions", None)
        self.group_combo.currentIndexChanged.connect(self._on_group_changed)

        self.count_label = QLabel("0 images")

        toolbar.addWidget(self.btn_add)
        toolbar.addWidget(self.btn_remove)
        toolbar.addWidget(self.btn_redetect)
        toolbar.addWidget(self.btn_clear)
        toolbar.addStretch(1)
        toolbar.addWidget(QLabel("Group:"))
        toolbar.addWidget(self.group_combo)
        toolbar.addWidget(self.btn_validate)
        toolbar.addWidget(self.btn_calibrate)
        toolbar.addWidget(self.count_label)

        section_layout.addLayout(toolbar)
        section_layout.addWidget(self.table)
        self.table.itemSelectionChanged.connect(self._on_selection_changed)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._show_context_menu)
        return widget

    def _show_context_menu(self, pos):
        item = self.table.itemAt(pos)
        if item is None:
            return
        self.table.selectRow(self.table.row(item))
        from PySide6.QtWidgets import QMenu
        menu = QMenu(self)
        act_redetect = menu.addAction("Re-detect image(s)")
        act_remove = menu.addAction("Delete image(s)")
        chosen = menu.exec(self.table.viewport().mapToGlobal(pos))
        if chosen == act_redetect:
            self._emit_redetect()
        elif chosen == act_remove:
            self._emit_remove()

    def set_dataset(self, dataset: Dataset):
        self._dataset = dataset
        self.refresh()

    def dataset(self) -> Optional[Dataset]:
        return self._dataset

    def refresh(self):
        if self._dataset is None:
            return
        records = self._filtered_records()
        self.table.setRowCount(len(records))
        for row, record in enumerate(records):
            icon_item = QTableWidgetItem("")
            thumb = thumbnail(record.image, 40) if record.image is not None else None
            if thumb is not None:
                from PySide6.QtGui import QIcon
                icon_item.setIcon(QIcon(thumb_pixmap(thumb)))
            self.table.setItem(row, 0, icon_item)
            name_item = QTableWidgetItem(record.display_name)
            name_item.setData(Qt.UserRole, record.record_id)
            self.table.setItem(row, 1, name_item)
            self.table.setItem(row, 2, QTableWidgetItem(record.resolution_key if record.width else "?"))
            status_item = QTableWidgetItem(display_status(record))
            color = STATUS_COLORS.get(record.status, (200, 200, 200))
            status_item.setForeground(_qcolor(color))
            self.table.setItem(row, 3, status_item)
            self.table.setItem(row, 4, QTableWidgetItem(record.message))
        self.count_label.setText(f"{len(records)} images ({len(self._dataset.detected_records())} detected)")
        self._update_group_combo()
        self.viewer.set_records(records)

    def _update_group_combo(self):
        current = self.group_combo.currentData()
        self.group_combo.blockSignals(True)
        self.group_combo.clear()
        self.group_combo.addItem("All resolutions", None)
        if self._dataset is not None:
            for (width, height), records in sorted(self._dataset.resolution_groups().items()):
                self.group_combo.addItem(f"{width}x{height} ({len(records)})", f"{width}x{height}")
        index = self.group_combo.findData(current)
        self.group_combo.setCurrentIndex(max(index, 0))
        self.group_combo.blockSignals(False)

    def _on_group_changed(self, index: int):
        self._group_filter = self.group_combo.currentData()
        self.refresh()

    def _filtered_records(self) -> List[ImageRecord]:
        if self._dataset is None:
            return []
        records = self._dataset.records
        if self._group_filter:
            width, height = (int(v) for v in self._group_filter.split("x"))
            records = [r for r in records if r.width == width and r.height == height]
        return records

    def selected_records(self) -> List[ImageRecord]:
        selected = set()
        for item in self.table.selectedItems():
            record_id = item.data(Qt.UserRole)
            if record_id:
                selected.add(record_id)
        if self._dataset is None:
            return []
        return [r for r in self._dataset.records if r.record_id in selected]

    def selected_record_ids(self) -> List[str]:
        return [r.record_id for r in self.selected_records()]

    def _emit_remove(self):
        ids = self.selected_record_ids()
        if ids:
            self.remove_requested.emit(ids)

    def _emit_redetect(self):
        # Empty list means "re-detect all"; otherwise re-detect the selection.
        self.redetect_requested.emit(self.selected_record_ids())

    def _emit_clear(self):
        self.clear_requested.emit()

    def _on_selection_changed(self):
        records = self.selected_records()
        if records:
            all_records = self._filtered_records()
            index = all_records.index(records[0]) if records[0] in all_records else 0
            self.viewer.set_records(all_records, index)
            self.record_selected.emit(records[0])

    def show_record(self, record: ImageRecord):
        records = self._filtered_records()
        if record in records:
            self.viewer.set_records(records, records.index(record))


def thumb_pixmap(image):
    from app.util.imaging import ndarray_to_pixmap
    pixmap = ndarray_to_pixmap(image)
    return pixmap


def _qcolor(rgb):
    from PySide6.QtGui import QColor
    return QColor(*rgb)
