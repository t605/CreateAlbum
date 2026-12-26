"""The main window: open a folder, see what goes into the album, save the chosen photos."""
from pathlib import Path

from PySide6.QtCore import QRect, QSize, Qt, QThreadPool
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QTabBar,
    QVBoxLayout,
)

from core import project
from core.analyze import measure
from core.export import export
from core.layout import Shot
from core.photos import load_upright
from core.version import VERSION
from core.select import KEEP, MAYBE, SKIP, Verdict, select
from ui import strings
from ui.album import AlbumWindow
from ui.cover_picker import CoverPicker
from ui.loader import WORK_SIZE, CheckTask, ScanTask, Signals, WorkSignals, WorkTask
from ui.preview import Preview
from ui.render import Album, Source
from ui.settings import settings
from ui.strings import tr
from ui.theme import TONES, Backdrop

THUMB = 180
TABS = (None, KEEP, MAYBE, SKIP)
STYLE = {KEEP: ("✓", TONES["keep"]), MAYBE: ("?", TONES["maybe"]), SKIP: ("✕", TONES["skip"])}


def framed(picture: QPixmap, colour: str | None) -> QIcon:
    """The thumbnail centred in a square, with a coloured stripe for its group."""
    canvas = QPixmap(THUMB, THUMB + 8)
    canvas.fill(Qt.GlobalColor.transparent)
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    corner = QRect((THUMB - picture.width()) // 2, (THUMB - picture.height()) // 2, picture.width(), picture.height())
    shape = QPainterPath()
    shape.addRoundedRect(corner, 10, 10)
    painter.setClipPath(shape)
    painter.drawPixmap(corner, picture)
    painter.setClipping(False)
    if colour:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(colour))
        painter.drawRoundedRect(QRect(THUMB // 4, THUMB + 2, THUMB // 2, 5), 2.5, 2.5)
    painter.end()
    return QIcon(canvas)


class MainWindow(QMainWindow):
    def __init__(self, logo: Path):
        super().__init__()
        self.resize(1280, 820)

        self.pool = QThreadPool(self)
        self.copy_pool = QThreadPool(self)
        self.signals = Signals()
        self.signals.found.connect(self._on_found)
        self.signals.checked.connect(self._on_checked)
        self.work = WorkSignals()
        self.work.progress.connect(self._on_copied)
        self.work.done.connect(self._on_work_done)
        self.after_work = None

        self.job = 0  # results of an earlier folder are ignored
        self.exporting = False
        self._reset()

        header = QHBoxLayout()
        if logo.exists():
            picture = QLabel()
            picture.setPixmap(QIcon(str(logo)).pixmap(40, 40))
            header.addWidget(picture)
        self.title = QLabel()
        self.title.setObjectName("title")
        header.addWidget(self.title)
        header.addStretch()
        self.language_box = QComboBox()
        for code, name in strings.LANGUAGES.items():
            self.language_box.addItem(name, code)
        self.language_box.setCurrentIndex(self.language_box.findData(strings.language()))
        self.language_box.currentIndexChanged.connect(self._change_language)
        header.addWidget(self.language_box)
        self.open_album_button = QPushButton()
        self.open_album_button.clicked.connect(self.choose_album)
        header.addWidget(self.open_album_button)
        self.open_button = QPushButton()
        self.open_button.setObjectName("primary")
        self.open_button.clicked.connect(self.choose_folder)
        header.addWidget(self.open_button)

        self.tabs = QTabBar()
        for _ in TABS:
            self.tabs.addTab("")
        self.tabs.setExpanding(False)
        self.tabs.setDrawBase(False)
        self.tabs.currentChanged.connect(self._filter)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.hint.setObjectName("muted")

        self.message = QLabel()
        self.message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.message.setObjectName("muted")

        self.grid = QListWidget()
        self.grid.setViewMode(QListWidget.ViewMode.IconMode)
        self.grid.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.grid.setMovement(QListWidget.Movement.Static)
        self.grid.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        self.grid.setIconSize(QSize(THUMB, THUMB + 8))
        self.grid.setGridSize(QSize(THUMB + 30, THUMB + 56))
        self.grid.itemDoubleClicked.connect(lambda item: self.open_preview(self.grid.row(item)))

        self.pages = QStackedWidget()
        self.pages.addWidget(self.message)
        self.pages.addWidget(self.grid)

        footer = QHBoxLayout()
        self.move_buttons = {}
        for category in (KEEP, MAYBE, SKIP):
            button = QPushButton()
            button.setObjectName(category)
            button.clicked.connect(lambda _=False, c=category: self.move_selected(c))
            self.move_buttons[category] = button
            footer.addWidget(button)
        footer.addStretch()
        self.fix_box = QCheckBox()
        self.fix_box.setChecked(True)
        self.fix_box.clicked.connect(lambda: self.mark_changed())
        footer.addWidget(self.fix_box)
        self.save_album_button = QPushButton()
        self.save_album_button.clicked.connect(self.save_album)
        footer.addWidget(self.save_album_button)
        self.save_button = QPushButton()
        self.save_button.clicked.connect(self.choose_destination)
        footer.addWidget(self.save_button)
        self.album_button = QPushButton()
        self.album_button.setObjectName("primary")
        self.album_button.clicked.connect(self.open_album)
        footer.addWidget(self.album_button)

        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.hide()

        panel = QFrame()
        panel.setObjectName("card")
        inside = QVBoxLayout(panel)
        inside.setContentsMargins(16, 14, 16, 14)
        inside.addWidget(self.tabs)
        inside.addWidget(self.hint)
        inside.addWidget(self.pages, 1)
        inside.addWidget(self.progress)

        bar = QFrame()
        bar.setObjectName("card")
        footer.setContentsMargins(12, 10, 12, 10)
        bar.setLayout(footer)

        central = Backdrop()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(20, 16, 20, 8)
        layout.setSpacing(12)
        layout.addLayout(header)
        layout.addWidget(panel, 1)
        layout.addWidget(bar)
        self.setCentralWidget(central)
        self._retranslate()

    def _reset(self):
        self.photos, self.pictures, self.metrics, self.opened = [], [], [], []
        self.verdicts: list[Verdict] = []
        self.done = 0
        self.unfixed_rows: set[int] = set()  # photos the user wants left as they are
        self.folder: Path | None = None
        self.saved: dict | None = None       # choices of an opened album, applied after checking
        self.album_title: str | None = None  # None: the program's name, in the current language
        self.cover_path: Path | None = None  # None: the program chooses
        self.changed = False                 # choices not yet saved in an album
        self.empty_key = "empty_hint"

    # ---------- texts and state ----------

    def _change_language(self):
        code = self.language_box.currentData()
        strings.set_language(code)
        settings().setValue("language", code)
        QApplication.instance().setLayoutDirection(
            Qt.LayoutDirection.RightToLeft if code == "he" else Qt.LayoutDirection.LeftToRight)
        self._retranslate()

    def _retranslate(self):
        self.setWindowTitle(f"{tr('title')} {VERSION}")
        self.title.setText(tr("title"))
        self.open_button.setText(tr("open_folder"))
        self.open_album_button.setText(tr("open_album"))
        self.save_album_button.setText(tr("save_album"))
        self.save_button.setText(tr("save"))
        self.album_button.setText(tr("album"))
        self.fix_box.setText(tr("fix_on_save"))
        self.hint.setText(tr("hint"))
        self.message.setText(tr(self.empty_key))
        for category, button in self.move_buttons.items():
            button.setText(f"{STYLE[category][0]} {tr(category)}")
        for row in range(len(self.verdicts)):
            self._paint(row)
        self._update_counts()

    def _update_counts(self):
        counts = {category: sum(v.category == category for v in self.verdicts) for category in (KEEP, MAYBE, SKIP)}
        ready = bool(self.verdicts)
        for index, category in enumerate(TABS):
            name = tr(category or "tab_all")
            number = len(self.photos) if category is None else counts[category]
            self.tabs.setTabText(index, f"{name} ({number})" if ready else name)
        for button in self.move_buttons.values():
            button.setEnabled(ready)
        self.save_button.setEnabled(ready and counts[KEEP] > 0 and not self.exporting)
        self.album_button.setEnabled(ready and counts[KEEP] > 0 and not self.exporting)
        self.open_button.setEnabled(not self.exporting)
        self.open_album_button.setEnabled(not self.exporting)
        self.save_album_button.setEnabled(ready and not self.exporting)
        if ready and not self.exporting:
            self.statusBar().showMessage(tr("ready", total=len(self.photos), **counts))

    def reason_text(self, verdict: Verdict) -> str:
        text = tr(verdict.reason)
        return f"{text} ({verdict.similar_to})" if verdict.similar_to else text

    def _paint(self, row: int):
        item, verdict, photo = self.grid.item(row), self.verdicts[row], self.photos[row]
        mark, colour = STYLE[verdict.category]
        item.setIcon(framed(self.pictures[row], colour))
        item.setText(f"{mark} {tr(verdict.reason)}")
        when = photo.taken.strftime("%d.%m.%Y %H:%M") if photo.taken else tr("no_date")
        item.setToolTip(f"{photo.path.name}\n{when}\n{self.reason_text(verdict)}")

    def _filter(self):
        wanted = TABS[self.tabs.currentIndex()]
        self.grid.clearSelection()
        for row in range(self.grid.count()):
            hidden = bool(wanted and self.verdicts and self.verdicts[row].category != wanted)
            self.grid.item(row).setHidden(hidden)
        self.grid.doItemsLayout()

    # ---------- loading and checking ----------

    def choose_folder(self):
        folder = QFileDialog.getExistingDirectory(self, tr("choose_folder"))
        if folder and self.may_leave_album():
            album = project.saved_album_at(Path(folder))
            if album:   # open it with its choices, or saving would replace them with automatic ones
                self.load_album(album / project.FILE_NAME)
            else:
                self.load_folder(Path(folder))

    def load_folder(self, folder: Path):
        self.job += 1
        self.pool.clear()  # drop queued work of the previous folder
        self._reset()
        self.folder = Path(folder)
        self.grid.clear()
        self.tabs.setCurrentIndex(0)
        self.empty_key = "searching"
        self.message.setText(tr(self.empty_key))
        self.pages.setCurrentWidget(self.message)
        self.progress.hide()
        self._update_counts()
        self.statusBar().showMessage(str(folder))
        self.pool.start(ScanTask(self.job, folder, self.signals))

    def _on_found(self, job: int, photos: list):
        if job != self.job:
            return
        if not photos:
            self.empty_key = "no_photos"
            self.message.setText(tr(self.empty_key))
            return
        self.photos = photos
        placeholder = QPixmap(THUMB, THUMB)
        placeholder.fill(QColor(128, 128, 128, 50))
        self.pictures = [placeholder] * len(photos)
        self.metrics = [None] * len(photos)
        self.opened = [False] * len(photos)
        for photo in photos:
            item = QListWidgetItem(framed(placeholder, None), photo.path.name)
            item.setTextAlignment(Qt.AlignmentFlag.AlignHCenter)
            self.grid.addItem(item)
        self.pages.setCurrentWidget(self.grid)
        self.progress.setRange(0, len(photos))
        self.progress.setValue(0)
        self.progress.show()
        for row, photo in enumerate(photos):
            self.pool.start(CheckTask(job, row, photo.path, THUMB, self.signals))

    def _on_checked(self, job: int, row: int, image, metrics):
        if job != self.job:
            return
        if image is not None:
            self.opened[row] = True
            self.metrics[row] = metrics
            self.pictures[row] = QPixmap.fromImage(image)
            self.grid.item(row).setIcon(framed(self.pictures[row], None))
        self.done += 1
        total = len(self.photos)
        self.progress.setValue(self.done)
        if self.done < total:
            self.statusBar().showMessage(tr("checking", done=self.done, total=total))
            return
        self.progress.hide()
        # Series can only be compared once every photo has been measured.
        self.verdicts = select(self.photos, self.metrics, self.opened)
        missing = self._apply_saved() if self.saved else 0
        for index in range(total):
            self._paint(index)
        self._filter()
        self._update_counts()
        if missing:
            QMessageBox.warning(self, tr("title"), tr("missing_photos", count=missing))

    # ---------- the user's own decisions ----------

    def move_to(self, rows: list[int], category: str):
        for row in rows:
            if self.verdicts[row].category != category:
                self.verdicts[row] = Verdict(category, "manual")
                self._paint(row)
                self.mark_changed()
        self._update_counts()

    def move_selected(self, category: str):
        rows = [self.grid.row(item) for item in self.grid.selectedItems()]
        if rows and self.verdicts:
            self.move_to(rows, category)
            self._filter()

    def open_preview(self, row: int):
        if not self.verdicts:
            return
        rows = [index for index in range(self.grid.count()) if not self.grid.item(index).isHidden()]
        Preview(self, rows, row).exec()
        self._filter()

    # ---------- the album ----------

    def mark_changed(self):
        self.changed = True

    def set_fix(self, row: int, improve: bool):
        if improve:
            self.unfixed_rows.discard(row)
        else:
            self.unfixed_rows.add(row)
        self.mark_changed()

    def improves(self, row: int) -> bool:
        return self.fix_box.isChecked() and row not in self.unfixed_rows

    def blur(self, row: int):
        return self.metrics[row].blur if self.metrics[row] else None

    def build_album(self) -> Album | None:
        sources = {}
        for row, (verdict, metrics) in enumerate(zip(self.verdicts, self.metrics)):
            if verdict.category == KEEP and metrics is not None:
                sources[row] = self._source(row)
        if not sources:
            return None
        cover = self.cover_source(self.cover_path) if self.cover_path else None
        chosen = cover is not None
        if not cover:  # a large, sharp, wide photo makes the best cover
            cover = sources[max(sources, key=lambda r: (self.metrics[r].aspect >= 1, self.metrics[r].long_side >= 2000,
                                                        -(self.metrics[r].blur or 1)))]
        title = tr("title") if self.album_title is None else self.album_title
        return Album(sources, strings.language() == "he", title, cover, chosen)

    @staticmethod
    def _make_source(key: int, path: Path, improve: bool, metrics, taken=None) -> Source:
        wide = metrics.long_side if metrics.aspect >= 1 else round(metrics.long_side * metrics.aspect)
        return Source(path, improve, metrics.blur, Shot(key, metrics.aspect, wide, taken))

    def _source(self, row: int) -> Source:
        photo = self.photos[row]
        return self._make_source(row, photo.path, self.improves(row), self.metrics[row], photo.taken)

    def row_of(self, path: Path) -> int | None:
        return next((row for row, photo in enumerate(self.photos) if photo.path == path), None)

    def cover_source(self, path: Path) -> Source | None:
        """Any photo can be the cover, also one from another folder. None: it cannot be opened."""
        row = self.row_of(path)
        if row is not None and self.metrics[row] is not None:
            return self._source(row)
        try:
            picture, long_side = load_upright(path, WORK_SIZE)
            return self._make_source(-1, path, self.fix_box.isChecked(), measure(picture, long_side))
        except Exception:
            return None

    def pick_cover(self, parent, current: Path) -> Source | None:
        """Shows the chooser, starting in the folder the album's photos came from."""
        picker = CoverPicker(parent, self.folder, current)
        picker.exec()
        if not picker.chosen:
            return None
        source = self.cover_source(picker.chosen)
        if source is None:
            QMessageBox.warning(parent, tr("title"), tr("cover_bad"))
            return None
        self.cover_path = picker.chosen
        self.mark_changed()
        return source

    def _album_edited(self, album: Album):
        if album.title != tr("title"):
            self.album_title = album.title
        self.mark_changed()

    def open_album(self):
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            album = self.build_album()
            window = AlbumWindow(self, album, self._album_edited, self.pick_cover) if album else None
        finally:
            QApplication.restoreOverrideCursor()
        if window:
            window.exec()

    # ---------- albums kept on the computer ----------

    def choose_album(self):
        if not self.may_leave_album():
            return
        file, _ = QFileDialog.getOpenFileName(self, tr("album_file"), str(Path.home()), "album.json (*.json)")
        if file:
            self.load_album(Path(file))

    def load_album(self, file: Path):
        try:
            folder, data = project.read(file)
        except ValueError:
            QMessageBox.warning(self, tr("title"), tr("album_bad"))
            return
        self.load_folder(folder)
        self.saved = {**data, "album_folder": file.parent}
        self.fix_box.setChecked(bool(data.get("fix_on_save", True)))

    def _apply_saved(self) -> int:
        """Puts the saved choices back. Returns how many saved photos are gone."""
        saved, self.saved = self.saved, None
        rows = {photo.path.relative_to(self.folder).as_posix(): row for row, photo in enumerate(self.photos)}
        missing = 0
        for name, choice in saved["photos"].items():
            row = rows.get(name)
            if row is None:
                missing += 1
                continue
            if choice.get("category") in (KEEP, MAYBE, SKIP) and choice.get("reason") in strings.TEXTS["he"]:
                self.verdicts[row] = Verdict(choice["category"], choice["reason"], choice.get("similar_to"))
            if not choice.get("fix", True):
                self.unfixed_rows.add(row)
        self.album_title = saved.get("title")
        cover = rows.get(saved.get("cover"))
        if cover is not None:
            self.cover_path = self.photos[cover].path
        elif saved.get("cover_file"):   # a cover from elsewhere, copied into the album
            kept = project.cover_file(saved["album_folder"], saved["cover_file"])
            if kept:
                self.cover_path = kept
            else:
                missing += 1
        return missing

    def album_data(self) -> dict:
        names = [photo.path.relative_to(self.folder).as_posix() for photo in self.photos]
        row = None if self.cover_path is None else self.row_of(self.cover_path)
        return {
            "title": self.album_title,
            "cover": None if row is None else names[row],
            "fix_on_save": self.fix_box.isChecked(),
            "photos": {name: {"category": v.category, "reason": v.reason, "similar_to": v.similar_to,
                              "fix": row not in self.unfixed_rows}
                       for row, (name, v) in enumerate(zip(names, self.verdicts))},
        }

    def save_album(self, checked=False, destination: Path | None = None):
        """Updates the opened album, or makes a new one with copies of all the photos."""
        if not self.verdicts or self.exporting:
            return
        album = project.album_folder_of(self.folder)
        outside = self.cover_path if self.cover_path and self.row_of(self.cover_path) is None else None
        if outside and not outside.is_file():   # the stick it came from was taken out
            QMessageBox.warning(self, tr("title"), tr("cover_gone", name=outside.name))
            outside = self.cover_path = None
        if album:
            try:
                data = self.album_data()
                if outside:
                    data["cover_file"], self.cover_path = project.keep_cover(outside, album)
                project.write(album, data)
            except OSError:
                QMessageBox.warning(self, tr("title"), tr("save_error"))
                return
            self.changed = False
            QMessageBox.information(self, tr("title"), tr("album_saved", folder=album))
            return
        if destination is None:
            chosen = QFileDialog.getExistingDirectory(self, tr("save_album_to"), str(Path.home()))
            if not chosen:
                return
            destination = Path(chosen)
        paths, source, data = [photo.path for photo in self.photos], self.folder, self.album_data()

        def work(progress):
            folder = project.new_album_folder(destination)
            copies = project.copy_photos(paths, source, folder, progress)
            kept = None
            if outside:
                data["cover_file"], kept = project.keep_cover(outside, folder)
            project.write(folder, data)
            return folder, copies, kept

        self._start_work(work, len(paths), self._album_copied)

    def _album_copied(self, result):
        folder, copies, kept_cover = result
        cover_row = None if self.cover_path is None else self.row_of(self.cover_path)
        if cover_row is not None:
            self.cover_path = copies[cover_row]
        elif kept_cover:
            self.cover_path = kept_cover
        for photo, copy in zip(self.photos, copies):
            photo.path = copy        # from now on we work on the album's own copies
        self.folder = folder / project.PHOTOS
        try:   # again: photos may have been moved while the copies were being made
            data = self.album_data()
            if kept_cover and data["cover"] is None and self.cover_path == kept_cover:
                data["cover_file"] = kept_cover.relative_to(folder).as_posix()
            project.write(folder, data)
        except OSError:
            self.changed = True
            QMessageBox.warning(self, tr("title"), tr("save_error"))
            return
        self.changed = False
        QMessageBox.information(self, tr("title"), tr("album_saved", folder=folder))

    def may_leave_album(self) -> bool:
        """Asks about unsaved choices. False: the user wants to stay."""
        if not (self.changed and self.verdicts):
            return True
        buttons = QMessageBox.StandardButton
        box = QMessageBox(QMessageBox.Icon.Question, tr("title"), tr("unsaved"), parent=self)
        save = box.addButton(tr("yes_save"), QMessageBox.ButtonRole.AcceptRole)
        leave = box.addButton(tr("no_save"), QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(tr("cancel"), QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is leave:
            return True
        if box.clickedButton() is save:
            self.save_album()   # saving a new album continues in the background
            return not self.changed
        return False

    # ---------- saving the chosen photos ----------

    def chosen(self) -> list[tuple]:
        """Photos to save: path, whether to improve it, blur score."""
        return [(photo.path, self.improves(row), self.blur(row))
                for row, (photo, verdict) in enumerate(zip(self.photos, self.verdicts))
                if verdict.category == KEEP]

    def choose_destination(self):
        folder = QFileDialog.getExistingDirectory(self, tr("save_to"))
        if folder:
            self.save_to(Path(folder))

    def save_to(self, destination: Path):
        items = self.chosen()
        self._start_work(lambda progress: export(items, destination, progress), len(items), self._on_exported)

    def _start_work(self, work, total: int, finished):
        self.exporting = True
        self.after_work = finished
        self.export_total = total
        self._update_counts()
        self.progress.setRange(0, total)
        self.progress.setValue(0)
        self.progress.show()
        self.statusBar().showMessage(tr("saving", done=0, total=total))
        self.copy_pool.start(WorkTask(work, self.work))

    def _on_copied(self, count: int):
        self.progress.setValue(count)
        self.statusBar().showMessage(tr("saving", done=count, total=self.export_total))

    def _on_work_done(self, result, error: str):
        self.exporting = False
        self.progress.hide()
        self._update_counts()
        if result is None:
            QMessageBox.warning(self, tr("title"), tr("save_error"))
            return
        self.after_work(result)

    def _on_exported(self, result):
        folder, failed, unfixed = result
        text = tr("saved", count=self.export_total - len(failed), folder=folder)
        if failed:
            text += "\n\n" + tr("not_copied", names=", ".join(failed[:10]))
        if unfixed:
            text += "\n\n" + tr("not_fixed", names=", ".join(unfixed[:10]))
        QMessageBox.information(self, tr("title"), text)

    def closeEvent(self, event):
        if not self.may_leave_album():
            event.ignore()
            return
        self.job += 1
        self.pool.clear()
        self.pool.waitForDone()
        self.copy_pool.waitForDone()
        super().closeEvent(event)
