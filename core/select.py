"""Decides what goes into the album: keep, maybe or skip, always with a reason.

The limits below were set on sample pictures. Adjust them after trying real family photos.
"""
from dataclasses import dataclass

from core.analyze import Metrics
from core.photos import Photo

KEEP, MAYBE, SKIP = "keep", "maybe", "skip"

BLURRY = 0.68             # from here on a photo is skipped as blurry
MAYBE_BLURRY = 0.55
FACE_BLURRY = 0.65
VERY_DARK = 40            # average light, 0..255
DARK = 70
BRIGHT = 200
VERY_BRIGHT = 230
SMALL = 1000              # long side in pixels: kept, and enlarged when saved
TINY = 500                # too small even for enlarging

SAME_PICTURE = 4          # fingerprint bits that may differ, taken at any time
SAME_SERIES = 12          # ... when the two were taken close together
SERIES_SECONDS = 5 * 60


@dataclass
class Verdict:
    category: str
    reason: str
    similar_to: str | None = None  # name of the better photo of the same series


def judge(metrics: Metrics) -> Verdict:
    """One photo on its own."""
    blur = metrics.blur
    if metrics.brightness < VERY_DARK and metrics.highlights < 130:
        return Verdict(SKIP, "very_dark")
    if metrics.brightness > VERY_BRIGHT or metrics.white_share > 0.6:
        return Verdict(SKIP, "very_bright")
    if blur is not None and blur >= BLURRY:
        return Verdict(SKIP, "blurry")
    if blur is not None and blur >= MAYBE_BLURRY:
        return Verdict(MAYBE, "maybe_blurry")
    # Face search can be wrong, so it only ever raises a question, it never skips.
    if metrics.face_blur is not None and metrics.face_blur >= FACE_BLURRY:
        return Verdict(MAYBE, "face_blurry")
    if metrics.brightness > BRIGHT or metrics.white_share > 0.25:
        return Verdict(MAYBE, "bright")
    if metrics.long_side < TINY:
        return Verdict(MAYBE, "small")
    # What the fixes can improve is kept.
    if metrics.brightness < DARK:
        return Verdict(KEEP, "dark_fix")
    if metrics.long_side < SMALL:
        return Verdict(KEEP, "small_fix")
    return Verdict(KEEP, "good")


def _similar(a: tuple[Photo, Metrics], b: tuple[Photo, Metrics]) -> bool:
    distance = bin(a[1].fingerprint ^ b[1].fingerprint).count("1")
    if distance <= SAME_PICTURE:
        return True
    if distance > SAME_SERIES or not (a[0].taken and b[0].taken):
        return False
    return abs((a[0].taken - b[0].taken).total_seconds()) <= SERIES_SECONDS


def select(photos: list[Photo], metrics: list[Metrics | None], opened: list[bool]) -> list[Verdict]:
    """Verdicts for the whole folder; only the best photo of each series stays."""
    verdicts = []
    for measured, readable in zip(metrics, opened):
        if not readable:
            verdicts.append(Verdict(SKIP, "broken"))
        elif measured is None:
            verdicts.append(Verdict(MAYBE, "unchecked"))
        else:
            verdicts.append(judge(measured))

    series: list[list[int]] = []
    for row, measured in enumerate(metrics):
        if measured is None:
            continue
        for group in series:
            if any(_similar((photos[row], measured), (photos[other], metrics[other])) for other in group):
                group.append(row)
                break
        else:
            series.append([row])

    rank = {KEEP: 0, MAYBE: 1, SKIP: 2}
    for group in series:
        best = min(group, key=lambda row: (rank[verdicts[row].category],
                                           metrics[row].long_side < 2000,
                                           metrics[row].blur or 0))
        if verdicts[best].category == SKIP:
            continue
        for row in group:
            if row != best and verdicts[row].category != SKIP:
                verdicts[row] = Verdict(SKIP, "similar", photos[best].path.name)
    return verdicts
