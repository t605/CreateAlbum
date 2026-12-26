"""CreateAlbum: start the application."""
import os
import sys


def log_when_there_is_no_console():
    """Under pythonw and in the .exe there is nowhere to print, so errors go to a log file."""
    if sys.stdout is not None and sys.stderr is not None:
        return
    from core.paths import data_dir

    log = open(data_dir() / "log.txt", "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stdout or log
    sys.stderr = sys.stderr or log


def leave_at_once(code: int):
    """Ends the process as soon as the window is closed.

    The ordinary shutdown of Python and Qt is skipped: nothing is left to save by then,
    and a program without a window must not stay in the Task Manager.
    """
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)


if __name__ == "__main__":
    log_when_there_is_no_console()
    if "--selftest" in sys.argv:   # used by the release build to check the finished program
        from core.selftest import main
        sys.exit(main())
    from ui.app import run
    run(sys.argv, leave=leave_at_once)
