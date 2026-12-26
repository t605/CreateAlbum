"""Large view of one photo, before and after the fixes, to decide about it."""
from PIL import Image
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QKeySequence, QPainter, QPen, QPixmap, QShortcut
from PySide6.QtWidgets import QCheckBox, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from core.fix import SOFT, FixPlan, apply_fix, apply_reduced, plan_fix
from core.photos import load_upright
from core.select import KEEP, MAYBE, SKIP
from ui.loader import LatestOnly, to_qimage
from ui.strings import language, tr
from ui.theme import GlassDialog

SHOWN = 1400      # pixels, for the whole picture
FRAGMENT = 420    # pixels of the original, for the close look
FRAGMENT_MIN, FRAGMENT_MAX = 210, 1260     # how far the mouse wheel can change that
WHEEL_STEP = 1.25


def fragment_box(size: tuple[int, int], center: tuple[float, float] | None,
                 side: float = FRAGMENT) -> tuple[int, int, int, int]:
    """The square of the photo that the close look shows. It never leaves the photo.

    `center` is in pixels of the photo; None means its middle.
    """
    width, height = size
    side = int(round(max(1, min(side, width, height))))
    x, y = center or (width / 2, height / 2)
    left = int(round(max(0, min(x - side / 2, width - side))))
    top = int(round(max(0, min(y - side / 2, height - side))))
    return left, top, left + side, top + side


def before_and_after(full: Image.Image, plan: FixPlan, zoom: bool,
                     box: tuple | None = None) -> tuple[Image.Image, Image.Image]:
    """The two pictures to show. The close look is the part `box` of the photo, else its middle."""
    if zoom:
        piece = full.crop(box or fragment_box(full.size, None))
        after = apply_fix(piece, plan)
        return piece.resize(after.size, Image.Resampling.BICUBIC), after
    return apply_reduced(full, plan, SHOWN)


class Picture(QLabel):
    """One of the two pictures. In the close look it is dragged with the mouse."""

    dragged = Signal(float, float)    # how far the mouse moved, in screen points
    wheeled = Signal(int)             # +1 closer, -1 farther

    def __init__(self):
        super().__init__()
        self.movable = False
        self.last: QPointF | None = None

    def set_movable(self, movable: bool):
        self.movable, self.last = movable, None
        if movable:
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        else:
            self.unsetCursor()

    def mousePressEvent(self, event):
        if self.movable and event.button() == Qt.MouseButton.LeftButton:
            self.last = event.position()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if self.last is not None:
            step, self.last = event.position() - self.last, event.position()
            self.dragged.emit(step.x(), step.y())

    def mouseReleaseEvent(self, event):
        if self.last is not None:
            self.last = None
            self.setCursor(Qt.CursorShape.OpenHandCursor)

    def wheelEvent(self, event):
        turn = event.angleDelta().y()
        if self.movable and turn:
            self.wheeled.emit(1 if turn > 0 else -1)
        else:
            event.ignore()


class Overview(QLabel):
    """The whole photo, small, with a frame around the part shown large. Click or drag the frame."""

    picked = Signal(float, float)     # the chosen point, as parts (0..1) of the photo's width and height
    wheeled = Signal(int)

    def __init__(self):
        super().__init__()
        self.picture = QPixmap()
        self.part = QRectF()          # the frame, as parts of the photo
        self.setFixedHeight(150)
        self.setMinimumWidth(240)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def area(self) -> QRectF:
        """Where the small photo is drawn inside this widget."""
        if self.picture.isNull():
            return QRectF()
        size = self.picture.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        return QRectF((self.width() - size.width()) / 2, (self.height() - size.height()) / 2,
                      size.width(), size.height())

    def paintEvent(self, event):
        area = self.area()
        if area.isEmpty():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawPixmap(area, self.picture, QRectF(self.picture.rect()))
        frame = QRectF(area.x() + self.part.x() * area.width(), area.y() + self.part.y() * area.height(),
                       self.part.width() * area.width(), self.part.height() * area.height())
        for colour, thickness in ((QColor(0, 0, 0, 200), 4), (QColor(255, 255, 255), 2)):
            painter.setPen(QPen(colour, thickness))
            painter.drawRect(frame)

    def pick(self, point: QPointF):
        area = self.area()
        if not area.isEmpty():
            self.picked.emit((point.x() - area.x()) / area.width(), (point.y() - area.y()) / area.height())

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.pick(event.position())

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton:
            self.pick(event.position())

    def wheelEvent(self, event):
        if turn := event.angleDelta().y():
            self.wheeled.emit(1 if turn > 0 else -1)


