"""Functional and UI checks through the real window. IDs A-02..A-09 are from the release plan."""
import sys
from pathlib import Path

import pikepdf
import pytest
from PIL import Image
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QImage, QWheelEvent
from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton

from core import project
from core.photos import load_upright
from ui.album import AlbumWindow
from ui.cover_picker import CoverPicker
from ui.loader import to_qimage
from ui.preview import Preview, fragment_box
from ui.strings import TEXTS, tr
from ui_tests.conftest import fingerprints, in_dialog, open_folder, row_of, set_language, shot
from ui_tests.pictures import EXPECTED, SUBFOLDER

LEFT = Qt.MouseButton.LeftButton


def categories(main) -> dict:
    return {p.path.name: (v.category, v.reason) for p, v in zip(main.photos, main.verdicts)}


def visible_names(main) -> set:
    return {main.photos[row].path.name for row in range(main.grid.count()) if not main.grid.item(row).isHidden()}


def show_tab(qtbot, main, index: int):
    qtbot.mouseClick(main.tabs, LEFT, pos=main.tabs.tabRect(index).center())
    assert main.tabs.currentIndex() == index


def button(dialog, text: str) -> QPushButton:
    return next(b for b in dialog.findChildren(QPushButton) if b.text() == text)


def file_name(item) -> str:
    return Path(item.data(Qt.ItemDataRole.UserRole)).name


def item_named(picker, name: str):
    return next(picker.list.item(i) for i in range(picker.list.count()) if file_name(picker.list.item(i)) == name)


def pick_cover(qtbot, album, name: str):
    """Presses "choose a cover photo", selects `name` with the mouse and confirms."""
    def act(picker):
        item = item_named(picker, name)
        picker.list.scrollToItem(item)
        qtbot.mouseClick(picker.list.viewport(), LEFT, pos=picker.list.visualItemRect(item).center())
        qtbot.mouseClick(picker.choose_button, LEFT)

    in_dialog(qtbot, CoverPicker, lambda: qtbot.mouseClick(album.cover_button, LEFT), act)


def wait_pictures(qtbot, preview):
    qtbot.waitUntil(lambda: not preview.render.busy and not preview.pixmaps[0].isNull(), timeout=60_000)


def test_A02_open_folder_sorts_every_picture_with_a_reason(qtbot, window, system, photos):
    open_folder(qtbot, window, system, photos)
    assert categories(window) == EXPECTED
    for index, category in enumerate((None, "keep", "maybe", "skip")):
        wanted = {n for n, (c, _) in EXPECTED.items() if category in (None, c)}
        show_tab(qtbot, window, index)
        assert visible_names(window) == wanted
        assert f"({len(wanted)})" in window.tabs.tabText(index)
    show_tab(qtbot, window, 0)
    for row, verdict in enumerate(window.verdicts):
        assert TEXTS["he"][verdict.reason] in window.grid.item(row).text()
    assert window.album_button.isEnabled() and window.save_button.isEnabled()
    shot(window, "main_he_all")


def test_A03_move_a_photo_between_tabs(qtbot, window, system, photos):
    open_folder(qtbot, window, system, photos)
    row = row_of(window, "07_small.jpg")
    show_tab(qtbot, window, 2)
    item = window.grid.item(row)
    qtbot.mouseClick(window.grid.viewport(), LEFT, pos=window.grid.visualItemRect(item).center())
    assert window.grid.selectedItems() == [item]
    qtbot.mouseClick(window.move_buttons["keep"], LEFT)
    assert categories(window)["07_small.jpg"] == ("keep", "manual")
    assert visible_names(window) == set()
    assert "(7)" in window.tabs.tabText(1) and "(0)" in window.tabs.tabText(2)
    assert window.changed


def test_A03_nothing_kept_disables_album_and_save(qtbot, window, system, photos):
    open_folder(qtbot, window, system, photos)
    window.grid.selectAll()
    qtbot.mouseClick(window.move_buttons["skip"], LEFT)
    assert not window.album_button.isEnabled() and not window.save_button.isEnabled()


def test_A04_preview_before_after_zoom_fix_off_and_decide(qtbot, window, system, photos):
    open_folder(qtbot, window, system, photos)
    row = row_of(window, "03_darkish.jpg")

    def act(preview):
        wait_pictures(qtbot, preview)
        assert preview.changes.text() and preview.changes.text() != tr("fix_none")
        before, after = (p.toImage() for p in preview.pixmaps)
        assert before != after
        shot(preview, "preview_he")
        qtbot.mouseClick(preview.zoom_box, LEFT)
        wait_pictures(qtbot, preview)
        shot(preview, "preview_he_zoom")
        qtbot.mouseClick(preview.zoom_box, LEFT)
        preview.fix_box.click()
        wait_pictures(qtbot, preview)
        assert row in window.unfixed_rows and preview.changes.text() == ""
        assert preview.pixmaps[0].toImage() == preview.pixmaps[1].toImage()
        qtbot.mouseClick(button(preview, f"✕ {tr('skip')}"), LEFT)
        assert window.verdicts[row].category == "skip"
        qtbot.mouseClick(button(preview, tr("next")), LEFT)
        assert preview.row != row

    item = window.grid.item(row)
    window.grid.scrollToItem(item)
    in_dialog(qtbot, Preview, lambda: window.grid.itemDoubleClicked.emit(item), act)


