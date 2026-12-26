"""Choosing the cover photo: thumbnails of a folder, starting where the album's photos came from.

Our own window instead of the system one, so that thumbnails are there on Windows
and on Linux Mint alike. Files are only read.
"""
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, QSize, Qt, QThreadPool, Signal
from PySide6.QtGui import QColor, QIcon, QImage, QPixmap
from PySide6.QtWidgets import (
    QFileDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QStyle, QVBoxLayout,
)

from core.photos import EXTENSIONS, load_upright
from ui.loader import to_qimage
from ui.strings import tr
from ui.theme import GlassDialog

THUMB = 140


class _Signals(QObject):
    ready = Signal(int, int, QImage)      # which folder, row, thumbnail


class _Thumbnail(QRunnable):
    def __init__(self, ticket: int, row: int, path: Path, signals: _Signals):
        super().__init__()
        self.ticket, self.row, self.path, self.signals = ticket, row, path, signals

    def run(self):
        try:
            picture, _ = load_upright(self.path, THUMB)
        except Exception:  # an unreadable file keeps its grey square
            return
        self.signals.ready.emit(self.ticket, self.row, to_qimage(picture))


def contents(folder: Path) -> tuple[list[Path], list[Path]]:
    """Subfolders and photos of one folder, hidden ones left out."""
    try:
        entries = [p for p in folder.iterdir() if not p.name.startswith((".", "$"))]
        folders = [p for p in entries if p.is_dir()]
        photos = [p for p in entries if p.suffix.lower() in EXTENSIONS and p.is_file()]
    except OSError:  # no permission, or the USB stick was pulled out
        return [], []
    by_name = lambda p: p.name.lower()
    return sorted(folders, key=by_name), sorted(photos, key=by_name)


class CoverPicker(GlassDialog):
    """After exec(), `chosen` is the picked file, or None if the window was closed."""

    def __init__(self, parent, folder: Path, current: Path | None = None):
        super().__init__(parent)
        self.chosen: Path | None = None
        self.folder, self.ticket = Path(folder), 0
        self.pool = QThreadPool(self)
        self.signals = _Signals()
        self.signals.ready.connect(self._on_ready)
        self.setWindowTitle(tr("cover_window"))
        self.resize(900, 640)

        self.path_label = QLabel()
        self.path_label.setObjectName("muted")
        self.path_label.setTextFormat(Qt.TextFormat.PlainText)
        self.up_button = QPushButton(f"↑ {tr('folder_up')}")
        self.up_button.clicked.connect(lambda: self.show_folder(self.folder.parent))
        self.other_button = QPushButton(tr("other_folder"))
        self.other_button.clicked.connect(self.ask_folder)
        top = QHBoxLayout()
        top.addWidget(self.path_label, 1)
        top.addWidget(self.up_button)
        top.addWidget(self.other_button)

        self.list = QListWidget()
        self.list.setViewMode(QListWidget.ViewMode.IconMode)
        self.list.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.list.setMovement(QListWidget.Movement.Static)
        self.list.setIconSize(QSize(THUMB, THUMB))
        self.list.setGridSize(QSize(THUMB + 30, THUMB + 46))
        self.list.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.list.itemActivated.connect(self._open)          # double click or Enter
        self.list.itemSelectionChanged.connect(self._update)
        self.empty = QLabel(tr("no_photos"))
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setObjectName("muted")

        self.choose_button = QPushButton(tr("choose"))
        self.choose_button.setObjectName("primary")
        self.choose_button.clicked.connect(lambda: self._open(self.list.currentItem()))
        cancel = QPushButton(tr("cancel"))
        cancel.clicked.connect(self.reject)
        bottom = QHBoxLayout()
        bottom.addStretch()
        bottom.addWidget(cancel)
        bottom.addWidget(self.choose_button)
        for button in (self.up_button, self.other_button, self.choose_button, cancel):
            button.setAutoDefault(False)   # Enter belongs to the list

        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(self.empty)
        layout.addWidget(self.list, 1)
        layout.addLayout(bottom)
        self.show_folder(self.folder, current)

    def show_folder(self, folder: Path, select: Path | None = None):
        self.ticket += 1
        self.pool.clear()
        self.folder = Path(folder)
        self.path_label.setText("\u2066" + str(self.folder) + "\u2069")   # a path reads left to right
        self.up_button.setEnabled(self.folder.parent != self.folder)
        folders, photos = contents(self.folder)
        self.list.clear()
        folder_icon = self.style().standardIcon(QStyle.StandardPixmap.SP_DirIcon)
        grey = QPixmap(THUMB, THUMB)
        grey.fill(QColor(128, 128, 128, 50))
        current = None
        for path in folders + photos:
            is_folder = path in folders
            name = f"\u2066{path.name}\u2069"   # "01_photo.jpg" must not turn around in Hebrew
            item = QListWidgetItem(folder_icon if is_folder else QIcon(grey), name)
            item.setTextAlignment(Qt.AlignmentFlag.AlignHCenter)
            item.setData(Qt.ItemDataRole.UserRole, str(path))
            item.setToolTip(path.name)
            self.list.addItem(item)
            if not is_folder:
                self.pool.start(_Thumbnail(self.ticket, self.list.count() - 1, path, self.signals))
                if select == path:
                    current = item
        self.empty.setVisible(not photos)
        if current or self.list.count():
            self.list.setCurrentItem(current or self.list.item(0))
        if current:
            self.list.scrollToItem(current)
        self.list.setFocus()
        self._update()

    def ask_folder(self):
        folder = QFileDialog.getExistingDirectory(self, tr("other_folder"), str(self.folder))
        if folder:
            self.show_folder(Path(folder))

    def _on_ready(self, ticket: int, row: int, image: QImage):
        if ticket == self.ticket:
            self.list.item(row).setIcon(QIcon(QPixmap.fromImage(image)))

    def _update(self):
        self.choose_button.setEnabled(bool(self.list.selectedItems()))

    def _open(self, item: QListWidgetItem | None):
        if item is None:
            return
        path = Path(item.data(Qt.ItemDataRole.UserRole))
        if path.is_dir():
            self.show_folder(path)
            return
        self.chosen = path
        self.accept()

    def done(self, code: int):
        self.ticket += 1
        self.pool.clear()
        self.pool.waitForDone()
        super().done(code)
