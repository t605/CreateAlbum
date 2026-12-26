"""Where each photo goes on an A4 landscape page. No window code.

Photos are never cropped: they are only scaled, so nobody's head is cut off.
All sizes are in millimetres.
"""
from dataclasses import dataclass
from datetime import datetime

PAGE_WIDTH, PAGE_HEIGHT = 297.0, 210.0
MARGIN, GAP = 10.0, 5.0
TITLE_HEIGHT = 30.0

# How the photos of one page may be split into rows (or, turned, into columns).
SPLITS = {1: [(1,)], 2: [(2,), (1, 1)], 3: [(3,), (1, 2), (2, 1)], 4: [(2, 2), (1, 3), (3, 1), (4,)]}
SIZE_PENALTY = {1: 0.25, 2: 0.0, 3: 0.0, 4: 0.1}   # keeps a mix of page types
SAME_AS_BEFORE = 0.15
LOW_DPI = 150


@dataclass
class Shot:
    key: int                 # which photo this is, for the caller
    aspect: float            # width / height
    pixels_wide: int         # of the original
    taken: datetime | None = None


@dataclass
class Placed:
    key: int
    x: float
    y: float
    width: float
    height: float


def _rows(aspects, split, width, height):
    """Rows of equal height that fill the width, shrunk if they get too tall."""
    groups, start = [], 0
    for count in split:
        groups.append(aspects[start:start + count])
        start += count
    heights = [(width - GAP * (len(g) - 1)) / sum(g) for g in groups]
    room = height - GAP * (len(groups) - 1)
    shrink = min(1.0, room / sum(heights))
    heights = [h * shrink for h in heights]
    top = (height - sum(heights) - GAP * (len(groups) - 1)) / 2
    rects = []
    for group, row_height in zip(groups, heights):
        row_width = sum(a * row_height for a in group) + GAP * (len(group) - 1)
        left = (width - row_width) / 2
        for aspect in group:
            rects.append((left, top, aspect * row_height, row_height))
            left += aspect * row_height + GAP
        top += row_height + GAP
    return rects


def arrange(aspects: list[float], width: float, height: float) -> list[tuple]:
    """The arrangement of 1 to 4 photos that covers the most of the area."""
    options = []
    for split in SPLITS[len(aspects)]:
        options.append(_rows(aspects, split, width, height))
        turned = _rows([1 / a for a in aspects], split, height, width)
        options.append([(y, x, h, w) for x, y, w, h in turned])
    return max(options, key=lambda rects: sum(r[2] * r[3] for r in rects))


def _place(shots: list[Shot], right_to_left: bool) -> list[Placed]:
    width, height = PAGE_WIDTH - 2 * MARGIN, PAGE_HEIGHT - 2 * MARGIN
    placed = []
    for shot, (x, y, w, h) in zip(shots, arrange([s.aspect for s in shots], width, height)):
        if right_to_left:
            x = width - x - w
        placed.append(Placed(shot.key, MARGIN + x, MARGIN + y, w, h))
    return placed


def _value(shots: list[Shot]) -> float:
    placed = _place(shots, False)
    area = (PAGE_WIDTH - 2 * MARGIN) * (PAGE_HEIGHT - 2 * MARGIN)
    fill = sum(p.width * p.height for p in placed) / area
    dpi = [s.pixels_wide / (p.width / 25.4) for s, p in zip(shots, placed)]
    blurry_print = sum(max(0.0, LOW_DPI - d) / LOW_DPI for d in dpi) / len(dpi)
    dates = [s.taken for s in shots if s.taken]
    far_apart = 0.1 if dates and (max(dates) - min(dates)).days > 7 else 0.0
    return len(shots) * (fill - SIZE_PENALTY[len(shots)] - blurry_print - far_apart)


def paginate(shots: list[Shot]) -> list[list[Shot]]:
    """Splits the photos, in their order, into pages of 1 to 4."""
    count = len(shots)
    best = [[(0.0, 0)] * 5 for _ in range(count + 1)]   # [start][previous size] -> (value, size)
    for start in range(count - 1, -1, -1):
        sizes = range(1, min(4, count - start) + 1)
        values = {size: _value(shots[start:start + size]) for size in sizes}
        for previous in range(5):
            best[start][previous] = max(
                (values[size] - (SAME_AS_BEFORE if size == previous else 0) + best[start + size][size][0], size)
                for size in sizes)
    pages, start, previous = [], 0, 0
    while start < count:
        size = best[start][previous][1]
        pages.append(shots[start:start + size])
        start, previous = start + size, size
    return pages


def pages_for(shots: list[Shot], right_to_left: bool) -> list[list[Placed]]:
    return [_place(group, right_to_left) for group in paginate(shots)]


def cover_for(shot: Shot) -> Placed:
    """One large photo with room for the title under it."""
    width, height = PAGE_WIDTH - 2 * MARGIN, PAGE_HEIGHT - 2 * MARGIN - TITLE_HEIGHT
    (x, y, w, h), = arrange([shot.aspect], width, height)
    return Placed(shot.key, MARGIN + x, MARGIN + y, w, h)
