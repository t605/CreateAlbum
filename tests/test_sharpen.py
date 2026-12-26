"""Soft and hazy photos: the fixes must be visible, also in the preview, without halos or grain.

The pictures are drawn: a soft small photo, and a shaken one behind the glare of a window.
"""
import unittest

import cv2
import numpy as np
from PIL import Image, ImageDraw

from core.fix import apply_fix, apply_reduced, plan_fix

SOFT_BLUR = 0.37   # what the program measures on such pictures


def room(width: int, height: int) -> np.ndarray:
    """Stripes (detail), a plain wall (where grain would show) and a bright window."""
    picture = Image.new("RGB", (width, height), (140, 122, 104))
    draw = ImageDraw.Draw(picture)
    for x in range(width // 16, width // 2, 24):
        draw.rectangle([x, height // 2, x + 11, height - 40], fill=(45, 60, 110))
    draw.rectangle([width * 5 // 8, 40, width - 40, height // 2], fill=(245, 247, 250))
    return np.asarray(picture).astype(np.float32)


def noisy(pixels: np.ndarray, sigma: float) -> Image.Image:
    grain = np.random.default_rng(1).normal(0, sigma, pixels.shape)
    return Image.fromarray(np.clip(pixels + grain, 0, 255).astype(np.uint8))


def small_soft() -> Image.Image:
    return noisy(cv2.GaussianBlur(room(800, 600), (0, 0), 1.2), 1.5)


def hazy_shaken() -> Image.Image:
    kernel = np.eye(9, dtype=np.float32) / 9                       # a diagonal shake
    pixels = cv2.filter2D(room(1600, 1200), -1, kernel)
    return noisy(pixels * 0.6 + 235 * 0.4, 2.0)


def gray(picture: Image.Image) -> np.ndarray:
    return np.asarray(picture.convert("L"), dtype=np.float32)


def edge_strength(picture: Image.Image) -> float:
    """How steep the steepest edges are, over the stripes."""
    g = gray(picture)
    h, w = g.shape
    part = g[h * 6 // 10:h * 8 // 10, w // 16:w // 2]
    return float(np.percentile(np.abs(np.diff(part, axis=1)), 97))


def wall_grain(picture: Image.Image) -> float:
    g = gray(picture)
    h, w = g.shape
    part = g[h // 8:h // 3, w // 16:w // 2]
    return float((part - cv2.GaussianBlur(part, (0, 0), 3)).std())


class SoftPhotoTest(unittest.TestCase):
    def check(self, picture: Image.Image, at_least: float):
        plan = plan_fix(picture, SOFT_BLUR)
        self.assertIn("fix_sharpen", plan.steps())
        before, after = apply_reduced(picture, plan, 1400)      # exactly what the preview shows
        self.assertGreater(edge_strength(after), edge_strength(before) * at_least)
        self.assertLess(wall_grain(after), wall_grain(before) * 1.6 + 0.3)
        return before, after, plan

    def test_small_soft_photo_is_visibly_sharper_in_the_preview(self):
        self.check(small_soft(), 1.35)

    def test_hazy_shaken_photo_gets_contrast_and_sharper_edges(self):
        before, after, plan = self.check(hazy_shaken(), 1.35)
        self.assertIn("fix_clarity", plan.steps())
        spread = lambda p: float(np.percentile(gray(p), 95) - np.percentile(gray(p), 5))
        self.assertGreater(spread(after), spread(before) * 1.1)

    def test_preview_shows_about_the_same_sharpness_as_the_saved_photo(self):
        picture = hazy_shaken().resize((3200, 2400), Image.Resampling.BICUBIC)
        plan = plan_fix(picture, SOFT_BLUR)
        _, preview = apply_reduced(picture, plan, 1400)
        saved = apply_fix(picture, plan).resize(preview.size, Image.Resampling.LANCZOS)
        ratio = edge_strength(preview) / edge_strength(saved)
        self.assertTrue(0.7 < ratio < 1.4, ratio)

    def test_no_bright_or_dark_rims_around_edges(self):
        soft = cv2.GaussianBlur(np.tile(np.repeat([80.0, 180.0], 1000), (1500, 1)).astype(np.float32), (0, 0), 1.5)
        picture = Image.fromarray(soft.astype(np.uint8)).convert("RGB")
        plan = plan_fix(picture, SOFT_BLUR)
        plan.black, plan.white, plan.gamma, plan.clarity, plan.gains = 0.0, 255.0, 1.0, 0.0, (1.0, 1.0, 1.0)
        line = gray(apply_fix(picture, plan))[750]
        self.assertGreaterEqual(line.min(), 80 - 7)
        self.assertLessEqual(line.max(), 180 + 7)

    def test_a_large_photo_gets_the_same_care(self):
        soft = cv2.GaussianBlur(np.tile(np.repeat([80.0, 180.0], 1000), (3000, 3)).astype(np.float32), (0, 0), 3)
        picture = Image.fromarray(soft.astype(np.uint8)).convert("RGB")     # 6000 x 3000
        plan = plan_fix(picture, SOFT_BLUR)
        plan.black, plan.white, plan.gamma, plan.clarity, plan.gains = 0.0, 255.0, 1.0, 0.0, (1.0, 1.0, 1.0)
        line = gray(apply_fix(picture, plan))[1500]
        self.assertGreaterEqual(line.min(), 80 - 8)
        self.assertLessEqual(line.max(), 180 + 8)
        steepest = lambda values: float(np.abs(np.diff(values)).max())
        self.assertGreater(steepest(line), steepest(gray(picture)[1500]) * 1.2)

    def test_sharp_photo_is_not_sharpened(self):
        picture = noisy(room(2400, 1800), 1.0)
        plan = plan_fix(picture, 0.22)
        self.assertEqual(plan.sharpen, 0)


if __name__ == "__main__":
    unittest.main()
