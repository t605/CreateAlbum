"""Fails unless the installed HEIC library can read and cannot write, and no x265 file is inside.

Usage: python ci/check_heif.py <the wheel, or the PyInstaller work folder>
"""
import sys
import zipfile
from pathlib import Path

import pillow_heif


def names(target: Path) -> list[str]:
    if target.is_file():                                  # a wheel
        return zipfile.ZipFile(target).namelist()
    return "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in target.rglob("*.toc")).splitlines()


def main() -> int:
    info = pillow_heif.libheif_info()
    print(info)
    listed = names(Path(sys.argv[1]))
    with_dll = [n for n in listed if "de265" in n.lower()]
    banned = [n for n in listed if "x265" in n.lower() or "x264" in n.lower()]
    if info.get("HEIF"):
        print("FAIL: an HEVC encoder is present:", info["HEIF"])
        return 1
    if banned:
        print("FAIL:", *banned[:10], sep="\n")
        return 1
    if not with_dll:
        print("FAIL: the reading library (libde265) is not listed, so this check proves nothing")
        return 1
    print(f"ok: read only, no x265 among {len(listed)} entries")
    return 0


if __name__ == "__main__":
    sys.exit(main())