def test_A04_preview_of_a_broken_file_says_so(qtbot, window, system, photos):
    open_folder(qtbot, window, system, photos)

    def act(preview):
        qtbot.waitUntil(lambda: preview.pictures[0].text() == tr("broken"), timeout=30_000)

    in_dialog(qtbot, Preview, lambda: window.open_preview(row_of(window, "11_broken.jpg")), act)


def test_A05_saved_album_opens_again_with_the_same_choices(qtbot, window, system, photos, tmp_path):
    open_folder(qtbot, window, system, photos)
    window.move_to([row_of(window, "07_small.jpg")], "keep")
    window.move_to([row_of(window, "01_good.jpg")], "maybe")
    window.set_fix(row_of(window, "02_tall.jpg"), False)

    def rename(album):
        album.title_edit.setText("חופשה Отпуск 2026")
        pick_cover(qtbot, album, "06_iphone.heic")

    in_dialog(qtbot, AlbumWindow, lambda: qtbot.mouseClick(window.album_button, LEFT), rename)
    wanted, cover = categories(window), window.cover_path.name

    kept = tmp_path / "kept"
    kept.mkdir()
    system.folder = kept
    qtbot.mouseClick(window.save_album_button, LEFT)
    qtbot.waitUntil(lambda: not window.exporting and bool(system.messages), timeout=60_000)
    (album_file,) = kept.glob(f"*/{project.FILE_NAME}")
    assert str(album_file.parent) in system.last()
    assert not window.changed

    window.load_folder(tmp_path)   # leave the album, then open it through the button
    system.open_file = album_file
    window.changed = False
    qtbot.mouseClick(window.open_album_button, LEFT)
    qtbot.waitUntil(lambda: window.saved is None and bool(window.verdicts), timeout=60_000)
    assert categories(window) == wanted
    assert window.album_title == "חופשה Отпуск 2026"
    assert window.cover_path.name == cover == "06_iphone.heic"
    assert window.cover_path.is_relative_to(album_file.parent)   # the album's own copy
    assert window.unfixed_rows == {row_of(window, "02_tall.jpg")}


def test_A05_saving_an_opened_album_again_keeps_one_album(qtbot, window, system, photos, tmp_path):
    open_folder(qtbot, window, system, photos)
    kept = tmp_path / "kept"
    kept.mkdir()
    system.folder = kept
    qtbot.mouseClick(window.save_album_button, LEFT)
    qtbot.waitUntil(lambda: not window.exporting and bool(system.messages), timeout=60_000)
    window.move_to([row_of(window, "01_good.jpg")], "skip")
    qtbot.mouseClick(window.save_album_button, LEFT)
    assert len(list(kept.iterdir())) == 1
    assert not window.changed


def test_A05_missing_photo_and_bad_album_file_are_reported(qtbot, window, system, photos, tmp_path):
    open_folder(qtbot, window, system, photos)
    kept = tmp_path / "kept"
    kept.mkdir()
    system.folder = kept
    qtbot.mouseClick(window.save_album_button, LEFT)
    qtbot.waitUntil(lambda: not window.exporting and bool(system.messages), timeout=60_000)
    (album_file,) = kept.glob(f"*/{project.FILE_NAME}")
    (album_file.parent / project.PHOTOS / "01_good.jpg").unlink()

    system.open_file = album_file
    qtbot.mouseClick(window.open_album_button, LEFT)
    qtbot.waitUntil(lambda: system.last() == tr("missing_photos", count=1), timeout=60_000)

    bad = tmp_path / "bad.json"
    bad.write_text("{ not an album", encoding="utf-8")
    system.open_file = bad
    qtbot.mouseClick(window.open_album_button, LEFT)
    assert system.messages[-1] == ("warning", tr("album_bad"))


@pytest.mark.parametrize("answer, leaves", [("no_save", True), ("cancel", False)])
def test_A05_unsaved_changes_are_asked_about_before_closing(qtbot, window, system, photos, answer, leaves):
    open_folder(qtbot, window, system, photos)
    window.move_to([row_of(window, "01_good.jpg")], "skip")
    closed = []

    def act(box):
        assert box.text() == tr("unsaved")
        shot(box, "unsaved_question_he")
        button(box, tr(answer)).click()

    in_dialog(qtbot, QMessageBox, lambda: closed.append(window.close()), act)
    assert closed == [leaves]
    assert window.isVisible() != leaves


