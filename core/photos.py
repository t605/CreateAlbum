"""Finding and opening photos, without any window code, so a future web version can reuse it.

Files are only read. Nothing here changes, moves or deletes a photo.
"""
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

register_heif_opener()  # lets Pillow open iPhone .heic files

EXTENSIONS = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp", ".bmp", ".tif", ".tiff"}

_EXIF_IFD = 0x8769
_DATE_TIME_ORIGINAL = 36867
_DATE_TIME = 306


@dataclass
class Photo:
    path: Path
    taken: datetime | None  # None: the file has no shooting date (common after WhatsApp)
    modified: float

    @property
    def sort_key(self):
        when = self.taken or datetime.fromtimestamp(self.modified)
        return (when, self.path.name.lower())


def find_photos(folder: Path) -> list[Photo]:
    """All photos in the folder and its subfolders, oldest first."""
    photos = []
    for path in Path(folder).rglob("*"):
        hidden = any(part.startswith(".") for part in path.relative_to(folder).parts)
        if hidden or path.suffix.lower() not in EXTENSIONS or not path.is_file():
            continue
        photos.append(Photo(path, read_date_taken(path), path.stat().st_mtime))
    return sorted(photos, key=lambda photo: photo.sort_key)


def read_date_taken(path: Path) -> datetime | None:
    try:
        with Image.open(path) as image:
            exif = image.getexif()
            text = exif.get_ifd(_EXIF_IFD).get(_DATE_TIME_ORIGINAL) or exif.get(_DATE_TIME)
        return datetime.strptime(str(text).strip("\x00 "), "%Y:%m:%d %H:%M:%S")
    except Exception:  # a damaged or unusual file must not stop the whole folder
        return None


def load_upright(path: Path, size: int) -> tuple[Image.Image, int]:
    """A smaller upright RGB copy, plus the long side of the original in pixels.

    Raises if the file cannot be opened.
    """
    with Image.open(path) as image:
        long_side = max(image.size)
        image.draft("RGB", (size, size))  # much faster for large JPEGs
        upright = ImageOps.exif_transpose(image)
        upright.thumbnail((size, size))
        return upright.convert("RGB"), long_side
