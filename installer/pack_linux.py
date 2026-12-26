"""Packs files into <name>.tar.gz for Google Drive (scripts stay runnable).

Usage: python installer/pack_linux.py <output.tar.gz> <file or zip> ...
A .zip argument is unpacked into the archive.
"""
import io
import sys
import tarfile
import time
import zipfile
from pathlib import Path


def pack(target: Path, sources: list[Path]):
    top = target.name.removesuffix(".tar.gz")
    with tarfile.open(target, "w:gz") as tar:
        def add(name: str, data: bytes):
            info = tarfile.TarInfo(f"{top}/{name}")
            info.size, info.mtime = len(data), int(time.time())
            info.mode = 0o755 if name.endswith(".sh") else 0o644
            tar.addfile(info, io.BytesIO(data))

        for source in sources:
            if source.suffix == ".zip":
                with zipfile.ZipFile(source) as archive:
                    for item in archive.infolist():
                        if not item.is_dir():
                            add(item.filename, archive.read(item))
            else:
                add(source.name, source.read_bytes())


if __name__ == "__main__":
    pack(Path(sys.argv[1]), [Path(a) for a in sys.argv[2:]])
    print(f"Packed: {sys.argv[1]}")
