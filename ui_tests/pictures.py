"""A folder of drawn pictures, one for every verdict the program can give. No real photos."""
import random
import shutil
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

from tests.test_core import drawing, save

# scene(106) as an iPhone format file, ready-made: the release build cannot write HEIC.
IPHONE_SAMPLE = Path(__file__).parent / "data" / "iphone.heic"

SUBFOLDER = "טלפון שני - второй телефон"   # Hebrew and Russian letters in a path


def scene(seed: int) -> Image.Image:
    """Large shapes, so that two seeds never look like one series to the program."""
    picture = drawing(seed)
    rnd = random.Random(seed * 7919)
    draw = ImageDraw.Draw(picture)
    for _ in range(14):
        x, y = rnd.randrange(1500), rnd.randrange(1100)
        shade = rnd.choice([40, 75, 190, 225])
        draw.ellipse([x, y, x + rnd.randrange(180, 520), y + rnd.randrange(180, 520)],
                     outline=(shade, shade, shade), width=40)
    return picture


def make_folder(folder: Path) -> Path:
    """Creates the pictures. EXPECTED below says where each one has to land."""
    second = folder / SUBFOLDER
    second.mkdir(parents=True)
    day = lambda n: f"2026:{n:02d}:01 10:00:00"
    save(scene(101), folder / "01_good.jpg", day(1))
    save(scene(102).crop((0, 0, 900, 1200)), folder / "02_tall.jpg", day(2))
    save(ImageEnhance.Brightness(scene(103)).enhance(0.45), folder / "03_darkish.jpg", day(3))
    save(scene(104), folder / "תמונה.jpg", day(4))
    save(scene(105), second / "фото.jpg", day(5))
    shutil.copyfile(IPHONE_SAMPLE, folder / "06_iphone.heic")
    save(scene(107).resize((400, 300)), folder / "07_small.jpg", day(7))
    save(scene(108).filter(ImageFilter.GaussianBlur(9)), folder / "08_blurred.jpg", day(8))
    save(ImageEnhance.Brightness(scene(109)).enhance(0.1), folder / "09_black.jpg", day(9))
    save(scene(101), folder / "10_copy.jpg", day(10))
    (folder / "11_broken.jpg").write_bytes(b"this is not a photo")
    (folder / "notes.txt").write_text("not a picture", encoding="utf-8")
    return folder


EXPECTED = {
    "01_good.jpg": ("keep", "good"),
    "02_tall.jpg": ("keep", "good"),
    "03_darkish.jpg": ("keep", "dark_fix"),
    "תמונה.jpg": ("keep", "good"),
    "фото.jpg": ("keep", "good"),
    "06_iphone.heic": ("keep", "good"),
    "07_small.jpg": ("maybe", "small"),
    "08_blurred.jpg": ("skip", "blurry"),
    "09_black.jpg": ("skip", "very_dark"),
    "10_copy.jpg": ("skip", "similar"),
    "11_broken.jpg": ("skip", "broken"),
}
