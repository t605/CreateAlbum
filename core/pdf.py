"""One PDF with every chosen photo at full size: one page per photo, in the photo's own shape.

A photo that needs no fixing goes into the PDF byte for byte, without recompression.
"""
import io
import os
import tempfile
from pathlib import Path

import img2pdf
from PIL import Image, ImageOps

from core.export import save_fixed
from core.files import is_whole_pdf, no_room

PAGE_DPI = 150   # only sets the nominal page size, every pixel is kept


def _as_jpeg(path: Path, target: Path):
    with Image.open(path) as image:
        profile = image.info.get("icc_profile")
        upright = ImageOps.exif_transpose(image)
        if upright.mode in ("RGBA", "LA", "PA") or "transparency" in upright.info:
            upright = upright.convert("RGBA")
            white = Image.new("RGB", upright.size, "white")
            white.paste(upright, mask=upright.getchannel("A"))
            upright, profile = white, None
        encoded = io.BytesIO()
        upright.convert("RGB").save(encoded, "JPEG", quality=95, subsampling=0, icc_profile=profile)
        target.write_bytes(encoded.getbuffer())


def _page_file(path: Path, improve: bool, blur: float | None, spare: Path) -> Path:
    """The file that becomes the page: the original itself whenever that is possible."""
    if improve and save_fixed(path, spare, blur):
        return spare
    with Image.open(path) as image:
        if (image.format in ("JPEG", "PNG") and image.mode in ("RGB", "L")
                and "transparency" not in image.info and image.getexif().get(274, 1) in (1, 3, 6, 8)):
            image.load()   # a damaged file must fail here, not spoil the whole PDF
            return path
    _as_jpeg(path, spare)
    return spare


def originals_pdf(items: list, target: Path, progress=None) -> list[str]:
    """`items` are (photo, improve it or not, blur score). Returns the names that were left out."""
    failed = []
    part = Path(f"{target}.part")
    with tempfile.TemporaryDirectory() as temp:
        pages = []
        for number, (path, improve, blur) in enumerate(items, start=1):
            try:
                pages.append(str(_page_file(path, improve, blur, Path(temp) / f"{number:04d}.jpg")))
            except Exception as error:
                if no_room(error):   # not the photo's fault: stop, or it would silently be missing
                    raise
                failed.append(path.name)
            if progress:
                progress(number)
        if not pages:
            raise OSError("no readable photos")
        try:
            with open(part, "wb") as stream:
                img2pdf.convert(pages, outputstream=stream, rotation=img2pdf.Rotation.ifvalid,
                                layout_fun=img2pdf.get_fixed_dpi_layout_fun((PAGE_DPI, PAGE_DPI)))
            if not is_whole_pdf(part):
                raise OSError(f"{target} could not be written completely")
            os.replace(part, target)
        finally:
            part.unlink(missing_ok=True)
    return failed
