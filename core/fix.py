"""Gentle, classic photo corrections. Everything runs on this computer, on copies only.

Light, contrast, colour cast, noise, haze, enlarging and sharpening. These are
classic filters: nothing is invented, redrawn or retouched, on faces or elsewhere.
Enlarging and sharpening cannot bring back detail that shake or focus has lost.
"""
import math
from dataclasses import dataclass, replace

import cv2
import numpy as np
from PIL import Image

ENLARGE_BELOW = 2000     # long side in pixels; smaller photos are enlarged ...
MAX_ENLARGE = 2.0        # ... at most this much
DARK_MEAN, BRIGHT_MEAN = 105, 175
TARGET_DARK, TARGET_BRIGHT = 118, 160
NOISY = 5.0              # estimated noise from which it is smoothed
SOFT = 0.28              # blur score from which sharpening starts ...
VERY_SOFT = 0.36         # ... and from which it is at full strength
HAZY = 70                # middle "dark channel" from which the picture looks veiled
SHARPEN_RADIUS = 0.0008  # part of the long side, so screen and saved photo look alike
SHARPEN_SIZE = 3000      # larger photos are sharpened through a copy of this size, for speed


@dataclass
class FixPlan:
    gamma: float = 1.0                 # below 1 brightens, above 1 darkens
    black: float = 0.0                 # these two levels are stretched to 0 and 255
    white: float = 255.0
    gains: tuple = (1.0, 1.0, 1.0)     # red, green, blue: removes a colour cast
    denoise: float = 0.0
    scale: float = 1.0
    sharpen: float = 0.0
    clarity: float = 0.0               # local contrast, for haze and soft photos
    long_side: int = 0                 # of the photo these numbers were made for

    def steps(self) -> list[str]:
        """What will visibly change, for the screen."""
        names = []
        if self.gamma < 0.99:
            names.append("fix_brighter")
        if self.gamma > 1.01:
            names.append("fix_darker")
        if self.black > 0 or self.white < 255:
            names.append("fix_contrast")
        if max(abs(g - 1) for g in self.gains) > 0.01:
            names.append("fix_colour")
        if self.denoise:
            names.append("fix_denoise")
        if self.clarity:
            names.append("fix_clarity")
        if self.sharpen:
            names.append("fix_sharpen")
        if self.scale > 1:
            names.append("fix_enlarge")
        return names


def _noise(gray: np.ndarray) -> float:
    """Noise in the calmest parts of the picture (Immerkaer's estimate, per tile)."""
    kernel = np.array([[1, -2, 1], [-2, 4, -2], [1, -2, 1]], np.float32)
    response = np.abs(cv2.filter2D(gray.astype(np.float32), -1, kernel))
    tile = 64
    values = [response[y:y + tile, x:x + tile].mean()
              for y in range(0, gray.shape[0] - tile + 1, tile)
              for x in range(0, gray.shape[1] - tile + 1, tile)]
    if not values:
        return 0.0
    return float(np.percentile(values, 20)) * math.sqrt(math.pi / 2) / 6


def plan_fix(picture: Image.Image, blur: float | None = None) -> FixPlan:
    """`picture` is the upright RGB photo at its full size."""
    plan = FixPlan()
    small = picture.copy()
    small.thumbnail((800, 800))
    pixels = np.asarray(small, dtype=np.float32)
    gray = cv2.cvtColor(np.asarray(small), cv2.COLOR_RGB2GRAY).astype(np.float32)

    # Colour cast: judged only on the greyish mid tones, so a red cup or a wooden
    # table is not mistaken for bad lighting. Only part of the cast is removed.
    strength = pixels.max(axis=2)
    greyish = (strength - pixels.min(axis=2)) < 0.45 * strength
    neutral = pixels[greyish & (gray > 60) & (gray < 220)]
    if len(neutral) > 0.05 * gray.size:
        means = neutral.mean(axis=0)
        cast = means.mean() / np.maximum(means, 1)
        if np.abs(cast - 1).max() > 0.07:
            plan.gains = tuple(float(v) for v in np.clip(1 + (cast - 1) * 0.5, 0.92, 1.1))

    # Contrast: stretch only if the darkest or lightest tones are far from the ends.
    low, high = np.percentile(gray, (0.5, 99.5))
    if 30 < high - low < 205:
        plan.black = float(min(low, 30)) * 0.8
        plan.white = float(255 - min(255 - high, 45) * 0.8)

    # Light: move a dark or washed out average part of the way towards normal.
    mean = float(np.clip((gray.mean() - plan.black) * 255 / (plan.white - plan.black), 1, 254))
    target = TARGET_DARK if mean < DARK_MEAN else TARGET_BRIGHT if mean > BRIGHT_MEAN else None
    if target:
        plan.gamma = float(np.clip(math.log(target / 255) / math.log(mean / 255), 0.55, 1.35))

    # Noise is judged on real pixels, from the middle of the photo.
    width, height = picture.size
    side = min(1024, width, height)
    left, top = (width - side) // 2, (height - side) // 2
    noise = _noise(np.asarray(picture.crop((left, top, left + side, top + side)).convert("L")))
    if noise > NOISY:
        plan.denoise = float(min(noise, 8.0))

    long_side = plan.long_side = max(width, height)
    if long_side < ENLARGE_BELOW:
        plan.scale = min(MAX_ENLARGE, ENLARGE_BELOW / long_side)

    softness = 0.0 if blur is None else float(np.clip((blur - SOFT) / (VERY_SOFT - SOFT), 0, 1))
    if softness > 0 or plan.scale > 1:
        plan.sharpen = 0.4 + 0.4 * softness
    # A veil (window glare, haze) lifts even the darkest colour of most places,
    # and leaves nothing in the picture that is really dark.
    dark = cv2.erode(pixels.min(axis=2), np.ones((15, 15), np.uint8))
    haze = float(np.clip((np.median(dark) - HAZY) / 60, 0, 1) * np.clip((np.percentile(gray, 2) - 40) / 40, 0, 1))
    clarity = max(0.45 * haze, 0.25 * softness)
    plan.clarity = clarity if clarity > 0.05 else 0.0
    return plan


