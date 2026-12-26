"""Where the program keeps its own data: %LOCALAPPDATA%\\CreateAlbum on Windows."""
import os
from pathlib import Path


def data_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"
    folder = Path(base) / "CreateAlbum"
    folder.mkdir(parents=True, exist_ok=True)
    return folder
