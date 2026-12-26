"""Large view of one photo, before and after the fixes, to decide about it."""
from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import QCheckBox, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from core.fix import SOFT, FixPlan, apply_fix, apply_reduced, plan_fix
from core.photos import load_upright
from core.select import KEEP, MAYBE, SKIP
from ui.loader import LatestOnly, to_qimage
from ui.strings import language, tr
from ui.theme import GlassDialog

SHOWN = 1400      # pixels, for the whole picture
FRAGMENT = 420    # pixels of the original, for the close look


def before_and_after(full: Image.Image, plan: FixPlan, zoom: bool) -> tuple[Image.Image, Image.Image]:
    """The two pictures to show. The close look is the middle of the photo at its real size."""
    if zoom:
        width, height = full.size
        side = min(FRAGMENT, width, height)
        left, top = (width - side) // 2, (height - side) // 2
        piece = full.crop((left, top, left + side, top + side))
        after = apply_fix(piece, plan)
        return piece.resize(after.size, Image.Resampling.BICUBIC), after
    return apply_reduced(full, plan, SHOWN)


class Preview(GlassDialog):
    """`rows` are the photos that can be browsed; `owner` is the main window."""

    def __init__(self, owner, rows: list[int], start: int):
        super().__init__(owner)
        self.owner, self.rows, self.position = owner, rows, rows.index(start)
        self.resize(1150, 760)
        self.pixmaps = [QPixmap(), QPixmap()]
        self.render = LatestOnly(self)

        pictures = QGridLayout()
        self.pictures = []
        for column, key in enumerate(("before", "after")):
            heading = QLabel(tr(key))
            heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
            heading.setObjectName("muted")
            picture = QLabel()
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
        self.pixmaps = [QPixmap(), QPixmap()]
        for label in self.pictures:
            label.setText(tr("loading"))
        self.changes.setText("")
        self.note.setText("")
        self.show_caption()

        def work():
            full, _ = load_upright(path, 100_000)  # full size
            plan = plan_fix(full, blur)
            before, after = before_and_after(full, plan if improve else FixPlan(), zoom)
            return to_qimage(before), to_qimage(after), plan

        self.render.run(work, self.show_result)

    def show_result(self, result):
        if result is None:
            for label in self.pictures:
                label.setText(tr("broken"))
            return
        before, after, plan = result
        names = [tr(name, factor=f"{plan.scale:.1f}") if name == "fix_enlarge" else tr(name) for name in plan.steps()]
        self.changes.setText((", ".join(names) if names else tr("fix_none")) if self.fix_box.isChecked() else "")
        self.note.setText("\n".join(tr(key) for key in self.notes(plan)) if self.fix_box.isChecked() else "")
        self.pixmaps = [QPixmap.fromImage(before), QPixmap.fromImage(after)]
        self.scale()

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
