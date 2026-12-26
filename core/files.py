"""Telling a full disk from a broken photo, and a whole PDF from half of one."""
import errno
from pathlib import Path

_NO_ROOM = {errno.ENOSPC, errno.EFBIG, getattr(errno, "EDQUOT", errno.ENOSPC)}


def no_room(error: BaseException) -> bool:
    """True if writing failed because there is no space, not because a photo is bad."""
    return isinstance(error, OSError) and error.errno in _NO_ROOM


def is_whole_pdf(path: Path) -> bool:
    """A finished PDF ends with its end mark; one that was cut off does not."""
    try:
        with open(path, "rb") as stream:
            stream.seek(0, 2)
            stream.seek(max(0, stream.tell() - 64))
            return b"%%EOF" in stream.read()
    except OSError:
        return False
