"""Writes CreateAlbum-Setup.deb (Linux Mint) with the standard library; works on Windows.

Usage: python installer/build_deb.py <output folder>
"""
import io
import sys
import tarfile
import time
import zipfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core.version import VERSION  # noqa: E402

CONTROL = f"""Package: createalbum
Version: {VERSION}
Section: graphics
Priority: optional
Architecture: all
Depends: python3 (>= 3.10), python3-venv, libxcb-cursor0, libxcb-icccm4, libxcb-keysyms1, libxcb-image0, libxcb-render-util0, libxcb-shape0, libxcb-xkb1, libxkbcommon-x11-0, zenity
Maintainer: Michael Yeruhimovich
Description: CreateAlbum - sorts family photos for an album
 Splits a folder of photos into keep, maybe and skip. Photos are only read.
 The Python libraries are downloaded on the first start. Built with Claude Code.
"""

START = """#!/bin/sh
exec bash /opt/createalbum/run.sh "$@"
"""

DESKTOP = """[Desktop Entry]
Type=Application
Name=CreateAlbum
Exec=createalbum
Icon=createalbum
Terminal=false
Categories=Graphics;Photography;
StartupWMClass=createalbum
"""


def tar_gz(files: list[tuple[str, bytes, int]]) -> bytes:
    """files: (path inside the archive, content, mode). Folders are added, all owned by root."""
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz", format=tarfile.GNU_FORMAT) as tar:
        def add(name, data, mode, kind=tarfile.REGTYPE):
            info = tarfile.TarInfo(name)
            info.type, info.mode, info.size, info.mtime = kind, mode, len(data), int(time.time())
            info.uname = info.gname = "root"
            tar.addfile(info, io.BytesIO(data))

        made = set()
        for path, data, mode in files:
            parts = path.split("/")[:-1]
            for depth in range(len(parts) + 1):
                folder = "/".join(["."] + parts[:depth]) + "/"
                if folder not in made:
                    made.add(folder)
                    add(folder, b"", 0o755, tarfile.DIRTYPE)
            add("./" + path, data, mode)
    return out.getvalue()


def ar(members: list[tuple[str, bytes]]) -> bytes:
    out = b"!<arch>\n"
    for name, data in members:
        header = f"{name:<16}{int(time.time()):<12}{0:<6}{0:<6}{'100644':<8}{len(data):<10}`\n"
        out += header.encode("ascii") + data + (b"\n" if len(data) % 2 else b"")
    return out


PROGRAM_FILES = ("run.sh", "main.py", "requirements.txt", "README.txt", "THIRD-PARTY-NOTICES.txt",
                 "licenses/LGPL-3.0.txt", "licenses/GPL-3.0.txt", "assets/logo.ico")


def build(dest: Path) -> Path:
    names = list(PROGRAM_FILES)
    names += sorted(f"{folder}/{p.name}" for folder in ("core", "ui") for p in (ROOT / folder).glob("*.py"))
    files = [(f"opt/createalbum/{name}", (ROOT / name).read_bytes(), 0o755 if name.endswith(".sh") else 0o644)
             for name in names]
    icon = io.BytesIO()
    with Image.open(ROOT / "assets" / "app.ico") as image:  # opens the largest size in the file
        image.convert("RGBA").resize((256, 256), Image.Resampling.LANCZOS).save(icon, "PNG")
    files += [
        ("usr/bin/createalbum", START.encode(), 0o755),
        ("usr/share/applications/createalbum.desktop", DESKTOP.encode(), 0o644),
        ("usr/share/icons/hicolor/256x256/apps/createalbum.png", icon.getvalue(), 0o644),
    ]
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dest / "CreateAlbum-Linux.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        for name in names:
            archive.writestr(name, (ROOT / name).read_bytes())
    target = dest / "CreateAlbum-Setup.deb"
    target.write_bytes(ar([
        ("debian-binary", b"2.0\n"),
        ("control.tar.gz", tar_gz([("control", CONTROL.encode(), 0o644)])),
        ("data.tar.gz", tar_gz(files)),
    ]))
    return target


if __name__ == "__main__":
    print(f"Linux installer built: {build(Path(sys.argv[1]))}  (version {VERSION})")