def _local_contrast(y: np.ndarray, amount: float, radius: float) -> np.ndarray:
    """Contrast within each area. Computed on a smoothed copy, so grain is not amplified."""
    smooth = cv2.GaussianBlur(y, (0, 0), radius)
    equalised = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(smooth)
    change = (equalised.astype(np.float32) - smooth.astype(np.float32)) * amount
    return np.clip(y.astype(np.float32) + change + 0.5, 0, 255).astype(np.uint8)


def _sharpened(y: np.ndarray, amount: float, radius: float) -> np.ndarray:
    """Takes back some of the softness (Richardson-Lucy), only along edges.

    Flat areas such as skin or a wall are left alone, so grain does not show, and
    no pixel may become much lighter or darker than its neighbours were: no halos.
    """
    observed = y.astype(np.float32) + 1
    estimate = observed.copy()
    for _ in range(8):
        again = cv2.GaussianBlur(estimate, (0, 0), radius)
        estimate *= cv2.GaussianBlur(observed / np.maximum(again, 1e-3), (0, 0), radius)
    estimate -= 1
    detail = estimate - cv2.GaussianBlur(estimate, (0, 0), radius)
    estimate += amount * np.sign(detail) * np.maximum(np.abs(detail) - 1.5, 0)

    size = max(3, int(radius * 2) | 1)
    neighbours = np.ones((size, size), np.uint8)
    low = cv2.erode(y, neighbours).astype(np.float32) - 6
    high = cv2.dilate(y, neighbours).astype(np.float32) + 6
    estimate = np.clip(estimate, low, high)

    smooth = cv2.GaussianBlur(y, (0, 0), max(1.0, radius)).astype(np.float32)
    slope = cv2.magnitude(cv2.Sobel(smooth, cv2.CV_32F, 1, 0), cv2.Sobel(smooth, cv2.CV_32F, 0, 1))
    edges = cv2.GaussianBlur(np.clip((slope - 10) / 40, 0, 1), (0, 0), radius * 2)
    strength = min(1.0, amount * 1.6) * edges
    result = y.astype(np.float32) * (1 - strength) + estimate * strength
    return np.clip(result + 0.5, 0, 255).astype(np.uint8)


def apply_fix(picture: Image.Image, plan: FixPlan) -> Image.Image:
    """Returns a corrected copy; `picture` itself is not changed."""
    pixels = np.asarray(picture.convert("RGB"))
    if plan.denoise:
        pixels = cv2.fastNlMeansDenoisingColored(pixels, None, plan.denoise * 0.8, plan.denoise * 0.8, 7, 15)

    levels = np.arange(256, dtype=np.float32)
    tables = []
    for gain in plan.gains:
        value = np.clip((levels * gain - plan.black) / (plan.white - plan.black), 0, 1)
        tables.append(np.clip(value ** plan.gamma * 255 + 0.5, 0, 255).astype(np.uint8))
    pixels = cv2.merge([cv2.LUT(pixels[:, :, i], tables[i]) for i in range(3)])

    if plan.scale > 1:
        pixels = cv2.resize(pixels, None, fx=plan.scale, fy=plan.scale, interpolation=cv2.INTER_LANCZOS4)
    if plan.sharpen or plan.clarity:
        # Only the light is filtered, never the colour, so edges get no coloured fringes.
        side = max(pixels.shape[:2])
        if plan.long_side:
            side = plan.long_side * plan.scale
        ycc = cv2.cvtColor(pixels, cv2.COLOR_RGB2YCrCb)
        y = ycc[:, :, 0].copy()
        if plan.clarity:
            y = _local_contrast(y, plan.clarity, max(0.8, side * SHARPEN_RADIUS))
        if plan.sharpen:
            shrink = min(1.0, SHARPEN_SIZE / max(y.shape))
            if shrink < 1:   # a soft photo has no one-pixel detail, so nothing is lost
                small = cv2.resize(y, None, fx=shrink, fy=shrink, interpolation=cv2.INTER_AREA)
                change = _sharpened(small, plan.sharpen, max(0.8, side * shrink * SHARPEN_RADIUS))
                change = cv2.resize(change.astype(np.float32) - small, (y.shape[1], y.shape[0]))
                y = np.clip(y + change + 0.5, 0, 255).astype(np.uint8)
            else:
                y = _sharpened(y, plan.sharpen, max(0.8, side * SHARPEN_RADIUS))
        ycc[:, :, 0] = y
        pixels = cv2.cvtColor(ycc, cv2.COLOR_YCrCb2RGB)
    return Image.fromarray(pixels)


def apply_reduced(picture: Image.Image, plan: FixPlan, size: int) -> tuple[Image.Image, Image.Image]:
    """Before and after at screen size. Faster than fixing the full photo and looks the same."""
    before = picture.copy()
    before.thumbnail((size, size))
    smaller = before.width / picture.width
    # Sharpening follows the size of the picture (long_side), so it shows here as strongly as when saved.
    light = replace(plan, scale=1.0, denoise=plan.denoise * smaller, long_side=max(before.size))
    return before, apply_fix(before, light)
