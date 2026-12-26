"""Checks of the selection logic on drawn pictures. No real photos are needed."""
import hashlib
import random
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

from core.analyze import measure
from core.export import export
from core.photos import find_photos, load_upright
from core.select import KEEP, SKIP, select


def drawing(seed: int) -> Image.Image:
    """Many hard-edged shapes: a stand-in for a sharp, well lit photo."""
    rnd = random.Random(seed)
    picture = Image.new("RGB", (1600, 1200), (130, 130, 130))
    draw = ImageDraw.Draw(picture)
    for _ in range(900):
        x, y = rnd.randrange(1600), rnd.randrange(1200)
        colour = tuple(rnd.randrange(30, 230) for _ in range(3))
        draw.rectangle([x, y, x + rnd.randrange(10, 120), y + rnd.randrange(10, 120)], fill=colour)
    return picture


def save(picture: Image.Image, path: Path, date: str):
    exif = Image.Exif()
    exif[306] = date
    picture.save(path, quality=92, exif=exif.tobytes())


class SelectionTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)

    def verdicts(self):
        photos = find_photos(self.folder)
        metrics, opened = [], []
        for photo in photos:
            try:
                picture, long_side = load_upright(photo.path, 1280)
            except Exception:
                metrics.append(None)
                opened.append(False)
                continue
            metrics.append(measure(picture, long_side))
            opened.append(True)
        return {p.path.name: v for p, v in zip(photos, select(photos, metrics, opened))}

    def test_sharp_is_kept_and_blurred_is_skipped(self):
        save(drawing(1), self.folder / "sharp.jpg", "2026:01:01 10:00:00")
        save(drawing(2).filter(ImageFilter.GaussianBlur(8)), self.folder / "soft.jpg", "2026:02:01 10:00:00")
        result = self.verdicts()
        self.assertEqual(result["sharp.jpg"].category, KEEP)
        self.assertEqual((result["soft.jpg"].category, result["soft.jpg"].reason), (SKIP, "blurry"))

    def test_very_dark_is_skipped(self):
        save(ImageEnhance.Brightness(drawing(3)).enhance(0.1), self.folder / "dark.jpg", "2026:01:01 10:00:00")
        self.assertEqual(self.verdicts()["dark.jpg"].reason, "very_dark")

    def test_only_one_of_two_copies_is_kept(self):
        save(drawing(4), self.folder / "first.jpg", "2026:01:01 10:00:00")
        save(drawing(4), self.folder / "second.jpg", "2026:03:01 10:00:00")
        result = self.verdicts()
        self.assertEqual(sorted(v.category for v in result.values()), [KEEP, SKIP])
        self.assertIn("similar", [v.reason for v in result.values()])

    def test_damaged_file_does_not_stop_the_folder(self):
        (self.folder / "broken.jpg").write_bytes(b"not a photo")
        save(drawing(5), self.folder / "fine.jpg", "2026:01:01 10:00:00")
        result = self.verdicts()
        self.assertEqual(result["broken.jpg"].reason, "broken")
        self.assertEqual(result["fine.jpg"].category, KEEP)


class FilesTest(unittest.TestCase):
    def test_order_by_date_and_export_leaves_originals(self):
        with tempfile.TemporaryDirectory() as temp:
            source, target = Path(temp) / "source", Path(temp) / "target"
            source.mkdir()
            target.mkdir()
            save(drawing(6), source / "a_later.jpg", "2026:05:01 10:00:00")
            save(drawing(7), source / "b_earlier.jpg", "2026:01:01 10:00:00")
            (source / "._hidden.jpg").write_bytes(b"x")
            paths = [photo.path for photo in find_photos(source)]
            self.assertEqual([p.name for p in paths], ["b_earlier.jpg", "a_later.jpg"])
            before = [hashlib.md5(p.read_bytes()).hexdigest() for p in paths]
            items = [(p, False, None) for p in paths]
            first, failed, unfixed = export(items, target)
            second, _, _ = export(items, target)
            self.assertEqual(failed + unfixed, [])
            self.assertNotEqual(first, second)
            self.assertEqual(sorted(p.name for p in first.iterdir()), ["001_b_earlier.jpg", "002_a_later.jpg"])
            self.assertEqual(before, [hashlib.md5(p.read_bytes()).hexdigest() for p in paths])


if __name__ == "__main__":
    unittest.main()
