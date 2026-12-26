"""Background work, so the window stays responsive with hundreds of photos."""
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal
from PySide6.QtGui import QImage

from core.analyze import measure
from core.photos import find_photos, load_upright

WORK_SIZE = 1280


class Signals(QObject):
    found = Signal(int, list)                     # job number, photos
    checked = Signal(int, int, object, object)    # job number, row, QImage or None, Metrics or None


def to_qimage(picture: Image.Image) -> QImage:
    picture = picture.convert("RGBA")
    data = picture.tobytes("raw", "RGBA")
    return QImage(
        data, picture.width, picture.height, picture.width * 4, QImage.Format.Format_RGBA8888
    ).copy()  # copy: the QImage must own its pixels


class ScanTask(QRunnable):
    def __init__(self, job: int, folder: Path, signals: Signals):
        super().__init__()
        self.job, self.folder, self.signals = job, folder, signals

    def run(self):
        try:
            photos = find_photos(self.folder)
        except OSError:  # for example the USB stick was pulled out
            photos = []
        self.signals.found.emit(self.job, photos)


class CheckTask(QRunnable):
    """Opens one photo once: measures it and makes its thumbnail."""

    def __init__(self, job: int, row: int, path: Path, thumb_size: int, signals: Signals):
        super().__init__()
        self.job, self.row, self.path, self.thumb_size, self.signals = job, row, path, thumb_size, signals

    def run(self):
        image = metrics = None
        try:
            picture, long_side = load_upright(self.path, WORK_SIZE)
            small = picture.copy()
            small.thumbnail((self.thumb_size, self.thumb_size))
            image = to_qimage(small)
            metrics = measure(picture, long_side)
        except Exception:  # one bad file must not stop the rest
            pass
        self.signals.checked.emit(self.job, self.row, image, metrics)


class WorkTask(QRunnable):
    """A slow job (copying, writing a PDF) with progress. `work(progress)` does it."""

    def __init__(self, work, signals: "WorkSignals"):
        super().__init__()
        self.work, self.signals = work, signals

    def run(self):
        try:
            result = self.work(self.signals.progress.emit)
        except Exception as error:  # read only folder, full disk, file open elsewhere
            self.signals.done.emit(None, str(error))
            return
        self.signals.done.emit(result, "")


class WorkSignals(QObject):
    progress = Signal(int)
    done = Signal(object, str)     # result, or None and the error


class LatestOnly(QObject):
    """Runs one slow job at a time off the window's thread; only the newest result is delivered."""

    _done = Signal(int, object)

    def __init__(self, parent: QObject):
        super().__init__(parent)
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(1)
        self.ticket = 0
        self.busy = False
        self.callback = None
        self._done.connect(self._deliver)

    def run(self, work, callback):
        """`callback` gets the result of `work()`, or None if it failed."""
        self.ticket += 1
        ticket, self.callback, self.busy = self.ticket, callback, True
        self.pool.clear()   # a job that has not started is out of date

        def job():
            try:
                result = work()
            except Exception:
                result = None
            self._done.emit(ticket, result)

        self.pool.start(job)

    def _deliver(self, ticket: int, result):
        if ticket == self.ticket:
            self.busy = False
            self.callback(result)

    def wait(self):
        self.ticket += 1
        self.busy = False
        self.pool.clear()
        self.pool.waitForDone()
