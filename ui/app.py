"""Creates the Qt application and the main window."""
import ctypes
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from ui import strings, theme
from ui.main_window import MainWindow
from ui.settings import settings

LOGO = Path(__file__).resolve().parent.parent / "assets" / "logo.ico"


def dark_title_bar(window):
    """Asks Windows 10 and 11 for a dark window frame to match the program."""
    try:
        value = ctypes.c_int(1)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(int(window.winId()), 20, ctypes.byref(value), ctypes.sizeof(value))
    except (AttributeError, OSError):
        pass


def run(argv: list[str], leave=None) -> int:
    """`leave` is called with the exit code while the window and the application still exist."""
    if sys.platform == "win32":
        # Without this the Windows taskbar shows the Python icon instead of the logo.
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("CreateAlbum.App")
    app = QApplication(argv)
    app.setDesktopFileName("createalbum")  # Linux: lets the panel find the icon
    theme.apply(app)
    # Hebrew unless the user picked another language: the first user is a Hebrew speaker.
    strings.set_language(str(settings().value("language", "he")))
    if strings.language() == "he":
        app.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
    if LOGO.exists():
        app.setWindowIcon(QIcon(str(LOGO)))
    window = MainWindow(LOGO)
    window.show()
    if sys.platform == "win32":
        dark_title_bar(window)
    code = app.exec()
    settings().sync()
    if leave:
        leave(code)
    return code
