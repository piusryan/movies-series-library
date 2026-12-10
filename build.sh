#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# One-click build for the Movies & Series Library desktop app on Linux
# (tested target: Arch Linux). Produces dist/MoviesSeriesLibrary.
#
#   sudo pacman -S --needed python python-pip ffmpeg vlc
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

# Use the system Python directly (no virtualenv).
PYTHON="$(command -v python3 || command -v python || true)"
if [[ -z "$PYTHON" ]]; then
    echo "[ERROR] Python not found. Install it first, e.g.: sudo pacman -S python python-pip" >&2
    exit 1
fi

echo "[1/3] Installing dependencies..."
DEPS=(pyinstaller PySide6 pillow python-dotenv requests imageio-ffmpeg)
if ! "$PYTHON" -m pip install --disable-pip-version-check --quiet "${DEPS[@]}"; then
    echo "[WARN] pip refused the system install (externally-managed environment?), retrying with --user..." >&2
    if ! "$PYTHON" -m pip install --user --disable-pip-version-check --quiet "${DEPS[@]}"; then
        echo "[WARN] --user also refused, retrying with --break-system-packages (Arch/PEP 668)..." >&2
        "$PYTHON" -m pip install --break-system-packages --disable-pip-version-check --quiet "${DEPS[@]}" || {
            echo "[ERROR] Failed to install dependencies. Install them with your package manager or pip." >&2
            exit 1
        }
    fi
fi

echo "[2/3] Packaging application (this can take a few minutes)..."
rm -rf "$DIST" "$WORK"
"$PYTHON" -m PyInstaller \
    --noconfirm \
    --clean \
    --onefile \
    --windowed \
    --name "$APPNAME" \
    --icon "$ICON" \
    --distpath "$DIST" \
    --workpath "$WORK" \
    --specpath "$WORK" \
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

echo "[3/3] Verifying output..."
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
