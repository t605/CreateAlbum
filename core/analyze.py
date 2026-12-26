"""Measurements of one photo: sharpness, light, faces, fingerprint. No window code.

Faces are only located, to check that they are sharp. Nothing about them is
stored or recognised, and no photo is changed.
"""
import threading
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

cv2.setNumThreads(1)  # the window already analyses several photos in parallel

_TILE = 128
_FACE_SEARCH_SIZE = 800
_local = threading.local()


@dataclass
class Metrics:
    long_side: int            # pixels of the original file
    aspect: float             # width / height, the way the photo is shown
    blur: float | None        # 0 sharp .. 1 blurry, in the sharpest part of the frame
    face_blur: float | None   # the same for the sharpest large face, if one was found
    brightness: float         # average light, 0 black .. 255 white
    highlights: float         # light level of the brightest 5 percent
    white_share: float        # part of the frame that is pure white
    fingerprint: int          # similar pictures get similar numbers


def measure(picture: Image.Image, long_side: int) -> Metrics:
    """`picture` is an upright RGB copy, at most about 1280 pixels on a side."""
    gray = np.asarray(picture.convert("L"), dtype=np.uint8)
    return Metrics(
        long_side=long_side,
        aspect=picture.width / picture.height,
        blur=_frame_blur(gray),
        face_blur=_face_blur(gray),
        brightness=float(gray.mean()),
        highlights=float(np.percentile(gray, 95)),
        white_share=float((gray >= 250).mean()),
        fingerprint=_fingerprint(gray),
    )


def _edge_maps(gray: np.ndarray):
    """Perceptual blur measure (Crete et al.): blurring a sharp picture changes it
    a lot, blurring an already blurry picture changes it very little."""
    values = gray.astype(np.float32)
    maps = []
    for axis, kernel in ((1, (9, 1)), (0, (1, 9))):
        before = np.abs(np.diff(values, axis=axis))
        after = np.abs(np.diff(cv2.blur(values, kernel), axis=axis))
        maps.append((before, np.maximum(0, before - after)))
    return maps


def _blur_of(maps, rows: slice, cols: slice) -> float:
    scores = []
    for before, lost in maps:
        total = float(before[rows, cols].sum())
        if total > 0:
            scores.append((total - float(lost[rows, cols].sum())) / total)
    return max(scores) if scores else 1.0


def _frame_blur(gray: np.ndarray) -> float | None:
    """Judge by the sharpest parts, so a soft background does not count against a photo."""
    maps = _edge_maps(gray)
    tile = min(_TILE, max(32, min(gray.shape) // 4))
    scores = []
    for top in range(0, gray.shape[0] - tile + 1, tile):
        for left in range(0, gray.shape[1] - tile + 1, tile):
            if gray[top:top + tile, left:left + tile].std() < 12:
                continue  # plain wall or sky: nothing to judge
            scores.append(_blur_of(maps, slice(top, top + tile), slice(left, left + tile)))
    if len(scores) < 3:
        return None
    return float(np.percentile(scores, 15))


def _detector():
    if not hasattr(_local, "faces"):
        _local.faces = cv2.CascadeClassifier()
        try:  # read through Python: OpenCV cannot open paths with non-English letters
            text = Path(cv2.data.haarcascades, "haarcascade_frontalface_default.xml").read_text(encoding="utf-8")
            stored = cv2.FileStorage(text, cv2.FILE_STORAGE_READ | cv2.FILE_STORAGE_MEMORY)
            _local.faces.read(stored.getFirstTopLevelNode())
        except (OSError, cv2.error):
            pass
    return _local.faces


def _face_blur(gray: np.ndarray) -> float | None:
    detector = _detector()
    if detector.empty():
        return None
    scale = min(1.0, _FACE_SEARCH_SIZE / max(gray.shape))
    small = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    found = detector.detectMultiScale(small, scaleFactor=1.1, minNeighbors=7, minSize=(48, 48))
    scores = []
    for x, y, w, h in found:
        left, top, right, bottom = (int(value / scale) for value in (x, y, x + w, y + h))
        face = gray[top:bottom, left:right]
        scores.append(_blur_of(_edge_maps(face), slice(None), slice(None)))
    return min(scores) if scores else None


def _fingerprint(gray: np.ndarray) -> int:
    """Difference hash: 64 bits saying where the picture gets lighter from left to right."""
    small = cv2.resize(gray, (9, 8), interpolation=cv2.INTER_AREA).astype(np.int16)
    bits = (small[:, 1:] > small[:, :-1]).flatten()
    return int("".join("1" if bit else "0" for bit in bits), 2)
