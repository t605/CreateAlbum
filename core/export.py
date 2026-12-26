"""Saves the chosen photos into a new folder. Originals are never moved or overwritten."""
import io
import shutil
from pathlib import Path

from PIL import Image, ImageOps

from core.fix import apply_fix, plan_fix

FOLDER_NAME = "album-selected"
AS_JPEG = {".heic", ".heif"}   # print services often refuse these


def new_folder(destination: Path) -> Path:
    """A folder that did not exist before, so nothing already there can be replaced."""
    number = 1
    while True:
        folder = Path(destination) / (FOLDER_NAME if number == 1 else f"{FOLDER_NAME}-{number}")
        try:
            folder.mkdir()
            return folder
        except FileExistsError:
            number += 1


def save_fixed(path: Path, target: Path, blur: float | None = None) -> bool:
    """Writes an improved JPEG copy. False if there was nothing to improve."""
    with Image.open(path) as image:
        profile = image.info.get("icc_profile")  # keeps iPhone colours right
        upright = ImageOps.exif_transpose(image)
        exif = upright.getexif()                 # keeps the shooting date
        picture = upright.convert("RGB")
    plan = plan_fix(picture, blur)
    if not plan.steps() and path.suffix.lower() not in AS_JPEG:
        return False
    encoded = io.BytesIO()   # written in one step, so that a full disk is reported as a full disk
    apply_fix(picture, plan).save(
        encoded, "JPEG", quality=95, subsampling=0, exif=exif.tobytes(), icc_profile=profile)
    Path(target).write_bytes(encoded.getbuffer())
    return True


def export(items: list[tuple], destination: Path, progress=None) -> tuple[Path, list[str], list[str]]:
    """`items` are (photo, improve it or not, blur score).

    Returns the new folder, the names that could not be saved, and the names that
    were saved without improvements because improving failed. The number in front
    keeps the date order, and separates two phones that both have an IMG_0001.jpg.
    """
    folder = new_folder(destination)
    failed, unfixed = [], []
    for number, (path, improve, blur) in enumerate(items, start=1):
        try:
            done = False
            if improve:
                try:
                    done = save_fixed(path, folder / f"{number:03d}_{path.stem}.jpg", blur)
                except Exception:  # too large for memory, unusual file
                    (folder / f"{number:03d}_{path.stem}.jpg").unlink(missing_ok=True)
                    unfixed.append(path.name)
            if not done:
                shutil.copy2(path, folder / f"{number:03d}_{path.name}")
        except OSError:
            failed.append(path.name)
        if progress:
            progress(number)
    return folder, failed, unfixed