def test_A05_cancelling_the_folder_chooser_keeps_the_unsaved_work(qtbot, window, system, photos, tmp_path):
    open_folder(qtbot, window, system, photos)
    window.move_to([row_of(window, "01_good.jpg")], "skip")

    def act(box):   # "save" and then no folder chosen: the work must not be dropped
        system.folder = ""
        button(box, tr("yes_save")).click()

    closed = []
    in_dialog(qtbot, QMessageBox, lambda: closed.append(window.close()), act)
    assert closed == [False] and window.changed


def test_A06_both_pdf_buttons(qtbot, window, system, photos, tmp_path):
    open_folder(qtbot, window, system, photos)
    kept = sum(v.category == "keep" for v in window.verdicts)

    def act(album):
        pages = album.album.page_count
        for name, key in (("originals", "pdf_originals"), ("pages", "pdf_pages")):
            system.save_file = tmp_path / f"{name} אלבום"   # no ".pdf": the program adds it
            seen = len(system.messages)
            qtbot.mouseClick(button(album, tr(key)), LEFT)
            qtbot.waitUntil(lambda: len(system.messages) > seen, timeout=90_000)
            assert system.messages[-1][0] == "information"
        with pikepdf.open(tmp_path / "originals אלבום.pdf") as pdf:
            assert len(pdf.pages) == kept
        with pikepdf.open(tmp_path / "pages אלבום.pdf") as pdf:
            assert len(pdf.pages) == pages
            for page in pdf.pages:   # A4 lying down, in points
                width, height = float(page.mediabox[2]), float(page.mediabox[3])
                assert abs(width - 842) <= 2 and abs(height - 595) <= 2
        assert not list(tmp_path.glob("*.part"))

    in_dialog(qtbot, AlbumWindow, lambda: qtbot.mouseClick(window.album_button, LEFT), act)


def test_A06_album_pages_and_slideshow(qtbot, window, system, photos):
    open_folder(qtbot, window, system, photos)

    def act(album):
        qtbot.waitUntil(lambda: not album.render.busy and not album.page.isNull(), timeout=60_000)
        shot(album, "album_he_cover")
        qtbot.mouseClick(button(album, tr("next")), LEFT)
        qtbot.waitUntil(lambda: not album.render.busy, timeout=60_000)
        assert album.number == 1
        shot(album, "album_he_page")
        # Hebrew reads right to left: the left arrow goes forward.
        qtbot.keyClick(album, Qt.Key.Key_Left)
        qtbot.waitUntil(lambda: album.number == 2 % album.album.page_count, timeout=5_000)
        qtbot.mouseClick(button(album, tr("slideshow")), LEFT)
        assert album.timer.isActive() and not album.title_edit.isVisible()
        qtbot.keyClick(album, Qt.Key.Key_Escape)
        qtbot.waitUntil(lambda: not album.timer.isActive(), timeout=5_000)
        assert album.isVisible() and album.title_edit.isVisible()

    in_dialog(qtbot, AlbumWindow, lambda: qtbot.mouseClick(window.album_button, LEFT), act)


def test_A07_originals_are_unchanged_after_everything(qtbot, window, system, photos, tmp_path):
    before = fingerprints(photos)
    open_folder(qtbot, window, system, photos)
    in_dialog(qtbot, Preview, lambda: window.open_preview(0), lambda p: wait_pictures(qtbot, p))
    out = tmp_path / "out"
    out.mkdir()
    system.folder = out
    qtbot.mouseClick(window.save_button, LEFT)
    qtbot.waitUntil(lambda: not window.exporting and bool(system.messages), timeout=90_000)
    assert system.messages[-1][0] == "information"
    assert len(list(out.glob("album-selected/*"))) == sum(v.category == "keep" for v in window.verdicts)

    def pdf(album):
        for name, key in (("o.pdf", "pdf_originals"), ("p.pdf", "pdf_pages")):
            system.save_file = out / name
            seen = len(system.messages)
            qtbot.mouseClick(button(album, tr(key)), LEFT)
            qtbot.waitUntil(lambda: len(system.messages) > seen, timeout=90_000)

    in_dialog(qtbot, AlbumWindow, lambda: qtbot.mouseClick(window.album_button, LEFT), pdf)
    system.folder = out
    seen = len(system.messages)
    qtbot.mouseClick(window.save_album_button, LEFT)
    qtbot.waitUntil(lambda: not window.exporting and len(system.messages) > seen, timeout=60_000)
    assert fingerprints(photos) == before


