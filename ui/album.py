"""The album window: leaf through the pages, show them full screen, save a PDF."""
import filecmp
from pathlib import Path

from PySide6.QtCore import Qt, QThreadPool, QTimer
from PySide6.QtGui import QImage, QKeySequence, QPainter, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QFileDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QProgressBar, QPushButton, QVBoxLayout,
)

from core.layout import PAGE_HEIGHT, PAGE_WIDTH
from core.pdf import originals_pdf
from ui.loader import LatestOnly, WorkSignals, WorkTask
from ui.render import Album, page_picture, paint_page, write_pdf
from ui.strings import tr
from ui.theme import GlassDialog

SCREEN_PER_MM = 6           # about 1800 x 1260 pixels per page
SLIDE_SECONDS = 4
PAGES_DPI = 300


def same_photo(one: Path, other: Path) -> bool:
    """The same file, also when one of the two is the album's own copy of it."""
    try:
        return one == other or (one.name == other.name and filecmp.cmp(one, other, shallow=False))
    except OSError:
        return False


class AlbumWindow(GlassDialog):
    def __init__(self, parent, album: Album, on_change=None, pick_cover=None):
        super().__init__(parent)
        self.album, self.number = album, 0
        self.on_change = on_change   # tells the main window about a new title
        self.pick_cover = pick_cover  # opens the chooser; returns the new cover Source, or None
        self.cache: dict = {}
        self.page = QPixmap()
        self.writing = False
        self.render = LatestOnly(self)
        self.pool = QThreadPool(self)
        self.signals = WorkSignals()
        self.signals.progress.connect(self._on_progress)
        self.signals.done.connect(self._on_finished)
        self.setWindowTitle(tr("album_window"))
        self.resize(1100, 850)

        self.title_edit = QLineEdit(album.title)
        self.title_edit.setPlaceholderText(tr("cover_title"))
        self.title_edit.setMaxLength(60)
        self.title_edit.textChanged.connect(self._retitle)
        self.cover_button = QPushButton(tr("choose_cover"))
        self.cover_button.clicked.connect(self.change_cover)
        top = QHBoxLayout()
        top.addWidget(QLabel(tr("cover_title")))
        top.addWidget(self.title_edit, 1)
        top.addWidget(self.cover_button)

        self.picture = QLabel()
        self.picture.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.picture.setMinimumSize(300, 220)
        self.counter = QLabel()
        self.counter.setAlignment(Qt.AlignmentFlag.AlignCenter)

        previous, following = QPushButton(tr("previous")), QPushButton(tr("next"))
        previous.clicked.connect(lambda: self.turn(-1))
        following.clicked.connect(lambda: self.turn(1))
        slides = QPushButton(tr("slideshow"))
        slides.clicked.connect(self.start_slides)
        self.pdf_buttons = []
        for key, originals in (("pdf_originals", True), ("pdf_pages", False)):
            button = QPushButton(tr(key))
            button.clicked.connect(lambda _=False, o=originals: self.ask_pdf(o))
            self.pdf_buttons.append(button)
        self.pdf_buttons[0].setObjectName("primary")
        bottom = QHBoxLayout()
        bottom.addWidget(previous)
        bottom.addWidget(following)
        bottom.addStretch()
        bottom.addWidget(slides)
        for button in self.pdf_buttons:
            bottom.addWidget(button)

        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.hide()

        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(self.picture, 1)
        layout.addWidget(self.counter)
        layout.addLayout(bottom)
        layout.addWidget(self.progress)
        self.controls = [self.title_edit, self.cover_button, previous, following, slides, *self.pdf_buttons]
        for button in self.controls[1:]:
            button.setAutoDefault(False)

        self.timer = QTimer(self)
        self.timer.setInterval(SLIDE_SECONDS * 1000)
        self.timer.timeout.connect(lambda: self.turn(1))
        back, forward = Qt.Key.Key_Left, Qt.Key.Key_Right
        if album.right_to_left:
            back, forward = forward, back
        QShortcut(QKeySequence(back), self, lambda: self.turn(-1))
        QShortcut(QKeySequence(forward), self, lambda: self.turn(1))
        self.show_page()

    # ---------- pages ----------

    def _picture_of(self, source, width, height) -> QImage:
        key = (source.path, width, height)
        if key not in self.cache:
            if len(self.cache) > 60:
                self.cache.clear()
            self.cache[key] = page_picture(source, width, height)
        return self.cache[key]

    def show_page(self):
        number = self.number
        name = tr("cover") if number == 0 else tr("page_of", n=number, total=self.album.page_count - 1)
        self.counter.setText(f"{name}  ·  {tr('loading')}")
        self.cover_button.setVisible(number == 0 and not self.timer.isActive())

        def work():
            canvas = QImage(int(PAGE_WIDTH * SCREEN_PER_MM), int(PAGE_HEIGHT * SCREEN_PER_MM),
                            QImage.Format.Format_RGB32)
            painter = QPainter(canvas)
            try:
                paint_page(painter, self.album, number, SCREEN_PER_MM, self._picture_of)
            finally:
                painter.end()
            return canvas

        def done(canvas):
            if canvas is not None:
                self.page = QPixmap.fromImage(canvas)
                self._scale()
            if not self.writing:
                self.counter.setText(name)

        self.render.run(work, done)

    def turn(self, by: int):
        self.number = (self.number + by) % self.album.page_count
        self.show_page()

    def _retitle(self, text: str):
        self.album.title = text
        if self.on_change:
            self.on_change(self.album)
        if self.number == 0:
            self.show_page()

    def change_cover(self):
        source = self.pick_cover(self, self.album.cover.path) if self.pick_cover else None
        if source:
            self.album.cover, self.album.cover_chosen = source, True
            self.show_page()

    def _scale(self):
        if not self.page.isNull():
            self.picture.setPixmap(self.page.scaled(
                self.picture.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._scale()

    # ---------- full screen ----------

    def start_slides(self):
        self.was = self.size()
        for widget in self.controls:
            widget.hide()
        self.layout().itemAt(0).layout().itemAt(0).widget().hide()
        self.timer.start()
        self.showFullScreen()
        self.show_page()

    def stop_slides(self):
        self.timer.stop()
        for widget in self.controls:
            widget.show()
        self.layout().itemAt(0).layout().itemAt(0).widget().show()
        self.showNormal()
        self.resize(self.was)
        self.show_page()

    def reject(self):   # the Esc key and the close button
        if self.timer.isActive():
            self.stop_slides()
            return
        if not self.writing:
            self.render.wait()
            super().reject()

    def mousePressEvent(self, event):
        if self.timer.isActive():
            self.stop_slides()
        else:
            super().mousePressEvent(event)

    # ---------- PDF ----------

    def ask_pdf(self, originals: bool):
        name = "album-photos.pdf" if originals else "album-pages.pdf"
        path, _ = QFileDialog.getSaveFileName(self, tr("pdf_save_to"), str(Path.home() / name), "PDF (*.pdf)")
        if path:
            self.save_pdf(Path(path if path.lower().endswith(".pdf") else f"{path}.pdf"), originals)

    def save_pdf(self, path: Path, originals: bool):
        album = self.album
        if originals:
            sources = list(album.sources.values())
            if album.cover_chosen:   # the chosen cover opens the file, and is not repeated
                sources = [album.cover] + [s for s in sources if not same_photo(s.path, album.cover.path)]
            items = [(s.path, s.improve, s.blur) for s in sources]
            total, work = len(items), lambda progress: (path, originals_pdf(items, path, progress))
        else:
            total, work = album.page_count, lambda progress: (path, write_pdf(album, path, PAGES_DPI, progress))
        self.writing, self.total = True, total
        for widget in self.controls:
            widget.setEnabled(False)
        self.progress.setRange(0, total)
        self.progress.setValue(0)
        self.progress.show()
        self.counter.setText(tr("pdf_saving", done=0, total=total))
        self.pool.start(WorkTask(work, self.signals))

    def _on_progress(self, done: int):
        self.progress.setValue(done)
        self.counter.setText(tr("pdf_saving", done=done, total=self.total))

    def _on_finished(self, result, error: str):
        self.writing = False
        for widget in self.controls:
            widget.setEnabled(True)
        self.progress.hide()
        self.show_page()
        if result is None:
            QMessageBox.warning(self, self.windowTitle(), tr("pdf_failed"))
            return
        path, failed = result
        text = tr("pdf_done", path=path, size=max(1, round(path.stat().st_size / 1_000_000)))
        if failed:
            text += "\n\n" + tr("pdf_missing", names=", ".join(failed[:10]))
        QMessageBox.information(self, self.windowTitle(), text)
