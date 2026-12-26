#!/bin/bash
# CreateAlbum - launcher for Linux Mint / Ubuntu (bash run.sh).
# First run: installs what is missing (asks for your password), then makes its own
# Python environment. Later runs: just starts the program.

HERE="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
APP="$DATA/CreateAlbum"
VENV="$APP/venv"
STAMP="$APP/installed-requirements.txt"

fail() {
    echo
    echo "PROBLEM: $*"
    command -v zenity >/dev/null 2>&1 && zenity --error --no-wrap --text="$*" 2>/dev/null
    [ -t 0 ] && read -r -p "Press Enter to close..." _
    exit 1
}

need=()
if ! command -v python3 >/dev/null 2>&1; then
    need=(python3 python3-venv)
else
    python3 -c 'import ensurepip, venv' >/dev/null 2>&1 || need+=(python3-venv)
fi
# system files the window library needs: "file:package"
PATH="$PATH:/sbin:/usr/sbin"
for pair in libxcb-cursor.so.0:libxcb-cursor0 libxcb-icccm.so.4:libxcb-icccm4 \
            libxcb-keysyms.so.1:libxcb-keysyms1 libxcb-image.so.0:libxcb-image0 \
            libxcb-render-util.so.0:libxcb-render-util0 libxcb-shape.so.0:libxcb-shape0 \
            libxcb-xkb.so.1:libxcb-xkb1 libxkbcommon-x11.so.0:libxkbcommon-x11-0; do
    ldconfig -p 2>/dev/null | grep -qF "${pair%:*}" || need+=("${pair#*:}")
done

if [ ${#need[@]} -gt 0 ]; then
    [ -t 0 ] || fail "First start: open a terminal in the program folder and run:  bash run.sh"
    echo "Some system parts are missing: ${need[*]}"
    echo "They are installed once, with your password."
    sudo apt-get update
    sudo apt-get install -y "${need[@]}" || fail "Could not install: ${need[*]}"
fi

python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' >/dev/null 2>&1 ||
    fail "Python 3.10 or newer is needed (Linux Mint 21 or newer)."

mkdir -p "$APP" || fail "Cannot create the folder $APP"

prepare() {
    python3 -m venv --clear "$VENV" &&
        "$VENV/bin/python" -m pip install --quiet -r "$HERE/requirements.txt" &&
        cp "$HERE/requirements.txt" "$STAMP"
}

if ! cmp -s "$HERE/requirements.txt" "$STAMP" || ! "$VENV/bin/python" -c 'import PySide6.QtWidgets, PIL, pillow_heif, numpy, cv2, img2pdf' >/dev/null 2>&1; then
    rm -f "$STAMP"
    echo "First start: preparing the program (needs the internet, a few minutes)..."
    if [ ! -t 0 ] && command -v zenity >/dev/null 2>&1; then
        # started from the menu: show that something is happening
        prepare 2>&1 | zenity --progress --pulsate --auto-close --no-cancel \
            --title="CreateAlbum" --text="First start: downloading the libraries..." 2>/dev/null
    else
        prepare
    fi
    [ -f "$STAMP" ] || fail "Could not prepare the program. Check the internet connection and start it again."
fi

exec "$VENV/bin/python" "$HERE/main.py" "$@"