def test_A08_hebrew_and_russian_and_their_direction(qtbot, window, system, photos):
    app = QApplication.instance()
    assert app.layoutDirection() == Qt.LayoutDirection.RightToLeft
    assert window.open_button.text() == TEXTS["he"]["open_folder"]
    shot(window, "main_he_empty")
    window.language_box.setCurrentIndex(window.language_box.findData("ru"))
    assert app.layoutDirection() == Qt.LayoutDirection.LeftToRight
    assert window.open_button.text() == TEXTS["ru"]["open_folder"]
    shot(window, "main_ru_empty")
    open_folder(qtbot, window, system, photos)
    assert TEXTS["ru"]["good"] in window.grid.item(row_of(window, "01_good.jpg")).text()
    shot(window, "main_ru_all")
    show_tab(qtbot, window, 3)
    shot(window, "main_ru_skip")
    show_tab(qtbot, window, 0)

    def preview(dialog):
        wait_pictures(qtbot, dialog)
        shot(dialog, "preview_ru")

    in_dialog(qtbot, Preview, lambda: window.open_preview(row_of(window, "03_darkish.jpg")), preview)

    def album(dialog):
        qtbot.waitUntil(lambda: not dialog.render.busy and not dialog.page.isNull(), timeout=60_000)
        shot(dialog, "album_ru_cover")

    in_dialog(qtbot, AlbumWindow, lambda: qtbot.mouseClick(window.album_button, LEFT), album)
    window.language_box.setCurrentIndex(window.language_box.findData("he"))
    assert TEXTS["he"]["good"] in window.grid.item(row_of(window, "01_good.jpg")).text()
    set_language(app, "he")


def test_A08_chosen_language_is_remembered(window):
    from ui.settings import settings
    window.language_box.setCurrentIndex(window.language_box.findData("ru"))
    assert settings().value("language") == "ru"
    window.language_box.setCurrentIndex(window.language_box.findData("he"))


def test_A08_every_text_exists_in_both_languages_with_the_same_gaps():
    import re
    assert set(TEXTS["he"]) == set(TEXTS["ru"])
    for key in TEXTS["he"]:
        gaps = {code: sorted(re.findall(r"{(\w+)}", TEXTS[code][key])) for code in ("he", "ru")}
        assert gaps["he"] == gaps["ru"], key


@pytest.mark.parametrize("content", [None, "notes.txt"])
def test_A09_folder_without_photos(qtbot, window, system, tmp_path, content):
    folder = tmp_path / "ריק пусто"
    folder.mkdir()
    if content:
        (folder / content).write_text("x", encoding="utf-8")
    system.folder = folder
    qtbot.mouseClick(window.open_button, LEFT)
    qtbot.waitUntil(lambda: window.message.text() == tr("no_photos"), timeout=30_000)
    assert not window.album_button.isEnabled() and not window.save_album_button.isEnabled()
    shot(window, "main_he_no_photos")


def test_A09_only_broken_files(qtbot, window, system, tmp_path):
    (tmp_path / "bad").mkdir()
    (tmp_path / "bad" / "a.jpg").write_bytes(b"")
    (tmp_path / "bad" / "b.heic").write_bytes(b"junk")
    open_folder(qtbot, window, system, tmp_path / "bad")
    assert {v.reason for v in window.verdicts} == {"broken"}
    assert not window.album_button.isEnabled()


def test_A09_hebrew_and_russian_folder_names(qtbot, window, system, photos, tmp_path):
    folder = photos / SUBFOLDER
    open_folder(qtbot, window, system, folder)
    assert [v.category for v in window.verdicts] == ["keep"]


def test_A09_photo_that_disappears_is_named_and_the_rest_are_saved(qtbot, window, system, photos, tmp_path):
    open_folder(qtbot, window, system, photos)
    (photos / "01_good.jpg").unlink()   # like a USB stick pulled out halfway
    out = tmp_path / "out"
    out.mkdir()
    system.folder = out
    qtbot.mouseClick(window.save_button, LEFT)
    qtbot.waitUntil(lambda: not window.exporting and bool(system.messages), timeout=90_000)
    assert "01_good.jpg" in system.last()
    assert len(list(out.glob("album-selected/*"))) == sum(v.category == "keep" for v in window.verdicts) - 1


def test_A09_unwritable_destination_shows_a_message(qtbot, window, system, photos, tmp_path):
    open_folder(qtbot, window, system, photos)
    blocker = tmp_path / "a-file-not-a-folder"
    blocker.write_text("x")
    system.folder = blocker
    qtbot.mouseClick(window.save_button, LEFT)
    qtbot.waitUntil(lambda: not window.exporting and bool(system.messages), timeout=60_000)
    assert system.messages[-1] == ("warning", tr("save_error"))