class Preview(GlassDialog):
    """`rows` are the photos that can be browsed; `owner` is the main window."""

    def __init__(self, owner, rows: list[int], start: int):
        super().__init__(owner)
        self.owner, self.rows, self.position = owner, rows, rows.index(start)
        self.resize(1150, 760)
        self.pixmaps = [QPixmap(), QPixmap()]
        self.render = LatestOnly(self)
        self.full = self.plan = self.path = None     # the photo on screen, kept for moving the close look
        self.center = None                           # of the close look, in pixels of the photo
        self.side = FRAGMENT
        self.moved = False                           # moved again while a part was being corrected

        pictures = QGridLayout()
        self.pictures = []
        for column, key in enumerate(("before", "after")):
            heading = QLabel(tr(key))
            heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
            heading.setObjectName("muted")
            picture = Picture()
            picture.dragged.connect(lambda dx, dy, p=picture: self.drag(p, dx, dy))
            picture.wheeled.connect(self.closer)
            picture.setAlignment(Qt.AlignmentFlag.AlignCenter)
            picture.setMinimumSize(200, 200)
            pictures.addWidget(heading, 0, column)
            pictures.addWidget(picture, 1, column)
            pictures.setColumnStretch(column, 1)
            self.pictures.append(picture)
        pictures.setRowStretch(1, 1)

        self.caption = QLabel()
        self.caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.changes = QLabel()
        self.changes.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.note = QLabel()           # what the fixes cannot do for this photo
        self.note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.note.setWordWrap(True)
        self.note.setObjectName("muted")

        self.overview = Overview()
        self.overview.picked.connect(self.look_at)
        self.overview.wheeled.connect(self.closer)
        self.hint = QLabel(tr("zoom_hint"))
        self.hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hint.setObjectName("muted")
        self.overview.hide()
        self.hint.hide()

        options = QHBoxLayout()
        self.fix_box = QCheckBox(tr("fix_this"))
        self.fix_box.clicked.connect(self.toggle_fix)
        self.zoom_box = QCheckBox(tr("zoom"))
        self.zoom_box.clicked.connect(self.show_photo)
        options.addStretch()
        options.addWidget(self.fix_box)
        options.addWidget(self.zoom_box)
        options.addStretch()

        buttons = QHBoxLayout()
        previous, following = QPushButton(tr("previous")), QPushButton(tr("next"))
        previous.clicked.connect(lambda: self.step(-1))
        following.clicked.connect(lambda: self.step(1))
        buttons.addWidget(previous)
        buttons.addStretch()
        for category, mark in ((KEEP, "✓"), (MAYBE, "?"), (SKIP, "✕")):
            button = QPushButton(f"{mark} {tr(category)}")
            button.clicked.connect(lambda _=False, c=category: self.decide(c))
            buttons.addWidget(button)
        buttons.addStretch()
        buttons.addWidget(following)

        layout = QVBoxLayout(self)
        layout.addLayout(pictures, 1)
        layout.addWidget(self.overview)
        layout.addWidget(self.hint)
        layout.addWidget(self.caption)
        layout.addWidget(self.changes)
        layout.addWidget(self.note)
        layout.addLayout(options)
        layout.addLayout(buttons)

        back, forward = Qt.Key.Key_Left, Qt.Key.Key_Right
        if language() == "he":
            back, forward = forward, back
        QShortcut(QKeySequence(back), self, lambda: self.step(-1))
        QShortcut(QKeySequence(forward), self, lambda: self.step(1))
        self.show_photo()

    @property
    def row(self) -> int:
        return self.rows[self.position]

    def step(self, by: int):
        self.position = (self.position + by) % len(self.rows)
        self.show_photo()

    def decide(self, category: str):
        self.owner.move_to([self.row], category)
        self.show_caption()

    def toggle_fix(self):
        self.owner.set_fix(self.row, self.fix_box.isChecked())
        self.show_photo()

    def show_photo(self):
        row = self.row
        improve = row not in self.owner.unfixed_rows
        self.fix_box.setChecked(improve)
        metrics = self.owner.metrics[row]
        path, blur, zoom = self.owner.photos[row].path, metrics.blur if metrics else None, self.zoom_box.isChecked()
        if path != self.path:     # another photo: start from its middle
            self.path, self.full, self.plan = path, None, None
            self.center, self.side = None, FRAGMENT
            self.overview.picture = QPixmap()
        loaded, known, center, side = self.full, self.plan, self.center, self.side
        self.moved = False
        for picture in self.pictures:
            picture.set_movable(zoom)
        self.overview.setVisible(zoom)
        self.hint.setVisible(zoom)
        self.pixmaps = [QPixmap(), QPixmap()]
        for label in self.pictures:
            label.setText(tr("loading"))
        self.changes.setText("")
        self.note.setText("")
        self.show_caption()

        def work():
            full, plan = loaded, known
            if full is None:
                full, _ = load_upright(path, 100_000)  # full size
                plan = plan_fix(full, blur)
            box = fragment_box(full.size, center, side) if zoom else None
            before, after = before_and_after(full, plan if improve else FixPlan(), zoom, box)
            small = full.copy()
            small.thumbnail((480, 480))
            return to_qimage(before), to_qimage(after), plan, full, to_qimage(small)

        self.render.run(work, self.show_result)

    def show_result(self, result):
        if result is None:
            for label in self.pictures:
                label.setText(tr("broken"))
            return
        before, after, plan, self.full, small = result
        self.plan = plan
        self.overview.picture = QPixmap.fromImage(small)
        self.show_frame()
        names = [tr(name, factor=f"{plan.scale:.1f}") if name == "fix_enlarge" else tr(name) for name in plan.steps()]
        self.changes.setText((", ".join(names) if names else tr("fix_none")) if self.fix_box.isChecked() else "")
        self.note.setText("\n".join(tr(key) for key in self.notes(plan)) if self.fix_box.isChecked() else "")
        self.pixmaps = [QPixmap.fromImage(before), QPixmap.fromImage(after)]
        self.scale()
        if self.moved:     # dragged while the photo was still being prepared
            self.show_part()

    # --- moving the close look ---

    def drag(self, picture: Picture, dx: float, dy: float):
        """The photo follows the hand, so the part shown moves the other way."""
        shown = picture.pixmap()
        if self.full is None or shown.isNull():
            return
        left, top, right, bottom = fragment_box(self.full.size, self.center, self.side)
        per_point = (right - left) / (shown.width() / shown.devicePixelRatio())
        self.move_to((left + right) / 2 - dx * per_point, (top + bottom) / 2 - dy * per_point)

    def look_at(self, x: float, y: float):
        """A point of the small whole photo was clicked."""
        if self.full is not None:
            self.move_to(x * self.full.width, y * self.full.height)

    def closer(self, turn: int):
        if self.full is None or not self.zoom_box.isChecked():
            return
        limit = min(FRAGMENT_MAX, *self.full.size)
        side = min(self.side, limit) * WHEEL_STEP ** -turn
        self.side = max(min(FRAGMENT_MIN, limit), min(side, limit))
        x, y = self.center or (self.full.width / 2, self.full.height / 2)
        self.move_to(x, y)

    def move_to(self, x: float, y: float):
        half = min(self.side, *self.full.size) / 2     # stop at the edges, so dragging back answers at once
        self.center = (max(half, min(x, self.full.width - half)), max(half, min(y, self.full.height - half)))
        self.show_frame()
        self.show_part()

    def show_frame(self):
        left, top, right, bottom = fragment_box(self.full.size, self.center, self.side)
        width, height = self.full.size
        self.overview.part = QRectF(left / width, top / height, (right - left) / width, (bottom - top) / height)
        self.overview.update()

    def show_part(self):
        """Corrects the part now framed. While one is being made, only the newest place waits."""
        if self.render.busy:
            self.moved = True
            return
        self.moved = False
        full, plan = self.full, self.plan if self.fix_box.isChecked() else FixPlan()
        box = fragment_box(full.size, self.center, self.side)

        def work():
            before, after = before_and_after(full, plan, True, box)
            return to_qimage(before), to_qimage(after)

        self.render.run(work, self.show_moved)

    def show_moved(self, result):
        if result is not None:
            self.pixmaps = [QPixmap.fromImage(picture) for picture in result]
            self.scale()
        if self.moved:
            self.show_part()

    def notes(self, plan: FixPlan) -> list[str]:
        """Plain statements, so that a small or invisible difference is not taken for a fault."""
        metrics = self.owner.metrics[self.row]
        blur = metrics.blur if metrics else None
        keys = ["note_soft"] if blur is not None and blur > SOFT + 0.04 else []
        if plan.scale > 1:
            keys.append("note_enlarge")
        if plan.sharpen and not self.zoom_box.isChecked():
            keys.append("note_zoom")
        return keys

    def done(self, code: int):
        self.render.wait()
        super().done(code)

    def show_caption(self):
        verdict = self.owner.verdicts[self.row]
        name = self.owner.photos[self.row].path.name
        self.setWindowTitle(name)
        self.caption.setText(f"{tr(verdict.category)}: {self.owner.reason_text(verdict)}")

    def scale(self):
        for label, pixmap in zip(self.pictures, self.pixmaps):
            if pixmap.isNull():
                continue
            # At Windows 125% or 150% the screen has more pixels than the label says: use them all,
            # otherwise both pictures look soft and the difference between them is lost.
            ratio = label.devicePixelRatioF()
            shown = pixmap.scaled(label.size() * ratio, Qt.AspectRatioMode.KeepAspectRatio,
                                  Qt.TransformationMode.SmoothTransformation)
            shown.setDevicePixelRatio(ratio)
            label.setPixmap(shown)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.scale()
