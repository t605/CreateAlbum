"""The program as a real process: after its window is closed nothing may stay running.

Each case starts the program the way main.py does, does something, closes the main
window and waits for the process to end by itself.
"""
import subprocess
import sys
from pathlib import Path

import pytest

from ui_tests.pictures import make_folder

ROOT = Path(__file__).resolve().parent.parent

DRIVER = '''
import sys, threading
from pathlib import Path
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
import main as entry
from ui import app as program
from ui.album import AlbumWindow
from ui.cover_picker import CoverPicker
from ui.preview import Preview

case, folder = sys.argv[1], Path(sys.argv[2])

Real = program.MainWindow

def window():
    return next(w for w in QApplication.topLevelWidgets() if isinstance(w, Real))

def dialog(kind):
    return next((w for w in QApplication.topLevelWidgets() if isinstance(w, kind) and w.isVisible()), None)

def when(ready, act):
    def check():
        if ready():
            act()
        else:
            QTimer.singleShot(50, check)
    QTimer.singleShot(0, check)

def quit_program():
    window().close()

def checked():
    return bool(window().verdicts)

def start():
    main = window()
    if case == "idle":
        return quit_program()
    main.load_folder(folder)
    if case == "while_checking":
        return quit_program()
    when(checked, after_checking)

def after_checking():
    main = window()
    if case == "after_preview":
        def act():
            shown = dialog(Preview)
            shown.zoom_box.click()
            QTimer.singleShot(0, shown.accept)      # at once, while the photo is still being prepared
        when(lambda: dialog(Preview), act)
        main.open_preview(0)
    if case == "after_album":
        def act():
            album = dialog(AlbumWindow)
            def close_picker():
                dialog(CoverPicker).reject()
            when(lambda: dialog(CoverPicker), close_picker)
            album.cover_button.click()
            album.close()
        when(lambda: dialog(AlbumWindow), act)
        main.open_album()
    quit_program()

class Started(Real):                 # a timer set before the application exists would be lost
    def __init__(self, *args):
        super().__init__(*args)
        QTimer.singleShot(200, start)

program.MainWindow = Started
def leave(code):
    print("window closed", flush=True)
    entry.leave_at_once(code)        # the same way out as in the real program

program.run(sys.argv[:1], leave=leave)
'''


@pytest.mark.parametrize("case", ["idle", "while_checking", "after_preview", "after_album"])
def test_nothing_stays_running_after_the_window_is_closed(case, tmp_path):
    folder = make_folder(tmp_path / "usb")
    driver = tmp_path / "driver.py"
    driver.write_text(DRIVER, encoding="utf-8")
    result = subprocess.run(   # subprocess.run kills the program and fails the test after the timeout
        [sys.executable, "-c", f"import sys; sys.path.insert(0, {str(ROOT)!r}); exec(open({str(driver)!r}, "
         "encoding='utf-8').read())", case, str(folder)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90, cwd=tmp_path)
    assert result.returncode == 0 and "window closed" in result.stdout, result.stderr
    assert "Traceback" not in result.stderr, result.stderr