def in_album(qtbot, window, act):
    in_dialog(qtbot, AlbumWindow, lambda: qtbot.mouseClick(window.album_button, LEFT), act)


@pytest.mark.parametrize("language", ["he", "ru"])
def test_cover_picker_starts_in_the_album_folder_with_thumbnails(qtbot, window, system, photos, language):
    window.language_box.setCurrentIndex(window.language_box.findData(language))
    open_folder(qtbot, window, system, photos)

    def look(picker):
        assert picker.folder == photos
        assert picker.windowTitle() == tr("cover_window")
        names = [file_name(picker.list.item(i)) for i in range(picker.list.count())]
        assert names[0] == SUBFOLDER and "01_good.jpg" in names and "notes.txt" not in names
        picker.pool.waitForDone()
        qtbot.wait(100)
        picture = item_named(picker, "01_good.jpg").icon().pixmap(100, 100).toImage()
        assert len({picture.pixel(x, y) for x in range(10, 90, 8) for y in range(30, 70, 8)}) > 3
        shot(picker, f"cover_picker_{language}")

    def act(album):
        in_dialog(qtbot, CoverPicker, lambda: qtbot.mouseClick(album.cover_button, LEFT), look)

    in_album(qtbot, window, act)
    set_language(QApplication.instance(), "he")


def test_cover_picker_cancel_keeps_the_cover(qtbot, window, system, photos):
    open_folder(qtbot, window, system, photos)

    def act(album):
        before = album.album.cover.path
        in_dialog(qtbot, CoverPicker, lambda: qtbot.mouseClick(album.cover_button, LEFT),
                  lambda picker: qtbot.keyClick(picker, Qt.Key.Key_Escape))
        assert album.album.cover.path == before and not album.album.cover_chosen
        assert window.cover_path is None

    in_album(qtbot, window, act)


def test_cover_picker_works_from_the_keyboard_and_browses_folders(qtbot, window, system, photos):
    open_folder(qtbot, window, system, photos)

    def choose(picker):
        assert picker.list.hasFocus()
        picker.list.setCurrentItem(item_named(picker, SUBFOLDER))
        qtbot.keyClick(picker.list, Qt.Key.Key_Return)
        assert picker.folder == photos / SUBFOLDER and picker.isVisible()
        qtbot.mouseClick(picker.up_button, LEFT)
        assert picker.folder == photos
        picker.list.setCurrentItem(item_named(picker, "02_tall.jpg"))
        qtbot.keyClick(picker.list, Qt.Key.Key_Return)

    def act(album):
        in_dialog(qtbot, CoverPicker, lambda: qtbot.mouseClick(album.cover_button, LEFT), choose)
        assert album.album.cover.path.name == "02_tall.jpg" and window.changed

    in_album(qtbot, window, act)


def test_cover_from_another_folder_is_in_both_pdfs_and_in_the_saved_album(qtbot, window, system, photos, tmp_path):
    from ui_tests.pictures import scene
    elsewhere = tmp_path / "other place"
    elsewhere.mkdir()
    scene(500).save(elsewhere / "cover.jpg", quality=92)
    before = fingerprints(elsewhere), fingerprints(photos)
    open_folder(qtbot, window, system, photos)
    kept = sum(v.category == "keep" for v in window.verdicts)

    def choose(picker):
        system.folder = elsewhere
        qtbot.mouseClick(picker.other_button, LEFT)
        picker.list.setCurrentItem(item_named(picker, "cover.jpg"))
        qtbot.mouseClick(picker.choose_button, LEFT)

    def act(album):
        in_dialog(qtbot, CoverPicker, lambda: qtbot.mouseClick(album.cover_button, LEFT), choose)
        assert album.album.cover.path == elsewhere / "cover.jpg"
        qtbot.waitUntil(lambda: not album.render.busy, timeout=60_000)
        shot(album, "album_he_cover_from_elsewhere")
        for name, key in (("o.pdf", "pdf_originals"), ("p.pdf", "pdf_pages")):
            system.save_file = tmp_path / name
            seen = len(system.messages)
            qtbot.mouseClick(button(album, tr(key)), LEFT)
            qtbot.waitUntil(lambda: len(system.messages) > seen, timeout=90_000)
        with pikepdf.open(tmp_path / "o.pdf") as pdf:
            assert len(pdf.pages) == kept + 1        # the cover first, then every kept photo
        with pikepdf.open(tmp_path / "p.pdf") as pdf:
            assert len(pdf.pages) == album.album.page_count

    in_album(qtbot, window, act)

    saved = tmp_path / "saved"
    saved.mkdir()
    system.folder = saved
    seen = len(system.messages)
    qtbot.mouseClick(window.save_album_button, LEFT)
    qtbot.waitUntil(lambda: not window.exporting and len(system.messages) > seen, timeout=60_000)
    (album_file,) = saved.glob(f"*/{project.FILE_NAME}")
    (elsewhere / "cover.jpg").rename(elsewhere / "moved.jpg")   # the album must not need the original
    window.load_album(album_file)
    qtbot.waitUntil(lambda: window.saved is None and bool(window.verdicts), timeout=60_000)
    assert window.cover_path == album_file.parent / "cover" / "cover.jpg"
    assert window.build_album().cover_chosen
    (elsewhere / "moved.jpg").rename(elsewhere / "cover.jpg")
    assert (fingerprints(elsewhere), fingerprints(photos)) == before


