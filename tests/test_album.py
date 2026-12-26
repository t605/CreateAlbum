"""Checks of the fixes, the page layout, the full-size PDF and saved albums."""
import tempfile
import unittest
from pathlib import Path

import pikepdf
from PIL import Image, ImageEnhance

from core import project
from core.fix import apply_fix, plan_fix
from core.layout import MARGIN, PAGE_HEIGHT, PAGE_WIDTH, Shot, pages_for
from core.pdf import originals_pdf
from tests.test_core import drawing, save


class FixTest(unittest.TestCase):
    def test_small_photo_is_enlarged_and_the_original_is_not_touched(self):
        picture = drawing(11).resize((800, 600))
        before = picture.tobytes()
        result = apply_fix(picture, plan_fix(picture))
        self.assertEqual(result.size, (1600, 1200))
        self.assertEqual(picture.tobytes(), before)

    def test_dark_photo_gets_brighter(self):
        picture = ImageEnhance.Brightness(drawing(12)).enhance(0.4)
        plan = plan_fix(picture)
        self.assertIn("fix_brighter", plan.steps())


class LayoutTest(unittest.TestCase):
    def test_every_photo_once_inside_the_page_without_cropping(self):
        shapes = [1.5, 0.75, 1.33, 1.0, 0.56, 1.78]
        shots = [Shot(i, shapes[i % len(shapes)], 3000) for i in range(23)]
        pages = pages_for(shots, right_to_left=True)
        self.assertEqual([p.key for page in pages for p in page], list(range(23)))
        for page in pages:
            self.assertLessEqual(len(page), 4)
            for place in page:
                self.assertAlmostEqual(place.width / place.height, shots[place.key].aspect, places=3)
                self.assertGreaterEqual(place.x, MARGIN - 0.01)
                self.assertGreaterEqual(place.y, MARGIN - 0.01)
                self.assertLessEqual(place.x + place.width, PAGE_WIDTH - MARGIN + 0.01)
                self.assertLessEqual(place.y + place.height, PAGE_HEIGHT - MARGIN + 0.01)


class PdfTest(unittest.TestCase):
    def test_one_page_per_photo_in_its_own_shape_byte_for_byte(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            save(drawing(13), folder / "wide.jpg", "2026:01:01 10:00:00")
            save(drawing(14).crop((0, 0, 900, 1200)), folder / "tall.jpg", "2026:01:02 10:00:00")
            photos = [folder / "wide.jpg", folder / "tall.jpg"]
            failed = originals_pdf([(p, False, None) for p in photos], folder / "out.pdf")
            self.assertEqual(failed, [])
            with pikepdf.open(folder / "out.pdf") as pdf:
                self.assertEqual(len(pdf.pages), 2)
                for page, photo in zip(pdf.pages, photos):
                    stored = next(iter(page.Resources.XObject.values()))
                    self.assertEqual(stored.read_raw_bytes(), photo.read_bytes())
                    width, height = float(page.mediabox[2]), float(page.mediabox[3])
                    with Image.open(photo) as image:
                        self.assertAlmostEqual(width / height, image.width / image.height, places=2)


class ProjectTest(unittest.TestCase):
    def test_saved_album_can_be_read_again(self):
        with tempfile.TemporaryDirectory() as temp:
            source, kept = Path(temp) / "usb", Path(temp) / "kept"
            (source / "second phone").mkdir(parents=True)
            kept.mkdir()
            save(drawing(15), source / "IMG.jpg", "2026:01:01 10:00:00")
            save(drawing(16), source / "second phone" / "IMG.jpg", "2026:01:02 10:00:00")
            photos = [source / "IMG.jpg", source / "second phone" / "IMG.jpg"]
            album = project.new_album_folder(kept)
            copies = project.copy_photos(photos, source, album)
            self.assertEqual([c.read_bytes() for c in copies], [p.read_bytes() for p in photos])
            project.write(album, {"title": "x", "photos": {"IMG.jpg": {"category": "keep"}}})
            folder, data = project.read(album / project.FILE_NAME)
            self.assertEqual((folder, data["title"]), (album / project.PHOTOS, "x"))
            self.assertEqual(project.album_folder_of(folder), album)
            (kept / "other.json").write_text("{}")
            with self.assertRaises(ValueError):
                project.read(kept / "other.json")


if __name__ == "__main__":
    unittest.main()
