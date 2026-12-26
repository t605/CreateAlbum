"""Checks that a finished build has everything inside: run as `CreateAlbum --selftest`.
A failure is written to selftest.txt in the program's data folder.

A packaged program can start fine and still miss a data file or a library, which
would only show when a user opens an iPhone photo. This uses every one of them.
"""
import sys
import tempfile
import traceback
from pathlib import Path

from core.paths import data_dir



def check():
    from PIL import Image, ImageCms, ImageDraw
    from PySide6.QtGui import QImageReader, QPdfWriter  # noqa: F401  (must be importable)

    from core import analyze, sample_heic
    from core.fix import apply_fix, plan_fix
    from core.pdf import originals_pdf
    from core.photos import load_upright

    assert not analyze._detector().empty(), "the face model is missing"
    ImageCms.createProfile("sRGB")
    with tempfile.TemporaryDirectory() as temp:
        picture = Image.new("RGB", (640, 480), (40, 90, 140))
        ImageDraw.Draw(picture).ellipse([100, 100, 400, 400], fill=(230, 200, 60))
        heic, jpg = Path(temp, "a.heic"), Path(temp, "b.jpg")
        heic.write_bytes(sample_heic.DATA)   # an iPhone format picture must open
        picture.save(jpg)
        opened, _ = load_upright(heic, 1280)
        red, green, blue = opened.getpixel((45, 34))
        assert opened.size == sample_heic.SIZE and red > 180 and blue < 110, "HEIC is not read correctly"
        for path in (heic, jpg):
            loaded, long_side = load_upright(path, 1280)
            analyze.measure(loaded, long_side)
            apply_fix(loaded, plan_fix(loaded))
        failed = originals_pdf([(heic, True, None), (jpg, False, None)], Path(temp, "c.pdf"))
        assert not failed, f"could not put into the PDF: {failed}"


def main() -> int:
    report = data_dir() / "selftest.txt"
    try:
        check()
    except Exception:
        report.write_text(traceback.format_exc(), encoding="utf-8")
        traceback.print_exc()
        return 1
    report.unlink(missing_ok=True)
    print("selftest ok")
    return 0