def test_cover_file_name_cannot_point_outside_the_album(tmp_path):
    (tmp_path / "album" / "cover").mkdir(parents=True)
    (tmp_path / "secret.jpg").write_bytes(b"x")
    for name in ("../secret.jpg", str(tmp_path / "secret.jpg"), "cover/../../secret.jpg", 5, ["a"]):
        assert project.cover_file(tmp_path / "album", name) is None


def test_preview_says_what_cannot_be_fixed_in_a_soft_photo(qtbot, window, system, tmp_path):
    from tests.test_sharpen import small_soft
    folder = tmp_path / "soft"
    folder.mkdir()
    small_soft().save(folder / "soft.jpg", quality=90)
    open_folder(qtbot, window, system, folder)

    def act(preview):
        wait_pictures(qtbot, preview)
        assert tr("fix_sharpen") in preview.changes.text()
        assert tr("note_soft") in preview.note.text() and tr("note_enlarge") in preview.note.text()
        before, after = (p.toImage() for p in preview.pixmaps)
        assert before != after
        shot(preview, "preview_he_soft_photo")
        qtbot.mouseClick(preview.zoom_box, LEFT)
        wait_pictures(qtbot, preview)
        shot(preview, "preview_he_soft_photo_zoom")

    in_dialog(qtbot, Preview, lambda: window.open_preview(0), act)


def test_cover_that_disappeared_is_named_and_the_album_is_still_saved(qtbot, window, system, photos, tmp_path):
    from ui_tests.pictures import scene
    scene(501).save(tmp_path / "gone.jpg")
    open_folder(qtbot, window, system, photos)
    window.cover_path = tmp_path / "gone.jpg"
    (tmp_path / "gone.jpg").unlink()
    saved = tmp_path / "saved"
    saved.mkdir()
    system.folder = saved
    qtbot.mouseClick(window.save_album_button, LEFT)
    qtbot.waitUntil(lambda: not window.exporting and len(system.messages) == 2, timeout=60_000)
    assert system.messages[0] == ("warning", tr("cover_gone", name="gone.jpg"))
    assert system.messages[1][0] == "information"
    assert len(list(saved.glob(f"*/{project.FILE_NAME}"))) == 1
    assert window.cover_path is None


def test_album_copy_of_a_photo_is_not_put_into_the_pdf_twice(photos, tmp_path):
    from ui.album import same_photo
    copy = tmp_path / "01_good.jpg"
    copy.write_bytes((photos / "01_good.jpg").read_bytes())
    assert same_photo(photos / "01_good.jpg", copy)
    assert not same_photo(photos / "01_good.jpg", photos / "02_tall.jpg")


# ---------- three ways to lose work, found by the release review ----------

def save_new_album(qtbot, window, system, folder: Path) -> Path:
    folder.mkdir()
    system.folder = folder
    seen = len(system.messages)
    qtbot.mouseClick(window.save_album_button, LEFT)
    qtbot.waitUntil(lambda: not window.exporting and len(system.messages) > seen, timeout=60_000)
    (album_file,) = folder.glob(f"*/{project.FILE_NAME}")
    return album_file


def test_choices_made_while_the_album_is_being_saved_are_kept(qtbot, window, system, photos, tmp_path):
    open_folder(qtbot, window, system, photos)
    kept = tmp_path / "kept"
    kept.mkdir()
    system.folder = kept
    qtbot.mouseClick(window.save_album_button, LEFT)
    assert window.exporting   # the copies are being made; the window still takes clicks
    window.move_to([row_of(window, "01_good.jpg")], "skip")
    window.set_fix(row_of(window, "02_tall.jpg"), False)
    qtbot.waitUntil(lambda: not window.exporting and bool(system.messages), timeout=60_000)
    (album_file,) = kept.glob(f"*/{project.FILE_NAME}")
    choices = project.read(album_file)[1]["photos"]
    assert choices["01_good.jpg"]["category"] == "skip"
    assert choices["02_tall.jpg"]["fix"] is False
    assert not window.changed


