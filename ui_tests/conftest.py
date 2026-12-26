"""Starts the real program window the way ui/app.py does, on drawn pictures.

The program's own settings and log go into a temporary folder. The system's file
choosers and information boxes cannot be clicked by a test, so they are replaced:
the test says which folder is "chosen" and reads what the box would have said.
"""
import hashlib
import os
import traceback
from pathlib import Path

import pytest
from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from ui import strings, theme
from ui.app import LOGO
from ui.main_window import MainWindow
from ui_tests.pictures import make_folder

SHOTS = Path(os.environ.get("SCREENSHOTS_DIR", "screenshots"))


@pytest.fixture(autouse=True)
def private_data(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))


@pytest.fixture
def photos(tmp_path) -> Path:
    return make_folder(tmp_path / "usb")


def fingerprints(folder: Path) -> dict:
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(folder.rglob("*")) if p.is_file()}


def set_language(app, code: str):
    strings.set_language(code)
    app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if code == "he" else Qt.LayoutDirection.LeftToRight)


class SystemDialogs:
    """What the replaced system windows answer, and what the program told the user."""

    def __init__(self):
        self.folder = self.open_file = self.save_file = ""
        self.messages: list[tuple[str, str]] = []   # ("information" | "warning", text)

    def last(self) -> str:
        return self.messages[-1][1]


@pytest.fixture
def system(monkeypatch) -> SystemDialogs:
    fake = SystemDialogs()
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: str(fake.folder)))
    monkeypatch.setattr(QFileDialog, "getOpenFileName",
                        staticmethod(lambda *a, **k: (str(fake.open_file), "")))
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (str(fake.save_file), "")))
    for kind in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, kind,
                            staticmethod(lambda _p, _t, text, *a, k=kind: fake.messages.append((k, text))))
    return fake


@pytest.fixture
def window(qtbot, system):
    app = QApplication.instance()
    theme.apply(app)
    set_language(app, "he")
    main = MainWindow(LOGO)
    # Without this, closing the window after a test would stop at the "save changes?" question.
    qtbot.addWidget(main, before_close_func=lambda w: setattr(w, "changed", False))
    main.show()
    qtbot.waitExposed(main)
    return main


def open_folder(qtbot, main, system, folder: Path):
    """Presses the real "open folder" button and waits until every photo is checked."""
    system.folder = folder
    qtbot.mouseClick(main.open_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: bool(main.verdicts), timeout=60_000)


def row_of(main, name: str) -> int:
    return next(row for row, photo in enumerate(main.photos) if photo.path.name == name)


def in_dialog(qtbot, kind, press, act):
    """`press` opens a window that blocks until closed; `act(dialog)` runs inside it."""
    problems, done = [], []

    def inside():
        dialog = QApplication.activeModalWidget()
        if not isinstance(dialog, kind):
            QTimer.singleShot(50, inside)
            return
        try:
            act(dialog)
        except BaseException:
            problems.append(traceback.format_exc())
        finally:
            done.append(True)
            while dialog.isVisible():
                dialog.reject()
                qtbot.wait(50)

    QTimer.singleShot(50, inside)
    press()
    assert done, f"{kind.__name__} did not open"
    assert not problems, problems[0]


def shot(widget, name: str):
    """A small picture of the window, so a person can check how it looks."""
    SHOTS.mkdir(parents=True, exist_ok=True)
    QTest.qWait(200)   # let the window finish laying itself out, or the picture shows a half-way state
    picture = widget.grab()
    if picture.width() > 960:
        picture = picture.scaledToWidth(960, Qt.TransformationMode.SmoothTransformation)
    assert picture.save(str(SHOTS / f"{name}.png"))
