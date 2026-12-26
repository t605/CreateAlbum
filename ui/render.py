"""Draws album pages with Qt, the same way for the screen and for the PDF."""
import io
import os
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageCms
from PySide6.QtCore import QFile, QIODevice, QMarginsF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPageLayout, QPageSize, QPainter, QPdfWriter

from core.fix import apply_fix, apply_reduced, plan_fix
from core.files import is_whole_pdf
from core.layout import MARGIN, PAGE_HEIGHT, PAGE_WIDTH, TITLE_HEIGHT, Placed, Shot, cover_for, pages_for
from core.photos import load_upright
from ui.loader import to_qimage

FULL_SIZE = 100_000


@dataclass
class Source:
    path: Path
    improve: bool            # apply the fixes
    blur: float | None
    shot: Shot


@dataclass
class Album:
    sources: dict            # key -> Source
    right_to_left: bool
    title: str
    cover: Source            # any photo; it need not be one of the sources
    cover_chosen: bool = False   # True: the user picked it
    pages: list = field(default_factory=list)

    def __post_init__(self):
        self.pages = pages_for([source.shot for source in self.sources.values()], self.right_to_left)

    @property
    def page_count(self) -> int:
        return len(self.pages) + 1   # and the cover

    def layout(self, number: int) -> list[Placed]:
        if number == 0:
            return [cover_for(self.cover.shot)]
        return self.pages[number - 1]


def to_srgb(picture: Image.Image, profile: bytes | None) -> Image.Image:
    """iPhone photos use a wider colour range; without this they print dull."""
    if not profile:
        return picture
    try:
        return ImageCms.profileToProfile(
            picture, ImageCms.ImageCmsProfile(io.BytesIO(profile)), ImageCms.createProfile("sRGB"),
            outputMode="RGB")
    except ImageCms.PyCMSError:
        return picture


def page_picture(source: Source, width: int, height: int) -> QImage:
    """The photo, fixed if wanted, no larger than its place on the page needs."""
    with Image.open(source.path) as image:
        profile = image.info.get("icc_profile")
    picture, _ = load_upright(source.path, FULL_SIZE)
    if source.improve:
        plan = plan_fix(picture, source.blur)
        if max(width, height) < max(picture.size) / 2:    # small on screen: fix a smaller copy
            _, picture = apply_reduced(picture, plan, max(width, height) * 2)
        else:
            picture = apply_fix(picture, plan)
    if picture.width > width:
        picture = picture.resize((width, height), Image.Resampling.LANCZOS)
    return to_qimage(to_srgb(picture, profile))


def paint_page(painter: QPainter, album: Album, number: int, per_mm: float, picture_of) -> list[str]:
    """`picture_of(source, width, height)` supplies the photos. Returns the names that failed."""
    failed = []
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.fillRect(QRectF(0, 0, PAGE_WIDTH * per_mm, PAGE_HEIGHT * per_mm), QColor("white"))
    for place in album.layout(number):
        source = album.cover if number == 0 else album.sources[place.key]
        target = QRectF(place.x * per_mm, place.y * per_mm, place.width * per_mm, place.height * per_mm)
        try:
            picture = picture_of(source, max(1, round(target.width())), max(1, round(target.height())))
            painter.drawImage(target, picture)
        except Exception:  # a photo was moved or the stick pulled out
            painter.fillRect(target, QColor("#dddddd"))
            failed.append(source.path.name)
    if number == 0:
        font = QFont()
        font.setPixelSize(max(1, round(14 * per_mm)))
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor("#222222"))
        box = QRectF(MARGIN * per_mm, (PAGE_HEIGHT - MARGIN - TITLE_HEIGHT) * per_mm,
                     (PAGE_WIDTH - 2 * MARGIN) * per_mm, TITLE_HEIGHT * per_mm)
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, album.title)
    return failed


def write_pdf(album: Album, path: Path, dpi: int, progress=None) -> list[str]:
    """A4 landscape, one album page per sheet. Returns the names of photos that failed.

    The file is written beside the target and only takes its place when it is complete,
    so a full disk or a pulled USB stick does not destroy an earlier PDF.
    """
    temporary = Path(f"{path}.part")
    output = QFile(str(temporary))
    if not output.open(QIODevice.OpenModeFlag.WriteOnly):
        raise OSError(f"cannot write {path}")
    try:
        writer = QPdfWriter(output)
        writer.setResolution(dpi)
        writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
        writer.setPageOrientation(QPageLayout.Orientation.Landscape)
        writer.setPageMargins(QMarginsF(0, 0, 0, 0))
        painter = QPainter()
        if not painter.begin(writer):
            raise OSError(f"cannot write {path}")
        failed = []
        try:
            for number in range(album.page_count):
                if number:
                    writer.newPage()
                failed += paint_page(painter, album, number, dpi / 25.4, page_picture)
                if progress:
                    progress(number + 1)
        finally:
            painter.end()
            del writer   # before its file is closed
        written = output.flush() and output.error() == QFile.FileError.NoError
        output.close()
        if not written or not is_whole_pdf(temporary):   # Qt itself reports success
            raise OSError(f"{path} could not be written completely")
        os.replace(temporary, path)
    finally:
        output.close()
        temporary.unlink(missing_ok=True)
    return failed