@pytest.mark.parametrize("inside", ["", project.PHOTOS])
def test_open_folder_on_a_saved_album_keeps_its_choices(qtbot, window, system, photos, tmp_path, inside):
    open_folder(qtbot, window, system, photos)
    window.move_to([row_of(window, "07_small.jpg")], "keep")
    window.album_title = "חופשה"
    album_file = save_new_album(qtbot, window, system, tmp_path / "kept")
    before = album_file.read_text(encoding="utf-8")
    window.load_folder(photos)
    qtbot.waitUntil(lambda: bool(window.verdicts), timeout=60_000)

    system.folder = album_file.parent / inside      # the "open folder" button, not "open album"
    qtbot.mouseClick(window.open_button, LEFT)
    qtbot.waitUntil(lambda: window.saved is None and bool(window.verdicts), timeout=60_000)
    assert window.verdicts[row_of(window, "07_small.jpg")].category == "keep"
    assert window.album_title == "חופשה"
    system.messages.clear()
    qtbot.mouseClick(window.save_album_button, LEFT)
    assert album_file.read_text(encoding="utf-8") == before


def build_album_for(qtbot, window, system, photos):
    open_folder(qtbot, window, system, photos)
    return window.build_album()


def assert_old_pdfs_survive(tmp_path, album, fails):
    """`fails(write)` runs one of the two writers while writing cannot succeed."""
    from core.pdf import originals_pdf
    from ui.render import write_pdf
    items = [(s.path, s.improve, s.blur) for s in album.sources.values()]
    for name, write in (("pages.pdf", lambda target: write_pdf(album, target, 150)),
                        ("originals.pdf", lambda target: originals_pdf(items, target))):
        target = tmp_path / name
        target.write_bytes(b"the earlier, good PDF")
        with pytest.raises(OSError):
            fails(lambda: write(target))
        assert target.read_bytes() == b"the earlier, good PDF"
        assert not list(tmp_path.glob("*.part"))


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no per-process file size limit")
def test_no_space_keeps_the_earlier_pdf(qtbot, window, system, photos, tmp_path):
    """A real failing write: the system refuses files above 200 KB, like a full disk."""
    import resource
    import signal
    album = build_album_for(qtbot, window, system, photos)

    def limited(write):
        old = resource.getrlimit(resource.RLIMIT_FSIZE)
        handler = signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
        resource.setrlimit(resource.RLIMIT_FSIZE, (200_000, old[1]))
        try:
            write()
        finally:
            resource.setrlimit(resource.RLIMIT_FSIZE, old)
            signal.signal(signal.SIGXFSZ, handler)

    assert_old_pdfs_survive(tmp_path, album, limited)


def test_a_cut_off_pdf_never_replaces_the_earlier_one(qtbot, window, system, photos, tmp_path, monkeypatch):
    """The same on every system: the written file turns out to be incomplete."""
    album = build_album_for(qtbot, window, system, photos)
    monkeypatch.setattr("ui.render.is_whole_pdf", lambda path: False)
    monkeypatch.setattr("core.pdf.is_whole_pdf", lambda path: False)
    assert_old_pdfs_survive(tmp_path, album, lambda write: write())


def test_album_window_says_when_the_pdf_could_not_be_saved(qtbot, window, system, photos, tmp_path, monkeypatch):
    open_folder(qtbot, window, system, photos)
    monkeypatch.setattr("ui.render.is_whole_pdf", lambda path: False)

    def act(album):
        system.save_file = tmp_path / "a.pdf"
        qtbot.mouseClick(button(album, tr("pdf_pages")), LEFT)
        qtbot.waitUntil(lambda: bool(system.messages), timeout=90_000)
        assert system.messages[-1] == ("warning", tr("pdf_failed"))
        assert not (tmp_path / "a.pdf").exists()

    in_album(qtbot, window, act)


def test_close_look_box_stays_inside_the_photo():
    assert fragment_box((2400, 1800), None) == (990, 690, 1410, 1110)
    assert fragment_box((2400, 1800), (0, 0)) == (0, 0, 420, 420)
    assert fragment_box((2400, 1800), (9999, 9999)) == (1980, 1380, 2400, 1800)
    assert fragment_box((300, 200), (150, 100)) == (50, 0, 250, 200)


def detailed_photo(folder) -> Path:
    """Coloured blocks, so that every part of the photo looks different."""
    import random
    rnd = random.Random(7)
    picture = Image.new("RGB", (2400, 1800))
    for x in range(0, 2400, 60):
        for y in range(0, 1800, 60):
            picture.paste(tuple(rnd.randrange(60, 200) for _ in range(3)), (x, y, x + 60, y + 60))
    folder.mkdir()
    picture.save(folder / "blocks.jpg", quality=95)
    return folder


