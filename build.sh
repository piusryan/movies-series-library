#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# One-click build for the Movies & Series Library desktop app on Linux
# (tested target: Arch Linux). Produces dist/MoviesSeriesLibrary.
#
#   sudo pacman -S --needed python python-pip tk ffmpeg vlc
#   ./build.sh
#
# PyInstaller cannot cross-compile, so run this on the machine/OS you target.
# ---------------------------------------------------------------------------
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="$ROOT/src"
ENTRY="$SRC/movie_app.py"
ASSETS="$SRC/assets"
MLLIB="$ROOT/movie_library"
ICON="$ASSETS/movie.ico"
APPNAME="MoviesSeriesLibrary"
DIST="$ROOT/dist"
WORK="$ROOT/build"

echo "============================================================"
echo "  Building $APPNAME"
echo "============================================================"
echo

if [[ ! -f "$ENTRY" ]]; then
    echo "[ERROR] Entry script not found: $ENTRY" >&2
    exit 1
fi
if [[ ! -f "$ICON" ]]; then
    echo "[ERROR] Icon not found: $ICON" >&2
    exit 1
fi

# Prefer a project virtualenv so we never touch system Python (PEP 668).
VENV="$ROOT/.venv"
if [[ ! -x "$VENV/bin/python" ]]; then
    echo "[1/4] Creating virtualenv (.venv)..."
    python -m venv "$VENV"
fi
# shellcheck disable=SC1091
source "$VENV/bin/activate"

echo "[2/4] Installing dependencies..."
python -m pip install --disable-pip-version-check --quiet --upgrade pip
python -m pip install --disable-pip-version-check --quiet \
    pyinstaller customtkinter pillow python-dotenv requests imageio-ffmpeg

echo "[3/4] Packaging application (this can take a few minutes)..."
rm -rf "$DIST" "$WORK"
python -m PyInstaller \
    --noconfirm \
    --clean \
    --onefile \
    --windowed \
    --name "$APPNAME" \
    --icon "$ICON" \
    --distpath "$DIST" \
    --workpath "$WORK" \
    --specpath "$WORK" \
    --collect-all customtkinter \
    --collect-all imageio_ffmpeg \
    --hidden-import scanner \
    --exclude-module torch \
    --exclude-module tensorflow \
    --exclude-module keras \
    --exclude-module matplotlib \
    --exclude-module pandas \
    --exclude-module scipy \
    --exclude-module numpy \
    --exclude-module sympy \
    --exclude-module sklearn \
    --exclude-module skimage \
    --exclude-module cv2 \
    --exclude-module IPython \
    --exclude-module jedi \
    --exclude-module parso \
    --add-data "$ASSETS:assets" \
    --paths "$SRC" \
    --paths "$MLLIB" \
    "$ENTRY"

echo "[4/4] Verifying output..."
if [[ ! -f "$DIST/$APPNAME" ]]; then
    echo "[ERROR] Build finished but $DIST/$APPNAME was not found." >&2
    exit 1
fi

# Ship the already-scanned library next to the binary so it opens populated.
if [[ -d "$ROOT/movie_library/data" ]]; then
    mkdir -p "$DIST/data"
    cp -r "$ROOT/movie_library/data/." "$DIST/data/"
    echo "[OK] Bundled existing library database and covers."
fi

chmod +x "$DIST/$APPNAME" || true

echo
echo "============================================================"
echo "  BUILD SUCCESSFUL"
echo "============================================================"
echo "  Executable : $DIST/$APPNAME"
echo "  Icon       : $ICON"
echo
echo "  Run it:  $DIST/$APPNAME"
echo "============================================================"
