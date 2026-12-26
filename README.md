# CreateAlbum

[![tests](https://github.com/t605/CreateAlbum/actions/workflows/tests.yml/badge.svg)](https://github.com/t605/CreateAlbum/actions/workflows/tests.yml)

A small desktop program that turns a folder of family photos into an album. It sorts the photos into
**Keep**, **Maybe** and **Leave out** with a reason for each one, improves the ones you keep, and shows them
as album pages, a slideshow and a PDF.

**Your original photos are only read.** The program never changes, moves or deletes a photo: everything it
saves goes into new files.

Windows 10/11 and Linux Mint. Interface in **Hebrew** (default, right to left) and **Russian**.
Works offline and sends nothing anywhere. Built with Claude Code.

![The main window in Hebrew: every photo with its group and the reason](docs/screenshots/main.png)

The pictures in these screenshots are drawn, not real photos.

- [What it does](#what-it-does)
- [Install](#install)
- [How to use](#how-to-use)
- [The rules it follows](#the-rules-it-follows)
- [Languages](#languages)
- [Where it keeps its data](#where-it-keeps-its-data)
- [Tests](#tests)
- [Run from source and build](#run-from-source-and-build)
- [What it cannot do](#what-it-cannot-do)
- [What is new in 1.2.0](#what-is-new-in-120)
- [Licence](#licence)

## What it does

| Where | What you see | What you get |
| --- | --- | --- |
| **Open folder** | Every photo of a folder or USB stick, with its group and the reason. | A first choice that you can change. |
| **Large view** | One photo *before* and *after* the corrections, and a close-up of any part of it. | A decision for this photo: group, corrections on or off. |
| **Save album** | All the photos of the folder, with your choices. | A folder with copies of all the photos and your choices, to open again later. |
| **Save chosen** | The kept photos. | A folder with copies of the kept photos, numbered by date. |
| **Album** | Pages with up to four photos, a title and a cover. | A full-screen slideshow and two kinds of PDF. |

![The large view: the same photo before and after the corrections](docs/screenshots/before-after.png)

Hebrew reads from right to left: *before* is on the right, *after* is on the left.

![A page of the album](docs/screenshots/album.png)

It reads JPEG, PNG, HEIC/HEIF (iPhone), WebP, BMP and TIFF.

## Install

### Windows

1. Download `CreateAlbum-Setup.exe` from the Releases page.
2. Run it. No administrator rights and no Python are needed.
   The program is not code-signed, so Windows may show "Windows protected your PC": press **More info**,
   then **Run anyway**.
3. To remove it: **Settings > Apps > Installed apps > CreateAlbum**. If the program is open, you are asked
   to close it, and it is closed for you. Your settings and log stay.

Without installing: unzip `CreateAlbum.zip` and run `CreateAlbum.exe`.

### Linux Mint (22 or newer) and Ubuntu (24.04 or newer)

Unpack `CreateAlbum-Linux.tar.gz`, then install the package or run the program in place. The first start
downloads the libraries, so it needs internet. Python 3.10 or newer is required.

```bash
sudo apt install ./CreateAlbum-Setup.deb   # install, then open it from the menu
bash run.sh                                # or run without installing
```

The package is built, installed and self-checked on Ubuntu by the automatic tests. It has not been tried by
hand on a Linux Mint computer yet.

## How to use

1. Press **Open folder** and choose a folder or a USB stick. Subfolders are included. Wait until every
   photo is checked.
2. Look through the tabs **Keep**, **Maybe** and **Leave out**. To move photos, select them and press one of
   the three buttons at the bottom.
3. Double-click a photo to see it before and after. **Close-up** shows a part of it enlarged: drag either
   picture with the mouse, or move the frame on the small photo, to choose the part, for example a face.
   The mouse wheel changes how close you look. Untick **Improve this photo** to leave it as it is.
4. Press **Save album** to keep your work. The program makes a folder `album-<date>` with copies of the
   photos. Open it again with **Open album** (the file `album.json`) or with **Open folder**.
5. **Save chosen** copies only the kept photos into a new folder `album-selected`.
6. Press **Album** to see the pages:
   - type a title, and on the cover page press **Choose cover photo**: thumbnails of the album's folder, or
     of any other folder;
   - **Slideshow** shows the pages on the full screen; Esc or a click ends it;
   - **PDF: original photos** puts one photo on each page, at the photo's own size, with the corrections
     unless you switched them off;
   - **PDF: album pages (A4)** makes the pages you see, ready to print.

The names of the buttons on the screen:

| In this text | Hebrew | Russian |
| --- | --- | --- |
| Open folder | פתיחת תיקייה | Открыть папку |
| Keep / Maybe / Leave out | לוקחים / בספק / לא לוקחים | Берём / Под вопросом / Не берём |
| Close-up | קטע מוגדל | Крупный фрагмент |
| Improve this photo | לתקן את התמונה הזו | Исправить это фото |
| Save album / Open album | שמירת אלבום / פתיחת אלבום | Сохранить альбом / Открыть альбом |
| Save chosen | שמירת הנבחרות | Сохранить отобранные |
| Album | אלבום | Альбом |
| Choose cover photo | בחירת תמונה לכריכה | Выбрать фото на обложку |
| Slideshow | מצגת במסך מלא | Слайды на весь экран |
| PDF: original photos | PDF: תמונות בגודל מקורי | PDF: фото в оригинале |
| PDF: album pages (A4) | PDF: עמודי אלבום (A4) | PDF: страницы альбома (A4) |

## The rules it follows

### How a photo is judged

The first rule that fits decides. *Light* is the average brightness from 0 (black) to 255 (white).

| Reason | Condition | Group |
| --- | --- | --- |
| Cannot be opened | The file is damaged. | Leave out |
| Too dark | Light under 40 and no bright parts. | Leave out |
| Overexposed | Light over 230, or more than 60% pure white. | Leave out |
| Blurred | Even the sharpest parts of the picture are blurred. | Leave out |
| Maybe not sharp | The sharpest parts are a little blurred. | Maybe |
| Face maybe blurred | A large face is found and it is blurred. | Maybe |
| Too bright | Light over 200, or more than 25% pure white. | Maybe |
| Too small | Long side under 500 pixels. | Maybe |
| Dark, will be brightened | Light under 70. | Keep |
| Small, will be enlarged | Long side under 1000 pixels. | Keep |
| Sharp and bright | Everything else. | Keep |
| A better similar photo | Almost the same picture, or a similar one taken within 5 minutes. Only the best one stays. | Leave out |

Faces are only located, to check that they are sharp. Nothing about them is stored or recognised.

### What the corrections do

Light, contrast, colour cast, noise, haze, enlarging of small photos (at most twice) and sharpening of soft
edges. These are classic filters: nothing is invented, redrawn or retouched, on faces or elsewhere.

They are applied only to copies. Untick **Save with corrections** (שמירה עם תיקונים, Сохранять с
исправлениями) to save the photos as they are.

## Languages

Pick Hebrew or Russian in the list at the top of the window. The choice is remembered.
`README.txt`, the user guide that comes with the program, is in Russian with a short part in Hebrew.

![The same folder in Russian](docs/screenshots/russian.png)

## Where it keeps its data

The chosen language and the log are in `%LOCALAPPDATA%\CreateAlbum`
(Linux: `~/.local/share/CreateAlbum`). Your albums are where you save them.

## Tests

The tests use drawn pictures only. They press the buttons of the real window; only the system file choosers
and message boxes are replaced, so that a test can answer them. GitHub Actions runs them for every pull
request and every change of `main`.

| ID | What is checked | Where |
| --- | --- | --- |
| A-01 | Selection, corrections, sharpening, PDF and saving logic | Windows, Linux |
| A-02 | A folder is sorted into the tabs, with a reason for every photo | Windows, Linux |
| A-03 | Moving photos between the tabs | Windows, Linux |
| A-04 | The large view, before and after, and the movable close-up | Windows, Linux |
| A-05 | Saving an album, opening it again, the question about unsaved changes | Windows, Linux |
| A-06 | Both PDFs, the pages and the slideshow | Windows, Linux |
| A-07 | The original photos stay unchanged | Windows, Linux |
| A-08 | Hebrew and Russian, text direction | Windows, Linux |
| A-09 | Empty folder, broken file, missing photo, Hebrew and Russian file paths | Windows, Linux |
| Cover | Choosing the cover from the same or another folder | Windows, Linux |
| A-10 | `CreateAlbum.exe` builds, passes its own check and holds no x265 | Windows |
| A-11 | The Setup file installs, starts and removes itself | Windows |
| A-12 | The Linux package installs with `apt`, starts and is removed | Linux |

"Windows" is GitHub's Windows Server, "Linux" is Ubuntu 24.04 and 26.04.

## Run from source and build

On Windows, `CreateAlbum.bat` finds Python, installs the libraries into a private environment and starts the
program. On Linux, `bash run.sh`. By hand:

```bash
pip install -r requirements.txt
python main.py
pip install -r requirements-test.txt
pytest                                    # all tests
```

A built program checks itself with `CreateAlbum.exe --selftest` (exit code 0).

**Files for other people** are built on GitHub: **Actions > Release build > Run workflow**. They appear in a
draft release, and nothing is public until you press **Publish release**. These Windows files read HEIC with
a library built without the x265 encoder.

**For your own computer**, `build.bat` runs the logic tests and builds `CreateAlbum.exe` and
`CreateAlbum.zip`; `build_installer.ps1 -Dest dist\release` then builds the Setup file and the Linux files
(it needs [Inno Setup 6](https://jrsoftware.org/isinfo.php)). A program built this way takes the ready-made
HEIC package from PyPI, which includes the x265 encoder (GPL-2.0): do not pass it on.

```text
core/        photo selection, corrections, layout, PDF, saved albums
ui/          the windows, the texts and the Dark SaaS Glass look
tests/       tests of the logic
ui_tests/    tests of the window
installer/   Windows and Linux installers
ci/          checks used by GitHub Actions
```

## What it cannot do

- Sorting can be wrong. The limits were set on sample pictures, so check the groups yourself.
- Sharpening cannot bring back detail that camera shake or missed focus has lost. Enlarging adds no detail.
- It does not recognise people and does not retouch faces.
- Videos are ignored.
- Saved copies and PDFs can keep what a photo file says about itself, such as the date and sometimes the
  place. Think about this before you send them to others.
- The Windows installer itself speaks Russian and English, not Hebrew.

## What is new in 1.2.0

- The close-up can be moved: drag the picture or the frame on the small photo, and zoom with the mouse
  wheel.
- Setup and uninstall close a running CreateAlbum, and nothing stays running after the window is closed.

### In 1.1.0

- Stronger sharpening of soft and hazy photos. It cannot bring back detail that a blurred photo has lost.
- The cover photo is chosen from thumbnails, also from another folder.
- Three ways to lose work are fixed: changes made while an album is being saved, opening a saved album as a
  folder, and saving a PDF to a full disk.
- The release files for Windows read HEIC without the x265 encoder.
- Automatic tests on Windows and Linux.

## Licence

The source code is under the [MIT licence](LICENSE).

The built program also contains Qt, OpenCV with FFmpeg, libheif, libde265 and other libraries, each under its
own licence. The list and the places to get their source code are in
[THIRD-PARTY-NOTICES.txt](THIRD-PARTY-NOTICES.txt); licence texts are in the [licenses](licenses) folder.
The Windows files of a release contain no x265. The Linux files contain no libraries; they are downloaded
from PyPI on the first start.