def turn_wheel(widget, up: bool):
    centre = QPointF(widget.rect().center())
    QApplication.sendEvent(widget, QWheelEvent(
        centre, centre, QPoint(), QPoint(0, 120 if up else -120), Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False))


def drag(qtbot, widget, dx: int, dy: int):
    start = widget.rect().center()
    qtbot.mousePress(widget, LEFT, pos=start)
    for part in (0.5, 1.0):
        qtbot.mouseMove(widget, start + QPoint(int(dx * part), int(dy * part)))
    qtbot.mouseRelease(widget, LEFT, pos=start + QPoint(dx, dy))


def shows(preview, box) -> bool:
    """Is the "before" picture exactly this part of the file (enlarged, for a small photo)?"""
    full, _ = load_upright(preview.path, 100_000)
    shown = preview.pixmaps[0].toImage().convertToFormat(QImage.Format.Format_RGB32)
    part = full.crop(box).resize((shown.width(), shown.height()), Image.Resampling.BICUBIC)
    return shown == to_qimage(part).convertToFormat(QImage.Format.Format_RGB32)


def framed(preview) -> tuple:
    return fragment_box(preview.full.size, preview.center, preview.side)


def test_close_look_is_moved_with_the_mouse(qtbot, window, system, tmp_path):
    folder = detailed_photo(tmp_path / "big")
    before_files = fingerprints(folder)
    open_folder(qtbot, window, system, folder)

    def act(preview):
        wait_pictures(qtbot, preview)
        assert not preview.overview.isVisible()
        whole = [p.cacheKey() for p in preview.pixmaps]
        drag(qtbot, preview.pictures[1], 80, 50)          # the whole photo cannot be dragged
        assert preview.center is None and [p.cacheKey() for p in preview.pixmaps] == whole

        qtbot.mouseClick(preview.zoom_box, LEFT)
        wait_pictures(qtbot, preview)
        assert preview.overview.isVisible() and framed(preview) == (990, 690, 1410, 1110)
        assert shows(preview, framed(preview))

        for picture in preview.pictures:                  # either side moves both
            left, top, *_ = framed(preview)
            after = preview.pixmaps[1].toImage()
            drag(qtbot, picture, 80, 50)                  # pulled right and down ...
            wait_pictures(qtbot, preview)
            assert framed(preview)[0] < left and framed(preview)[1] < top    # ... shows what was left and above
            assert shows(preview, framed(preview))
            assert preview.pixmaps[1].toImage() != after

        area = preview.overview.area()                    # a click in the small photo moves the frame there
        qtbot.mouseClick(preview.overview, LEFT, pos=area.bottomRight().toPoint() - QPoint(3, 3))
        wait_pictures(qtbot, preview)
        assert framed(preview) == (1980, 1380, 2400, 1800) and shows(preview, framed(preview))
        drag(qtbot, preview.pictures[0], -300, -300)      # already at the edge: stays
        wait_pictures(qtbot, preview)
        assert framed(preview) == (1980, 1380, 2400, 1800)

        turn_wheel(preview.pictures[0], up=False)         # farther: a larger part
        wait_pictures(qtbot, preview)
        assert framed(preview)[2] - framed(preview)[0] == 525 and shows(preview, framed(preview))
        for _ in range(12):
            turn_wheel(preview.overview, up=True)
        wait_pictures(qtbot, preview)
        assert framed(preview)[2] - framed(preview)[0] == 210 and shows(preview, framed(preview))
        shot(preview, "preview_he_close_look_moved")

        chosen = framed(preview)
        preview.fix_box.click()                           # the place stays when the corrections are switched
        wait_pictures(qtbot, preview)
        assert framed(preview) == chosen and shows(preview, chosen)
        assert preview.pixmaps[0].toImage() == preview.pixmaps[1].toImage()

    in_dialog(qtbot, Preview, lambda: window.open_preview(0), act)
    assert fingerprints(folder) == before_files


def test_close_look_starts_in_the_middle_of_the_next_photo(qtbot, window, system, photos):
    open_folder(qtbot, window, system, photos)

    def act(preview):
        wait_pictures(qtbot, preview)
        qtbot.mouseClick(preview.zoom_box, LEFT)
        wait_pictures(qtbot, preview)
        turn_wheel(preview.pictures[0], up=True)
        drag(qtbot, preview.pictures[0], 90, 60)
        assert preview.center is not None and preview.side != 420
        qtbot.mouseClick(button(preview, tr("next")), LEFT)     # without waiting: nothing may mix
        wait_pictures(qtbot, preview)
        assert preview.center is None and preview.side == 420
        assert shows(preview, fragment_box(preview.full.size, None))

    in_dialog(qtbot, Preview, lambda: window.open_preview(row_of(window, "01_good.jpg")), act)
