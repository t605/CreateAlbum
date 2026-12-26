"""An album kept on the computer: a folder with copies of the photos and an album.json.

The program can open it again and change it, even after the USB stick is gone.
"""
import json
import os
import shutil
from datetime import date
from pathlib import Path

FILE_NAME = "album.json"
PHOTOS = "photos"
COVER = "cover"      # a cover photo taken from another folder


def new_album_folder(destination: Path) -> Path:
    number = 1
    while True:
        suffix = "" if number == 1 else f"-{number}"
        folder = Path(destination) / f"album-{date.today():%Y-%m-%d}{suffix}"
        try:
            folder.mkdir()
            return folder
        except FileExistsError:
            number += 1


def album_folder_of(photo_folder: Path) -> Path | None:
    """The album folder, if `photo_folder` is the photos folder of a saved album."""
    folder = Path(photo_folder)
    if folder.name == PHOTOS and (folder.parent / FILE_NAME).is_file():
        return folder.parent
    return None


def saved_album_at(folder: Path) -> Path | None:
    """The album folder, if `folder` is a saved album or the photos folder inside one."""
    folder = Path(folder)
    if (folder / FILE_NAME).is_file() and (folder / PHOTOS).is_dir():
        return folder
    return album_folder_of(folder)


def copy_photos(paths: list[Path], source: Path, album: Path, progress=None) -> list[Path]:
    """Copies the photos into the album, keeping subfolders. Returns the new paths."""
    copies = []
    for number, path in enumerate(paths, start=1):
        target = album / PHOTOS / path.relative_to(source)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        copies.append(target)
        if progress:
            progress(number)
    return copies


def keep_cover(source: Path, album: Path) -> tuple[str, Path]:
    """Copies a cover photo from outside the album into it. Returns its name in the album and its path."""
    folder = album / COVER
    folder.mkdir(exist_ok=True)
    target = folder / source.name
    number = 1
    while target.exists() and target.resolve() != source.resolve():
        number += 1
        target = folder / f"{source.stem}-{number}{source.suffix}"
    if not target.exists():
        shutil.copy2(source, target)
    return target.relative_to(album).as_posix(), target


def cover_file(album: Path, name) -> Path | None:
    """The kept cover photo. None if it is gone, or the name points outside the album."""
    if not isinstance(name, str):
        return None
    path = Path(album) / name
    if path.parent != Path(album) / COVER or not path.is_file():
        return None
    return path


def write(album: Path, data: dict):
    temporary = album / f"{FILE_NAME}.part"
    temporary.write_text(json.dumps({"version": 1, **data}, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(temporary, album / FILE_NAME)


def read(file: Path) -> tuple[Path, dict]:
    """Returns the folder with the album's photos and the saved choices. ValueError if it is not an album."""
    try:
        data = json.loads(Path(file).read_text(encoding="utf-8"))
        if data["version"] != 1 or not isinstance(data["photos"], dict):
            raise ValueError("unknown album file")
    except (OSError, KeyError, TypeError, json.JSONDecodeError) as error:
        raise ValueError(str(error)) from error
    photos = Path(file).parent / PHOTOS
    if not photos.is_dir():
        raise ValueError("the photos folder is missing")
    return photos, data
