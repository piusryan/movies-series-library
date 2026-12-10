"""
Movies & Series Library - Netflix-style desktop UI (PySide6 / Qt).

Visual layer over ``movie_library/scanner.py``:
  * 16:9 landscape cards (backdrops / video frames), never posters
  * a tree sidebar to navigate  Movies > genre, Series > show > season, Folders
  * metadata (genres / rating / synopsis) pulled from .env APIs (TMDB/OMDb)
    with Groq AI genre-tagging as a fallback
  * playback always goes through VLC when it is installed

This is the Qt re-implementation of the original CustomTkinter UI.  Qt gives
us genuine GPU compositing, so the intro logo, hover transitions and the
maximise / restore motion are animated with ``QPropertyAnimation`` instead of
hand-rolled ``after()`` loops.

The scanner backend (``movie_library/scanner.py``) is shared verbatim with the
Tk build; only this presentation layer changed.
"""

import os
import sys
import math
import json
import time
import secrets
import threading
import subprocess
import webbrowser
from pathlib import Path
from urllib.parse import quote_plus, unquote, urlparse

from PIL import Image, ImageFilter, ImageEnhance, ImageDraw, ImageFont

from PySide6.QtCore import (
    Qt, QTimer, QObject, QEvent, QRect, QSize, QPoint, QPointF, QRectF,
    QPropertyAnimation, QEasingCurve, Signal, Property,
)
from PySide6.QtGui import (
    QIcon, QPixmap, QImage, QColor, QPainter, QFont, QPen, QBrush, QAction,
    QPolygonF, QGuiApplication, QFontDatabase, QCursor,
)
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QFrame, QLabel, QPushButton, QLineEdit,
    QScrollArea, QVBoxLayout, QHBoxLayout, QGridLayout, QLayout, QSizePolicy,
    QSlider, QProgressBar, QCheckBox, QDialog, QFileDialog, QMessageBox, QMenu,
    QGraphicsOpacityEffect, QStackedWidget,
)

# ---------------------------------------------------------------------------
# locate + import the scanner backend
# ---------------------------------------------------------------------------
APP_DIR = Path(__file__).resolve().parent
ROOT = APP_DIR.parent
for _cand in (ROOT / "movie_library", APP_DIR):
    if _cand.exists() and str(_cand) not in sys.path:
        sys.path.insert(0, str(_cand))

import scanner  # noqa: E402

ASSETS = APP_DIR / "assets"

# ---------------------------------------------------------------------------
# themes (next-gen palette - Netflix-inspired, never a clone)
# ---------------------------------------------------------------------------
THEMES = {
    "dark": {
        "BG": "#0a0a10", "PANEL": "#0f0f17", "SIDEBAR": "#0c0c13",
        "CARD": "#15151f", "CARD2": "#1e1e2b", "LINE": "#272736",
        "TEXT": "#eef0f7", "MUTED": "#9c9cb0", "SUBTLE": "#5f5f70",
        "ACCENT": "#7c6cff", "ACCENT_HI": "#9d90ff", "ACCENT_SOFT": "#191634",
        "ACCENT2": "#22d3ee", "ACCENT2_HI": "#5fe3f7", "ACCENT2_SOFT": "#0a2a31",
        "DANGER": "#ff5c6c", "CLOSE_HI": "#e01224",
        "TOPBAR": "#0b0b12", "NAVBAR": "#0d0d15", "NAV_HOVER": "#17171f",
        "NAV_M_ACTIVE": "#1c1832", "NAV_S_ACTIVE": "#0c2832", "NAV_N_ACTIVE": "#1a1a24",
        "SEARCH": "#141420", "BTN2": "#3a3a42", "BTN2_HI": "#4a4a52",
        "ACCENT_RGB": (124, 108, 255), "ACCENT2_RGB": (34, 211, 238),
    },
    "light": {
        "BG": "#f3f4fa", "PANEL": "#ffffff", "SIDEBAR": "#eceef7",
        "CARD": "#ffffff", "CARD2": "#eceef7", "LINE": "#d5d9e6",
        "TEXT": "#171922", "MUTED": "#565b6e", "SUBTLE": "#8a8fa3",
        "ACCENT": "#6a5cff", "ACCENT_HI": "#8a7dff", "ACCENT_SOFT": "#e9e5ff",
        "ACCENT2": "#0e93b0", "ACCENT2_HI": "#22b7d6", "ACCENT2_SOFT": "#d8f4fb",
        "DANGER": "#e23b4d", "CLOSE_HI": "#e01224",
        "TOPBAR": "#ffffff", "NAVBAR": "#f7f8fd", "NAV_HOVER": "#e7eaf4",
        "NAV_M_ACTIVE": "#e9e5ff", "NAV_S_ACTIVE": "#d8f4fb", "NAV_N_ACTIVE": "#e7eaf4",
        "SEARCH": "#ffffff", "BTN2": "#dfe3ee", "BTN2_HI": "#cdd3e4",
        "ACCENT_RGB": (106, 92, 255), "ACCENT2_RGB": (14, 147, 176),
    },
    "aqua": {
        "BG": "#04141c", "PANEL": "#07202b", "SIDEBAR": "#051920",
        "CARD": "#0a2833", "CARD2": "#0f3644", "LINE": "#15404f",
        "TEXT": "#e6fbff", "MUTED": "#8fc3d3", "SUBTLE": "#5d8b9b",
        "ACCENT": "#22d3ee", "ACCENT_HI": "#5fe3f7", "ACCENT_SOFT": "#0a2a31",
        "ACCENT2": "#3b82f6", "ACCENT2_HI": "#60a5fa", "ACCENT2_SOFT": "#0c2740",
        "DANGER": "#ff6b7d", "CLOSE_HI": "#e01224",
        "TOPBAR": "#03121a", "NAVBAR": "#051a22", "NAV_HOVER": "#0c2b36",
        "NAV_M_ACTIVE": "#0c2832", "NAV_S_ACTIVE": "#0c2740", "NAV_N_ACTIVE": "#0a2430",
        "SEARCH": "#082028", "BTN2": "#0e3441", "BTN2_HI": "#14424f",
        "ACCENT_RGB": (34, 211, 238), "ACCENT2_RGB": (59, 130, 246),
    },
    "glow": {
        "BG": "#0a0410", "PANEL": "#140a20", "SIDEBAR": "#10061a",
        "CARD": "#1c0e2e", "CARD2": "#2a1240", "LINE": "#3a1a55",
        "TEXT": "#f6ecff", "MUTED": "#b79cd6", "SUBTLE": "#7d5fa0",
        "ACCENT": "#ff5cf4", "ACCENT_HI": "#ff8dfa", "ACCENT_SOFT": "#2a0b33",
        "ACCENT2": "#22ffd0", "ACCENT2_HI": "#7dffe6", "ACCENT2_SOFT": "#04302a",
        "DANGER": "#ff5470", "CLOSE_HI": "#ff2d55",
        "TOPBAR": "#08030e", "NAVBAR": "#0d0518", "NAV_HOVER": "#22103a",
        "NAV_M_ACTIVE": "#2a0b33", "NAV_S_ACTIVE": "#04302a", "NAV_N_ACTIVE": "#211034",
        "SEARCH": "#1a0a2a", "BTN2": "#33124a", "BTN2_HI": "#47205f",
        "ACCENT_RGB": (255, 92, 244), "ACCENT2_RGB": (34, 255, 208),
    },
}
THEME_LABELS = [("dark", "Dark"), ("light", "Light"), ("aqua", "Aqua Blue"), ("glow", "Glow")]

if os.name == "nt":
    HEAD_FAMS = ["Bahnschrift", "Segoe UI Semibold", "Segoe UI", "Arial"]
    BODY_FAMS = ["Segoe UI", "Arial"]
    MONO_FAMS = ["Consolas", "Cascadia Mono", "Courier New"]
elif sys.platform == "darwin":
    HEAD_FAMS = ["Helvetica Neue", "Helvetica", "Arial"]
    BODY_FAMS = ["Helvetica", "Helvetica Neue", "Arial"]
    MONO_FAMS = ["Menlo", "Monaco", "Courier New"]
else:
    # Linux / Arch: DejaVu ships with virtually every distro; Qt falls back
    # gracefully if a family is missing.
    HEAD_FAMS = ["DejaVu Sans", "Noto Sans", "Cantarell", "Arial"]
    BODY_FAMS = ["DejaVu Sans", "Noto Sans", "Cantarell", "Arial"]
    MONO_FAMS = ["DejaVu Sans Mono", "Noto Sans Mono", "Monospace"]

HEAD, BODY, MONO = HEAD_FAMS[0], BODY_FAMS[0], MONO_FAMS[0]

# display defaults - every one of these is adjustable from the Settings panel
CARD_W, CARD_H = 360, 210          # bigger, slightly rectangular card
CARD_GAP = 16
HERO_H = 340
UPSCALE = 1.0                      # render quality multiplier (100% = 1.0)
MAX_COLS = 0                       # 0 = auto

DEFAULT_SETTINGS = {
    "theme": "dark",
    "card_w": CARD_W, "card_h": CARD_H, "card_gap": CARD_GAP,
    "hero_h": HERO_H, "upscale": UPSCALE, "max_cols": MAX_COLS,
    "vlc_path": "",
    # player behaviour
    "vlc_one_instance": True,
    "vlc_resume": True,
    "vlc_http_port": 47913,
    "vlc_http_password": "",
}
# keep settings next to the .exe when frozen, otherwise beside the source
_SETTINGS_DIR = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else APP_DIR
SETTINGS_PATH = _SETTINGS_DIR / "settings.json"

# placeholders so the module always has these names bound
BG = PANEL = SIDEBAR = CARD = CARD2 = LINE = ""
TEXT = MUTED = SUBTLE = ACCENT = ACCENT_HI = ACCENT_SOFT = ""
ACCENT2 = ACCENT2_HI = ACCENT2_SOFT = DANGER = CLOSE_HI = ""
TOPBAR = NAVBAR = NAV_HOVER = NAV_M_ACTIVE = NAV_S_ACTIVE = NAV_N_ACTIVE = ""
SEARCH = BTN2 = BTN2_HI = ""
ACCENT_RGB = ACCENT2_RGB = (0, 0, 0)


def apply_theme(name):
    """Rebind every palette global to the chosen theme (runtime switch)."""
    t = THEMES.get(name) or THEMES["dark"]
    g = globals()
    for k, v in t.items():
        g[k] = v


def apply_display(s):
    """Rebind the card / layout globals from a settings dict."""
    global CARD_W, CARD_H, CARD_GAP, HERO_H, UPSCALE, MAX_COLS
    CARD_W = int(s.get("card_w", CARD_W))
    CARD_H = int(s.get("card_h", CARD_H))
    CARD_GAP = int(s.get("card_gap", CARD_GAP))
    HERO_H = int(s.get("hero_h", HERO_H))
    UPSCALE = max(1.0, float(s.get("upscale", 1.0)))
    MAX_COLS = int(s.get("max_cols", 0))


def _hex_rgb(c):
    c = str(c).lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def _lerp_color(a, b, t):
    """Blend two hex colours; ``t`` runs 0.0 (a) -> 1.0 (b)."""
    t = max(0.0, min(1.0, float(t)))
    ar, ag, ab = _hex_rgb(a)
    br, bg, bb = _hex_rgb(b)
    return "#%02x%02x%02x" % (int(ar + (br - ar) * t),
                              int(ag + (bg - ag) * t),
                              int(ab + (bb - ab) * t))


def _ease_out_cubic(t):
    t = max(0.0, min(1.0, float(t)))
    return 1 - (1 - t) ** 3


def _ease_in_out(t):
    t = max(0.0, min(1.0, float(t)))
    return 0.5 - 0.5 * math.cos(math.pi * t)


def _qcolor(c):
    return c if isinstance(c, QColor) else QColor(c)


def _qlerp(a, b, t):
    """QColor lerp counterpart of :func:`_lerp_color`."""
    t = max(0.0, min(1.0, float(t)))
    a, b = _qcolor(a), _qcolor(b)
    return QColor(int(a.red() + (b.red() - a.red()) * t),
                  int(a.green() + (b.green() - a.green()) * t),
                  int(a.blue() + (b.blue() - a.blue()) * t))


def load_app_settings():
    data = {}
    try:
        if SETTINGS_PATH.exists():
            data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    except Exception:
        data = {}
    merged = dict(DEFAULT_SETTINGS)
    if isinstance(data, dict):
        merged.update({k: v for k, v in data.items() if k in DEFAULT_SETTINGS})
    return merged


def save_app_settings(s):
    try:
        SETTINGS_PATH.write_text(json.dumps(s, indent=2), encoding="utf-8")
    except Exception:
        pass


def ensure_vlc_password(s):
    """Make sure a loopback-only password exists for VLC's http interface."""
    if not s.get("vlc_http_password"):
        s["vlc_http_password"] = secrets.token_hex(12)
        save_app_settings(s)
    return s


def playback_options(s):
    """Pick the VLC options out of a settings dict."""
    try:
        port = int(s.get("vlc_http_port") or 47913)
    except Exception:
        port = 47913
    if not (1 <= port <= 65535):
        port = 47913
    return {
        "one_instance": bool(s.get("vlc_one_instance", True)),
        "resume": bool(s.get("vlc_resume", True)),
        "http_port": port,
        "http_password": s.get("vlc_http_password", ""),
    }


apply_theme("dark")
apply_display(DEFAULT_SETTINGS)


def F(size, weight="normal", family=None):
    """Build a QFont; ``family`` may be a fallback list (defaults to BODY)."""
    f = QFont()
    if isinstance(family, (list, tuple)):
        f.setFamilies(list(family))
    elif family:
        f.setFamilies([family])
    else:
        f.setFamilies(list(BODY_FAMS))
    f.setPointSizeF(float(size))
    w = str(weight).lower()
    if w in ("bold", "semibold", "demibold", "black"):
        f.setBold(True)
    return f


def fmt_dur(minutes):
    try:
        m = float(minutes or 0)
    except Exception:
        return ""
    if m <= 0:
        return ""
    h, mm = divmod(int(round(m)), 60)
    return f"{mm}m" if h <= 0 else f"{h}h {mm:02d}m"


def fmt_size(n):
    try:
        n = float(n or 0)
    except Exception:
        return ""
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.2f} {unit}"
        n /= 1024
    return ""


def _gradient(w, h, c1, c2, horizontal=False):
    base = Image.new("RGB", (max(1, int(w)), max(1, int(h))), c1)
    W, H = base.size
    px = base.load()
    r1, g1, b1 = c1
    r2, g2, b2 = c2
    if horizontal:
        for x in range(W):
            t = x / max(1, W - 1)
            col = (int(r1 + (r2 - r1) * t), int(g1 + (g2 - g1) * t), int(b1 + (b2 - b1) * t))
            for y in range(H):
                px[x, y] = col
    else:
        for y in range(H):
            t = y / max(1, H - 1)
            col = (int(r1 + (r2 - r1) * t), int(g1 + (g2 - g1) * t), int(b1 + (b2 - b1) * t))
            for x in range(W):
                px[x, y] = col
    return base


def _font(size, bold=False):
    """A PIL font for the text that is composited straight into the artwork."""
    names = ("arialbd.ttf", "seguisb.ttf", "DejaVuSans-Bold.ttf") if bold else \
            ("arial.ttf", "segoeui.ttf", "DejaVuSans.ttf")
    for n in names:
        try:
            return ImageFont.truetype(n, size)
        except Exception:
            continue
    return ImageFont.load_default()


def pil_to_pixmap(im):
    """Convert a PIL image to a QPixmap (BGRA so alpha survives)."""
    if im.mode != "RGBA":
        im = im.convert("RGBA")
    data = im.tobytes("raw", "BGRA")
    qim = QImage(data, im.width, im.height, im.width * 4, QImage.Format_ARGB32)
    return QPixmap.fromImage(qim.copy())


WEB_SITES = [
    ("IMDb", "https://www.imdb.com/find/?q={q}"),
    ("TMDb", "https://www.themoviedb.org/search?query={q}"),
    ("JustWatch", "https://www.justwatch.com/us/search?q={q}"),
    ("Trailer (YouTube)", "https://www.youtube.com/results?search_query={q}+official+trailer"),
    ("Google", "https://www.google.com/search?q={q}+watch+online"),
]


def open_site(url, title, year):
    q = quote_plus(f"{title} {year}".strip() if year else title)
    try:
        webbrowser.open(url.format(q=q))
    except Exception:
        pass


def open_folder(path):
    p = Path(path)
    target = p.parent if p.is_file() else p
    if not target.exists():
        return False, "Folder not found"
    try:
        if os.name == "nt":
            os.startfile(str(target))
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(target)])
        else:
            subprocess.Popen(["xdg-open", str(target)],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True, "Opened"
    except Exception as e:
        return False, str(e)


def clear_layout(layout):
    """Recursively empty a layout, deleting every widget it owns."""
    while layout.count():
        item = layout.takeAt(0)
        w = item.widget()
        if w is not None:
            w.setParent(None)
            w.deleteLater()
            continue
        sub = item.layout()
        if sub is not None:
            clear_layout(sub)
            sub.deleteLater()


def app_qss():
    """Global stylesheet - scrollbars, menus, sliders, inputs, progress."""
    return f"""
    QWidget {{ color: {TEXT}; }}
    QMainWindow, QWidget#root {{ background: {BG}; }}
    QFrame#topbar {{ background: {TOPBAR}; }}
    QFrame#navbar {{ background: {NAVBAR}; }}
    QFrame#body {{ background: {BG}; }}
    QFrame#sidebar {{ background: {SIDEBAR}; }}
    QFrame#mainArea {{ background: {BG}; }}
    QFrame#hline {{ background: {LINE}; }}
    QScrollArea {{ border: none; background: transparent; }}
    QScrollArea > QWidget > QWidget {{ background: transparent; }}
    QScrollBar:vertical {{ background: transparent; width: 12px; margin: 2px; }}
    QScrollBar::handle:vertical {{ background: {CARD2}; border-radius: 5px; min-height: 34px; }}
    QScrollBar::handle:vertical:hover {{ background: {LINE}; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
    QScrollBar:horizontal {{ background: transparent; height: 10px; }}
    QScrollBar::handle:horizontal {{ background: {CARD2}; border-radius: 5px; }}
    QLineEdit {{ background: {SEARCH}; border: 1px solid {LINE}; border-radius: 10px;
                 padding: 6px 10px; color: {TEXT}; selection-background-color: {ACCENT}; }}
    QLineEdit:focus {{ border: 1px solid {ACCENT}; }}
    QMenu {{ background: {CARD2}; color: {TEXT}; border: 1px solid {LINE};
             border-radius: 10px; padding: 6px; }}
    QMenu::item {{ padding: 7px 24px 7px 16px; border-radius: 7px; }}
    QMenu::item:selected {{ background: {ACCENT}; color: #ffffff; }}
    QMenu::separator {{ height: 1px; background: {LINE}; margin: 6px 10px; }}
    QToolTip {{ background: {CARD2}; color: {TEXT}; border: 1px solid {LINE}; padding: 4px 8px; }}
    QSlider::groove:horizontal {{ height: 6px; background: {LINE}; border-radius: 3px; }}
    QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: 3px; }}
    QSlider::handle:horizontal {{ background: {ACCENT_HI}; width: 16px; margin: -6px 0;
                                  border-radius: 8px; }}
    QProgressBar {{ background: {CARD}; border: none; border-radius: 3px; text-align: center; }}
    QProgressBar::chunk {{ background: {ACCENT}; border-radius: 3px; }}
    QCheckBox {{ color: {TEXT}; spacing: 10px; }}
    QCheckBox::indicator {{ width: 38px; height: 20px; border-radius: 10px; background: {LINE}; }}
    QCheckBox::indicator:checked {{ background: {ACCENT}; }}
    """


# ===========================================================================
# Small building blocks
# ===========================================================================
class FlowLayout(QLayout):
    """Wrapping layout used by the genre chip strip."""

    def __init__(self, parent=None, margin=0, spacing=8):
        super().__init__(parent)
        self._items = []
        self.setContentsMargins(margin, margin, margin, margin)
        self.setSpacing(spacing)

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, i):
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientations(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return self._do_layout(QRect(0, 0, w, 0), True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._do_layout(rect, False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        s = QSize()
        for it in self._items:
            s = s.expandedTo(it.minimumSize())
        m = self.contentsMargins()
        return s + QSize(m.left() + m.right(), m.top() + m.bottom())

    def _do_layout(self, rect, test):
        m = self.contentsMargins()
        eff = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        x, y, line_h = eff.x(), eff.y(), 0
        for it in self._items:
            hint = it.sizeHint()
            nx = x + hint.width()
            if nx > eff.right() and line_h > 0:
                x = eff.x()
                y += line_h + self.spacing()
                nx = x + hint.width()
                line_h = 0
            if not test:
                it.setGeometry(QRect(QPoint(x, y), hint))
            x = nx + self.spacing()
            line_h = max(line_h, hint.height())
        return y + line_h - rect.y() + m.bottom()


class DrawLabel(QLabel):
    """A QLabel whose paint callback re-runs (debounced) on every resize."""

    def __init__(self, draw, delay=90, parent=None):
        super().__init__(parent)
        self._draw = draw
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(delay)
        self._timer.timeout.connect(self._draw)
        self.setMinimumHeight(HERO_H)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._timer.start()

    def kick(self, delay=10):
        self._timer.start(delay)


class IntroOverlay(QWidget):
    """Full-window Netflix-style logo reveal.

    Custom-painted so the badge zoom, colour sweep and progress creep are all
    just a couple of animated float properties - glossing along at the
    compositor's refresh rate instead of a Python ``after()`` loop.
    """

    def __init__(self, parent, accent, accent2, accent2_hi):
        super().__init__(parent)
        self._reveal = 0.0
        self._prog = 0.0
        self._accent = _qcolor(accent)
        self._accent2 = _qcolor(accent2)
        self._accent2_hi = _qcolor(accent2_hi)
        self._bg = QColor("#050508")
        self.setAttribute(Qt.WA_StyledBackground, False)

    # ---- animated properties ------------------------------------------
    def get_reveal(self):
        return self._reveal

    def set_reveal(self, v):
        self._reveal = float(v)
        self.update()

    def get_prog(self):
        return self._prog

    def set_prog(self, v):
        self._prog = float(v)
        self.update()

    reveal = Property(float, get_reveal, set_reveal)
    prog = Property(float, get_prog, set_prog)

    # ---- painting ------------------------------------------------------
    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.TextAntialiasing, True)
        w, h = self.width(), self.height()
        p.fillRect(0, 0, w, h, self._bg)

        t = self._reveal
        cx = w / 2.0
        badge_size = 44 + t * 32
        by = h / 2.0 - 108

        # badge ---------------------------------------------------------
        rect = QRectF(cx - badge_size / 2, by - badge_size / 2, badge_size, badge_size)
        radius = 12 + t * 9
        p.setBrush(QBrush(self._accent))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(rect, radius, radius)
        s = badge_size
        tri = QPolygonF([
            QPointF(cx - s * 0.13, by - s * 0.19),
            QPointF(cx - s * 0.13, by + s * 0.19),
            QPointF(cx + s * 0.21, by),
        ])
        p.setBrush(QBrush(QColor("#ffffff")))
        p.drawPolygon(tri)

        # wordmark (scales up + sweeps bg -> accent -> white) -----------
        if t < 0.55:
            col = _qlerp(self._bg, self._accent, t / 0.55)
        else:
            col = _qlerp(self._accent, QColor("#f4f4f8"), (t - 0.55) / 0.45)
        title_y = by + badge_size / 2 + 46
        f = QFont()
        f.setFamilies(list(HEAD_FAMS))
        f.setPixelSize(max(8, int(20 + t * 40)))
        f.setBold(True)
        p.setFont(f)
        p.setPen(QPen(col))
        p.drawText(QRectF(0, title_y - 34, w, 60), Qt.AlignHCenter | Qt.AlignVCenter,
                   "MOVIES & SERIES")

        # accent rule ---------------------------------------------------
        rule_w = t * 300
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(self._accent))
        p.drawRoundedRect(QRectF(cx - rule_w / 2, title_y + 34, rule_w, 3), 1.5, 1.5)

        # subtitle ------------------------------------------------------
        sub_col = _qlerp(self._bg, self._accent2, max(0.0, (t - 0.4) / 0.6))
        fs = QFont()
        fs.setFamilies(list(MONO_FAMS))
        fs.setPixelSize(13)
        fs.setBold(True)
        p.setFont(fs)
        p.setPen(QPen(sub_col))
        p.drawText(QRectF(0, title_y + 50, w, 26), Qt.AlignHCenter | Qt.AlignVCenter,
                   "YOUR PERSONAL LIBRARY")

        # progress bar --------------------------------------------------
        bar_w, bar_h = 260, 4
        bar = QRectF(cx - bar_w / 2, title_y + 100, bar_w, bar_h)
        p.setBrush(QBrush(QColor("#16161f")))
        p.drawRoundedRect(bar, 2, 2)
        fill = max(0.0, min(1.0, self._prog)) * bar_w
        if fill > 0:
            p.setBrush(QBrush(_qlerp(self._accent, self._accent2_hi, min(1.0, self._prog))))
            p.drawRoundedRect(QRectF(bar.x(), bar.y(), fill, bar_h), 2, 2)


class NavRow(QFrame):
    """One clickable row in the sidebar tree (header or leaf)."""

    def __init__(self, app, iid, text, count=None, tint="neutral",
                 indent=0, icon=None, header=False, open_=True):
        super().__init__()
        self.app = app
        self.iid = iid
        self.tint = tint
        self.header = header
        self.is_open = open_
        self._hover = False
        self._active = False
        self.setObjectName("navRow")
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(40 if header else 34)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(8 + indent * 16, 0, 12, 0)
        lay.setSpacing(7)

        self.chev = None
        self.bar = None
        self.ico = None
        if header:
            self.chev = QLabel("\u25be" if open_ else "\u25b8")
            self.chev.setFixedWidth(16)
            self.chev.setFont(F(12, family=MONO_FAMS))
            lay.addWidget(self.chev)
        else:
            self.bar = QFrame()
            self.bar.setFixedSize(3, 16)
            lay.addWidget(self.bar)
        if icon:
            self.ico = QLabel(icon)
            self.ico.setFixedWidth(22)
            self.ico.setFont(F(13))
            lay.addWidget(self.ico)

        self.lbl = QLabel(text)
        self.lbl.setFont(F(13, "bold") if header else F(11))
        lay.addWidget(self.lbl, 1)

        self.cnt = QLabel("" if count is None else str(count))
        self.cnt.setFont(F(10 if header else 9, family=MONO_FAMS))
        lay.addWidget(self.cnt)

        for w in (self.lbl, self.cnt, self.ico, self.chev, self.bar):
            if w is not None:
                w.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._apply_style()

    # ---- interaction ---------------------------------------------------
    def enterEvent(self, e):
        self._hover = True
        self._apply_style()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover = False
        self._apply_style()
        super().leaveEvent(e)

    def mousePressEvent(self, ev):
        if ev.button() != Qt.LeftButton:
            return super().mousePressEvent(ev)
        if self.header and self.chev is not None:
            if self.chev.geometry().contains(ev.position().toPoint()):
                self.app._set_open(self.iid, not self.is_open)
                return
        self.app._choose(self.iid)

    # ---- styling -------------------------------------------------------
    def set_active(self, active):
        self._active = bool(active)
        self._apply_style()

    def set_open(self, open_):
        self.is_open = bool(open_)
        if self.chev is not None:
            self.chev.setText("\u25be" if self.is_open else "\u25b8")

    def _apply_style(self):
        fill = {"movie": NAV_M_ACTIVE, "series": NAV_S_ACTIVE}.get(self.tint, NAV_N_ACTIVE)
        accent = {"movie": ACCENT, "series": ACCENT2}.get(self.tint, ACCENT_HI)
        if self._active:
            bg, fg, sub = fill, accent, accent
        elif self._hover:
            bg, fg, sub = NAV_HOVER, MUTED, SUBTLE
        else:
            bg = "transparent"
            fg = TEXT if self.header else MUTED
            sub = SUBTLE
        self.setStyleSheet(f"QFrame#navRow {{ background: {bg}; border-radius: 9px; }}")
        self.lbl.setStyleSheet(f"color: {fg}; background: transparent;")
        self.cnt.setStyleSheet(f"color: {sub}; background: transparent;")
        if self.ico is not None:
            self.ico.setStyleSheet(f"color: {fg}; background: transparent;")
        if self.chev is not None:
            self.chev.setStyleSheet(
                f"color: {accent if self._active else SUBTLE}; background: transparent;")
        if self.bar is not None:
            self.bar.setStyleSheet(
                f"background: {accent if self._active else 'transparent'}; border-radius: 2px;")


class Card(QFrame):
    """A 16:9 artwork tile with a hover PLAY overlay.

    Single click opens the detail overlay, double click plays. The detail
    timer is deferred so a double click doesn't also pop the overlay.
    """

    def __init__(self, app, item, kind):
        super().__init__()
        self.app = app
        self.item = item
        self.kind = kind
        self._border = ACCENT if kind == "movie" else ACCENT2
        self._pending = None
        self._suppress_until = 0.0

        self.setObjectName("card")
        self.setFixedSize(CARD_W + 4, CARD_H + 4)
        self.setCursor(Qt.PointingHandCursor)

        self.img = QLabel(self)
        self.img.setPixmap(app._card_image(item, kind))
        self.img.setFixedSize(CARD_W, CARD_H)
        self.img.move(2, 2)
        self.img.setAttribute(Qt.WA_TransparentForMouseEvents, True)

        self.play = QPushButton("\u25b6  PLAY", self)
        self.play.setCursor(Qt.PointingHandCursor)
        self.play.setFont(F(11, "bold"))
        self.play.setFixedSize(CARD_W - 60, 40)
        self.play.move(30, int(CARD_H * 0.5) - 20)
        self.play.clicked.connect(
            lambda: app.play_path(app._primary_path(item, kind)))
        color = ACCENT if kind == "movie" else ACCENT2
        color_hi = ACCENT_HI if kind == "movie" else ACCENT2_HI
        self.play.setStyleSheet(
            f"QPushButton {{ background: {color}; color: #ffffff; border: none;"
            f" border-radius: 8px; }}"
            f"QPushButton:hover {{ background: {color_hi}; }}")
        self._eff = QGraphicsOpacityEffect(self.play)
        self._eff.setOpacity(0.0)
        self.play.setGraphicsEffect(self._eff)
        self.play.hide()

        self._anim = QPropertyAnimation(self._eff, b"opacity", self)
        self._anim.setDuration(160)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.finished.connect(self._after_fade)

        self._set_border(BG)

    # ---- border --------------------------------------------------------
    def _set_border(self, color):
        self.setStyleSheet(
            f"QFrame#card {{ background: {CARD}; border: 1px solid {color};"
            f" border-radius: 14px; }}")

    # ---- hover ---------------------------------------------------------
    def enterEvent(self, e):
        self._set_border(self._border)
        self.play.show()
        self.play.raise_()
        self._anim.stop()
        self._anim.setStartValue(self._eff.opacity())
        self._anim.setEndValue(1.0)
        self._anim.start()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._set_border(BG)
        self._anim.stop()
        self._anim.setStartValue(self._eff.opacity())
        self._anim.setEndValue(0.0)
        self._anim.start()
        super().leaveEvent(e)

    def _after_fade(self):
        if self._eff.opacity() <= 0.01:
            self.play.hide()

    # ---- clicks --------------------------------------------------------
    def mousePressEvent(self, ev):
        if ev.button() != Qt.LeftButton:
            return super().mousePressEvent(ev)
        if time.monotonic() < self._suppress_until:
            return
        if self._pending is not None:
            self._pending.stop()
        self._pending = QTimer(self)
        self._pending.setSingleShot(True)
        self._pending.setInterval(230)
        self._pending.timeout.connect(self._show_details)
        self._pending.start()

    def mouseDoubleClickEvent(self, ev):
        if ev.button() != Qt.LeftButton:
            return super().mouseDoubleClickEvent(ev)
        self._suppress_until = time.monotonic() + 0.4
        if self._pending is not None:
            self._pending.stop()
            self._pending = None
        self.app.play_path(self.app._primary_path(self.item, self.kind))

    def _show_details(self):
        self._pending = None
        self.app.open_detail(self.item, self.kind)

    def contextMenuEvent(self, ev):
        self.app._menu(ev.globalPos(), self.item, self.kind)


class TitleBar(QFrame):
    """Top bar that doubles as the drag handle for the frameless window."""

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.setObjectName("topbar")
        self.setFixedHeight(64)

    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton and self.app._custom_chrome:
            if not self.app._maximized:
                wh = self.window().windowHandle()
                if wh is not None:
                    wh.startSystemMove()
            return
        super().mousePressEvent(ev)

    def mouseDoubleClickEvent(self, ev):
        self.app._toggle_maximize()


# ===========================================================================
# App
# ===========================================================================
class App(QMainWindow):
    progress_sig = Signal(str, object)
    scan_done_sig = Signal(object)

    def __init__(self):
        super().__init__()
        self.settings = ensure_vlc_password(load_app_settings())
        apply_theme(self.settings.get("theme", "dark"))
        apply_display(self.settings)
        scanner.set_vlc_path(self.settings.get("vlc_path", ""))

        self.setWindowTitle("Movies & Series Library")
        self.resize(1400, 880)
        self.setMinimumSize(1080, 700)

        self.db = scanner.load() or scanner.empty_db()
        self.filter = ("all",)
        self.use_vlc = bool(scanner.vlc_exe())
        self._scanning = False

        self._img_cache = {}
        self._last_cols = None
        self._maximized = False
        self._normal_geo = None
        self._geo_anim = None
        self._intro = None
        self._intro_ready = False
        self._detail = None
        self._settings_win = None
        self._nav_rows = {}
        self._nav_children = {}
        self._nav_open = {}
        # Custom frameless chrome is only reliable on Windows. On Linux/macOS
        # (X11, Wayland, Aqua) keep native window decorations instead.
        self._custom_chrome = (os.name == "nt")
        if self._custom_chrome:
            self.setWindowFlag(Qt.FramelessWindowHint, True)

        self._load_icon()

        self.central = QWidget()
        self.central.setObjectName("root")
        self.central.setMouseTracking(True)
        self.setCentralWidget(self.central)
        self.root_lay = QVBoxLayout(self.central)
        self.root_lay.setContentsMargins(0, 0, 0, 0)
        self.root_lay.setSpacing(0)

        self._render_timer = QTimer(self)
        self._render_timer.setSingleShot(True)
        self._render_timer.setInterval(120)
        self._render_timer.timeout.connect(self._run_render)

        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(self._hide_toast)

        self._cursor_timer = QTimer(self)
        self._cursor_timer.setInterval(70)
        self._cursor_timer.timeout.connect(self._poll_cursor)

        self.progress_sig.connect(self._on_progress)
        self.scan_done_sig.connect(self._scan_done)

        # The intro is built first and the (heavier) main UI is constructed
        # behind it, so the logo animation plays while the app is still
        # wiring itself up -> the reveal is instant / seamless.
        self._show_intro()
        self._build_ui()
        self._apply_qss()
        self._intro_ready = True
        QTimer.singleShot(250, self._startup)

        if self._custom_chrome:
            QApplication.instance().installEventFilter(self)
            self._cursor_timer.start()

    # ------------------------------------------------------------------ icon
    def _load_icon(self):
        self._ico_path = None
        try:
            base = Path(getattr(sys, "_MEIPASS", ASSETS))
            for ico in (base / "movie.ico", ASSETS / "movie.ico"):
                if ico.exists():
                    self._ico_path = str(ico)
                    self.setWindowIcon(QIcon(self._ico_path))
                    break
        except Exception:
            self._ico_path = None

    def _apply_qss(self):
        self.setStyleSheet(app_qss())

    # --------------------------------------------------------- window chrome
    def _edges_at(self, gp):
        if self._maximized or not self._custom_chrome:
            return None
        r = self.frameGeometry()
        if not r.contains(gp):
            return None
        m = 8
        edges = Qt.Edges(0)
        if gp.x() - r.left() <= m:
            edges |= Qt.LeftEdge
        if r.right() - gp.x() <= m:
            edges |= Qt.RightEdge
        if gp.y() - r.top() <= m:
            edges |= Qt.TopEdge
        if r.bottom() - gp.y() <= m:
            edges |= Qt.BottomEdge
        return edges if edges else None

    def eventFilter(self, obj, ev):
        if (self._custom_chrome and ev.type() == QEvent.MouseButtonPress
                and ev.button() == Qt.LeftButton and self.isActiveWindow()):
            try:
                gp = ev.globalPosition().toPoint()
            except Exception:
                gp = None
            if gp is not None:
                edges = self._edges_at(gp)
                wh = self.windowHandle()
                if edges and wh is not None and wh.startSystemResize(edges):
                    return True
        return super().eventFilter(obj, ev)

    def _poll_cursor(self):
        if not self._custom_chrome or self._maximized or not self.isVisible():
            return
        gp = QCursor.pos()
        r = self.frameGeometry()
        if not self.isActiveWindow() or not r.contains(gp):
            self.unsetCursor()
            return
        m = 8
        x = gp.x() - r.left()
        y = gp.y() - r.top()
        left, right = x <= m, x >= r.width() - m
        top, bottom = y <= m, y >= r.height() - m
        if (top and left) or (bottom and right):
            self.setCursor(Qt.SizeFDiagCursor)
        elif (top and right) or (bottom and left):
            self.setCursor(Qt.SizeBDiagCursor)
        elif left or right:
            self.setCursor(Qt.SizeHorCursor)
        elif top or bottom:
            self.setCursor(Qt.SizeVerCursor)
        else:
            self.unsetCursor()

    def _animate_geometry(self, target, duration=210):
        """Ease the window from its current rect to ``target`` (a QRect)."""
        start = self.geometry()
        if start == target:
            return
        if self._geo_anim is not None:
            self._geo_anim.stop()
        a = QPropertyAnimation(self, b"geometry", self)
        a.setDuration(duration)
        a.setStartValue(start)
        a.setEndValue(target)
        a.setEasingCurve(QEasingCurve.OutCubic)
        self._geo_anim = a
        a.start()

    def _toggle_maximize(self):
        if not self._custom_chrome:
            if self.isMaximized():
                self.showNormal()
            else:
                self.showMaximized()
            return
        if not self._maximized:
            self._normal_geo = self.geometry()
            self._maximized = True
            scr = self.screen().availableGeometry()
            self._animate_geometry(QRect(scr.x(), scr.y(), scr.width(), scr.height()), 220)
        else:
            self._maximized = False
            target = self._normal_geo or QRect(120, 90, 1400, 880)
            self._animate_geometry(target, 220)

    def _minimize(self):
        self.showMinimized()

    def _close_app(self):
        self.close()

    # -------------------------------------------------------------- build UI
    def _build_ui(self):
        clear_layout(self.root_lay)

        self._build_topbar()
        self._build_navbar()

        self.body = QFrame()
        self.body.setObjectName("body")
        body_lay = QHBoxLayout(self.body)
        body_lay.setContentsMargins(0, 0, 0, 0)
        body_lay.setSpacing(0)

        self._build_sidebar()
        self._build_main()
        body_lay.addWidget(self.sidebar)
        body_lay.addWidget(self.main, 1)

        self.root_lay.addWidget(self._titlebar)
        self.root_lay.addWidget(self._navbar)
        self.root_lay.addWidget(self.body, 1)

        if self._intro is not None:
            self._intro.raise_()

    def _btn(self, text, fg, hover, text_color="#ffffff", height=38, width=None,
             font=None, radius=10, border_color=None, clicked=None):
        b = QPushButton(text)
        b.setCursor(Qt.PointingHandCursor)
        b.setFont(font or F(11, "bold"))
        if height:
            b.setFixedHeight(height)
        if width:
            b.setFixedWidth(width)
        b.setStyleSheet(self._btn_qss(fg, hover, text_color, radius, border_color))
        if clicked is not None:
            b.clicked.connect(clicked)
        return b

    @staticmethod
    def _btn_qss(fg, hover, text_color="#ffffff", radius=10, border_color=None):
        border = f"1px solid {border_color}" if border_color else "none"
        return (f"QPushButton {{ background: {fg}; color: {text_color};"
                f" border: {border}; border-radius: {radius}px; padding: 4px 12px; }}"
                f"QPushButton:hover {{ background: {hover}; }}")

    def _hline(self, parent, vertical=False):
        ln = QFrame(parent)
        ln.setObjectName("hline")
        if vertical:
            ln.setFixedWidth(1)
            ln.setFixedHeight(26)
        else:
            ln.setFixedHeight(1)
        return ln

    # ------------------------------------------------------------- top bar
    def _build_topbar(self):
        bar = TitleBar(self)
        self._titlebar = bar
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(18, 0, 14, 0)
        lay.setSpacing(10)

        # brand ---------------------------------------------------------
        badge = QFrame(bar)
        badge.setFixedSize(34, 34)
        badge.setStyleSheet(f"background: {ACCENT}; border-radius: 10px;")
        bl = QVBoxLayout(badge)
        bl.setContentsMargins(0, 0, 0, 0)
        glyph = QLabel("\u25b6", badge)
        glyph.setAlignment(Qt.AlignCenter)
        glyph.setFont(F(13, "bold"))
        glyph.setStyleSheet("color: #ffffff; background: transparent;")
        bl.addWidget(glyph)

        word = QWidget(bar)
        wl = QVBoxLayout(word)
        wl.setContentsMargins(0, 0, 0, 0)
        wl.setSpacing(0)
        t1 = QLabel("MOVIES & SERIES")
        t1.setFont(F(15, "bold", HEAD_FAMS))
        t1.setStyleSheet(f"color: {TEXT};")
        t2 = QLabel("PERSONAL LIBRARY")
        t2.setFont(F(8, "bold", MONO_FAMS))
        t2.setStyleSheet(f"color: {SUBTLE};")
        wl.addWidget(t1)
        wl.addWidget(t2)

        lay.addWidget(badge)
        lay.addWidget(word)

        # centred search ------------------------------------------------
        lay.addStretch(1)
        self.search_edit = QLineEdit(bar)
        self.search_edit.setFixedSize(360, 42)
        self.search_edit.setFont(F(12))
        self.search_edit.setPlaceholderText("\u2315   Search movies, series, genres...")
        self.search_edit.textChanged.connect(lambda *_: self._schedule_render(180))
        lay.addWidget(self.search_edit)
        lay.addStretch(1)

        # controls ------------------------------------------------------
        self.vlc_btn = self._btn("\u25b6  VLC", ACCENT if self.use_vlc else CARD2,
                                 ACCENT_HI if self.use_vlc else CARD,
                                 "#ffffff" if self.use_vlc else TEXT,
                                 height=38, width=86, clicked=self._toggle_vlc)
        lay.addWidget(self.vlc_btn)

        self.scan_btn = self._btn("\u27f3  SCAN", CARD2, CARD, TEXT, height=38, width=98,
                                  border_color=LINE, clicked=self.scan_now)
        lay.addWidget(self.scan_btn)

        lay.addWidget(self._hline(bar, vertical=True))
        lay.addWidget(self._title_btn(bar, "\u2013", self._minimize))
        lay.addWidget(self._title_btn(bar, "\u25a1", self._toggle_maximize))
        lay.addWidget(self._title_btn(bar, "\u00d7", self._close_app, hover=CLOSE_HI))

    def _title_btn(self, parent, text, command, hover=CARD2):
        b = QPushButton(text, parent)
        b.setCursor(Qt.PointingHandCursor)
        b.setFixedSize(42, 38)
        b.setFont(F(14, "bold"))
        b.setStyleSheet(self._btn_qss("transparent", hover, TEXT, 10))
        b.clicked.connect(command)
        return b

    # -------------------------------------------------------------- nav bar
    def _build_navbar(self):
        nb = QFrame()
        nb.setObjectName("navbar")
        nb.setFixedHeight(54)
        self._navbar = nb
        lay = QHBoxLayout(nb)
        lay.setContentsMargins(18, 0, 18, 0)
        lay.setSpacing(8)

        self._nav_pills = {}
        for key, label in (("all", "Home"), ("movies", "Movies"), ("series", "Series")):
            b = QPushButton(label, nb)
            b.setCursor(Qt.PointingHandCursor)
            b.setFixedSize(100, 34)
            b.setFont(F(12, "bold"))
            b.clicked.connect(lambda _c=False, k=key: self._choose_nav(k))
            self._nav_pills[key] = b
            lay.addWidget(b)
        lay.addStretch(1)
        self._stat_lbl = QLabel("")
        self._stat_lbl.setFont(F(10, "bold", MONO_FAMS))
        self._stat_lbl.setStyleSheet(f"color: {SUBTLE};")
        lay.addWidget(self._stat_lbl)

    # -------------------------------------------------------------- sidebar
    def _build_sidebar(self):
        sb = QFrame()
        sb.setObjectName("sidebar")
        sb.setFixedWidth(300)
        self.sidebar = sb
        lay = QVBoxLayout(sb)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        head = QWidget(sb)
        hl = QHBoxLayout(head)
        hl.setContentsMargins(20, 18, 20, 8)
        cap = QLabel("LIBRARY")
        cap.setFont(F(11, "bold", MONO_FAMS))
        cap.setStyleSheet(f"color: {SUBTLE};")
        self.count_lbl = QLabel("")
        self.count_lbl.setFont(F(10, family=MONO_FAMS))
        self.count_lbl.setStyleSheet(f"color: {MUTED};")
        hl.addWidget(cap)
        hl.addStretch(1)
        hl.addWidget(self.count_lbl)
        lay.addWidget(head)

        self.settings_btn = self._btn("\u2699   Settings", CARD, CARD2, TEXT, height=42,
                                      font=F(13, "bold"), radius=12,
                                      border_color=LINE, clicked=self.open_settings)
        self.settings_btn.setStyleSheet(
            self._btn_qss(CARD, CARD2, TEXT, 12, LINE) + "QPushButton { text-align: left; padding-left: 14px; }")
        lay.addWidget(self.settings_btn)

        self.add_folder_btn = self._btn("+   Add Folder", CARD, CARD2, TEXT, height=42,
                                        font=F(13, "bold"), radius=12,
                                        border_color=LINE, clicked=self.add_folder)
        self.add_folder_btn.setStyleSheet(
            self._btn_qss(CARD, CARD2, TEXT, 12, LINE) + "QPushButton { text-align: left; padding-left: 14px; }")
        lay.addWidget(self.add_folder_btn)

        nav_scroll = QScrollArea(sb)
        nav_scroll.setWidgetResizable(True)
        nav_scroll.setFrameShape(QFrame.NoFrame)
        nav_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._nav_host = QWidget()
        self._nav_lay = QVBoxLayout(self._nav_host)
        self._nav_lay.setContentsMargins(4, 4, 4, 6)
        self._nav_lay.setSpacing(2)
        self._nav_lay.addStretch(1)
        nav_scroll.setWidget(self._nav_host)
        lay.addWidget(nav_scroll, 1)

        foot = QWidget(sb)
        fl = QVBoxLayout(foot)
        fl.setContentsMargins(20, 4, 20, 16)
        fl.setSpacing(6)
        self.status_lbl = QLabel("READY")
        self.status_lbl.setFont(F(9, "bold", MONO_FAMS))
        self.status_lbl.setStyleSheet(f"color: {SUBTLE};")
        fl.addWidget(self.status_lbl)
        self.progress = QProgressBar(foot)
        self.progress.setFixedHeight(5)
        self.progress.setTextVisible(False)
        self.progress.setRange(0, 1000)
        self.progress.setValue(0)
        self.progress.hide()
        fl.addWidget(self.progress)
        lay.addWidget(foot)

        self._rebuild_tree()

    # ---------------------------------------------------------- nav items
    def _nav_header(self, parent_lay, iid, title, icon, count, tint, open_=True):
        group = QWidget()
        gl = QVBoxLayout(group)
        gl.setContentsMargins(0, 0, 0, 0)
        gl.setSpacing(2)
        row = NavRow(self, iid, title, count=count, tint=tint, icon=icon,
                     header=True, open_=open_)
        gl.addWidget(row)
        child = QWidget()
        cl = QVBoxLayout(child)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(1)
        gl.addWidget(child)
        child.setVisible(open_)
        parent_lay.addWidget(group)
        self._nav_rows[iid] = row
        self._nav_children[iid] = child
        self._nav_child_lays[iid] = cl
        self._nav_open[iid] = open_
        return cl

    def _nav_leaf(self, parent_lay, iid, text, count=None, tint="neutral", indent=0, icon=None):
        row = NavRow(self, iid, text, count=count, tint=tint, indent=indent, icon=icon)
        parent_lay.addWidget(row)
        self._nav_rows[iid] = row

    def _nav_hint(self, parent_lay, text):
        lbl = QLabel(text)
        lbl.setFont(F(10))
        lbl.setStyleSheet(f"color: {SUBTLE}; padding: 2px 0 4px 30px;")
        parent_lay.addWidget(lbl)

    def _rebuild_tree(self):
        clear_layout(self._nav_lay)
        self._nav_rows = {}
        self._nav_children = {}
        self._nav_child_lays = {}
        self._nav_open = {}
        nav = self._nav_lay

        movies = self.db.get("movies", [])
        series = self.db.get("series", [])
        folders = self.db.get("settings", {}).get("folders", [])
        total = len(movies) + len(series)
        if getattr(self, "count_lbl", None) is not None:
            self.count_lbl.setText(f"{len(movies)}M  \u00b7  {len(series)}S")
        if getattr(self, "_stat_lbl", None) is not None:
            self._stat_lbl.setText(
                f"{total} TITLES   \u00b7   {len(movies)} MOVIES   \u00b7   {len(series)} SERIES")

        self._nav_leaf(nav, "all", "All titles", count=total, tint="neutral",
                       indent=0, icon="\u25c8")

        mchild = self._nav_header(nav, "movies", "Movies", icon="\U0001F3AC",
                                  count=len(movies), tint="movie", open_=True)
        mg = {}
        for m in movies:
            for g in (m.get("genres") or ["Uncategorized"]):
                if g:
                    mg[g] = mg.get(g, 0) + 1
        if mg:
            for g in sorted(mg):
                self._nav_leaf(mchild, f"mg::{g}", g, count=mg[g], tint="movie", indent=1)
        else:
            self._nav_hint(mchild, "No movies yet")

        schild = self._nav_header(nav, "series", "Series", icon="\U0001F4FA",
                                  count=len(series), tint="series", open_=True)
        if series:
            for s in sorted(series, key=lambda x: x.get("title", "").lower()):
                sid = s.get("id")
                self._nav_leaf(schild, f"show::{sid}", s.get("title", "?"),
                               count=s.get("episode_count", 0), tint="series",
                               indent=1, icon="\u25b8")
                seasons = sorted({e.get("season", 1) for e in s.get("episodes", [])})
                for se in seasons:
                    cnt = len([e for e in s.get("episodes", []) if e.get("season", 1) == se])
                    self._nav_leaf(schild, f"season::{sid}::{se}", f"Season {se}",
                                   count=cnt, tint="series", indent=2)
        else:
            self._nav_hint(schild, "No series yet")

        fchild = self._nav_header(nav, "folders", "Folders", icon="\U0001F4C1",
                                  count=len(folders), tint="neutral", open_=False)
        for f in folders:
            self._nav_leaf(fchild, f"folder::{f}", Path(f).name or f, tint="neutral", indent=1)

        nav.addStretch(1)
        self._apply_active()

    def _set_open(self, iid, open_):
        child = self._nav_children.get(iid)
        if child is None:
            return
        child.setVisible(open_)
        self._nav_open[iid] = open_
        row = self._nav_rows.get(iid)
        if row is not None:
            row.set_open(open_)

    def _choose(self, iid):
        if iid == "folders":
            self._set_open(iid, not self._nav_open.get(iid, False))
            return
        self.filter = self._filter_from_iid(iid)
        if iid in self._nav_children:
            self._set_open(iid, True)
        self._apply_active()
        self.render_content()

    def _choose_nav(self, key):
        self._choose({"all": "all", "movies": "movies", "series": "series"}.get(key, "all"))

    def _filter_from_iid(self, iid):
        if iid in ("all", "movies", "series"):
            return (iid,)
        if iid.startswith("mg::"):
            return ("movie_genre", iid[4:])
        if iid.startswith("sg::"):
            return ("series_genre", iid[4:])
        if iid.startswith("show::"):
            return ("show", iid[6:])
        if iid.startswith("season::"):
            _, sid, se = iid.split("::", 2)
            return ("season", sid, int(se))
        if iid.startswith("folder::"):
            return ("folder", iid[8:])
        return ("all",)

    def _current_iid(self):
        f = self.filter
        if f[0] == "movies": return "movies"
        if f[0] == "series": return "series"
        if f[0] == "movie_genre": return f"mg::{f[1]}"
        if f[0] == "series_genre": return f"sg::{f[1]}"
        if f[0] == "show": return f"show::{f[1]}"
        if f[0] == "season": return f"season::{f[1]}::{f[2]}"
        if f[0] == "folder": return f"folder::{f[1]}"
        return "all"

    def _nav_pill_kind(self):
        k = self.filter[0]
        if k in ("movies", "movie_genre"):
            return "movies"
        if k in ("series", "show", "season", "series_genre"):
            return "series"
        if k == "all":
            return "all"
        return None

    def _apply_active(self):
        cur = self._current_iid()
        for iid, row in self._nav_rows.items():
            row.set_active(iid == cur)
        kind = self._nav_pill_kind()
        for key, b in getattr(self, "_nav_pills", {}).items():
            active = (key == kind)
            if key == "series":
                fg = ACCENT2 if active else "transparent"
                hi = ACCENT2_HI if active else NAV_HOVER
            else:
                fg = ACCENT if active else "transparent"
                hi = ACCENT_HI if active else NAV_HOVER
            tc = "#ffffff" if active else MUTED
            b.setStyleSheet(
                f"QPushButton {{ background: {fg}; color: {tc}; border: none;"
                f" border-radius: 17px; }}"
                f"QPushButton:hover {{ background: {hi}; color: {'#ffffff' if active else TEXT}; }}")

    # -------------------------------------------------------------- main
    def _build_main(self):
        self.main = QFrame()
        self.main.setObjectName("mainArea")
        ml = QVBoxLayout(self.main)
        ml.setContentsMargins(10, 8, 10, 12)
        ml.setSpacing(0)

        self.scroll = QScrollArea(self.main)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll_host = QWidget()
        self.scroll_lay = QVBoxLayout(self.scroll_host)
        self.scroll_lay.setContentsMargins(0, 0, 0, 0)
        self.scroll_lay.setSpacing(0)
        self.scroll_lay.addStretch(1)
        self.scroll.setWidget(self.scroll_host)
        ml.addWidget(self.scroll)

        self._toast = QLabel(self.main)
        self._toast.setFont(F(11, "bold"))
        self._toast.setAlignment(Qt.AlignCenter)
        self._toast.hide()

    def _position_toast(self):
        if not self._toast.isVisible():
            return
        self._toast.adjustSize()
        x = max(12, (self.main.width() - self._toast.width()) // 2)
        y = max(12, self.main.height() - self._toast.height() - 24)
        self._toast.move(x, y)

    def toast(self, msg, error=False):
        bg = "#2a0d10" if error else "#101418"
        fg = "#ffd7da" if error else "#d7d7dd"
        self._toast.setText(msg)
        self._toast.setStyleSheet(
            f"background: {bg}; color: {fg}; border-radius: 10px; padding: 9px 18px;")
        self._toast.show()
        self._position_toast()
        self._toast.raise_()
        self._toast_timer.start(2600)

    def _hide_toast(self):
        self._toast.hide()

    def _on_progress(self, msg, frac=None):
        self.set_status(msg, frac, busy=True)

    def set_status(self, text, frac=None, busy=False):
        try:
            self.status_lbl.setText(str(text)[:28].upper())
            self.status_lbl.setStyleSheet(f"color: {ACCENT if busy else SUBTLE};")
            if frac is None:
                self.progress.hide()
            else:
                self.progress.show()
                self.progress.setValue(int(max(0.0, min(1.0, float(frac))) * 1000))
        except Exception:
            pass

    # ---------------------------------------------------------- resize glue
    def resizeEvent(self, e):
        super().resizeEvent(e)
        if getattr(self, "central", None) is None:
            return
        if self._intro is not None:
            self._intro.setGeometry(0, 0, self.central.width(), self.central.height())
        if self._detail is not None and self._detail.isVisible():
            self._detail.setGeometry(self.main.rect())
        if hasattr(self, "_toast"):
            self._position_toast()
        self._on_scroll_configure()

    def _on_scroll_configure(self):
        if not hasattr(self, "scroll"):
            return
        cols = self._calc_cols()
        if cols == self._last_cols:
            return
        self._last_cols = cols
        self._schedule_render(140)

    def _calc_cols(self):
        w = self.scroll.viewport().width() if hasattr(self, "scroll") else 0
        if w < 150:
            w = max(700, self.width() - 330)
        cols = max(1, int((w - 10) // (CARD_W + CARD_GAP)))
        if MAX_COLS > 0:
            cols = min(cols, MAX_COLS)
        return cols

    def _schedule_render(self, delay=120):
        """Coalesce re-render requests so rapid resizes don't thrash the UI."""
        self._render_timer.start(delay)

    def _run_render(self):
        self.render_content()

    # ---------------------------------------------------------------- intro
    # The intro overlay is built first and the (heavier) main UI is assembled
    # behind it, so the logo reveal animates while the app wires itself up.
    def _show_intro(self):
        self._intro = IntroOverlay(self.central, ACCENT, ACCENT2, ACCENT2_HI)
        self._intro.setGeometry(0, 0, self.central.width(), self.central.height())
        self._intro.show()
        self._intro.raise_()
        self._intro_started = False

    def showEvent(self, e):
        super().showEvent(e)
        if self._intro is not None:
            self._intro.setGeometry(0, 0, self.central.width(), self.central.height())
            self._intro.raise_()
            if not self._intro_started:
                self._intro_started = True
                QTimer.singleShot(60, self._intro_reveal)

    def _intro_reveal(self):
        """Phase 1 - badge + wordmark zoom in with a colour sweep."""
        if self._intro is None:
            return
        anim = QPropertyAnimation(self._intro, b"reveal", self)
        anim.setDuration(700)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.finished.connect(self._intro_hold)
        self._intro_anim = anim
        anim.start()

    def _intro_hold(self):
        """Phase 2 - progress creeps up while the app finishes loading."""
        if self._intro is None:
            return
        anim = QPropertyAnimation(self._intro, b"prog", self)
        anim.setDuration(850)
        anim.setStartValue(0.0)
        anim.setEndValue(0.92)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.finished.connect(self._intro_exit)
        self._intro_anim2 = anim
        anim.start()

    def _intro_exit(self):
        """Phase 3 - wipe the intro upward to reveal the built UI."""
        if self._intro is None:
            return
        if not self._intro_ready:
            QTimer.singleShot(80, self._intro_exit)
            return
        self._intro.set_prog(1.0)
        h = max(1, self.central.height())
        g = self._intro.geometry()
        anim = QPropertyAnimation(self._intro, b"geometry", self)
        anim.setDuration(420)
        anim.setStartValue(g)
        anim.setEndValue(QRect(g.x(), g.y() - h, g.width(), g.height()))
        anim.setEasingCurve(QEasingCurve.InOutCubic)
        anim.finished.connect(self._drop_intro)
        self._intro_anim3 = anim
        anim.start()

    def _drop_intro(self):
        if self._intro is not None:
            self._intro.hide()
            self._intro.deleteLater()
        self._intro = None

    # ------------------------------------------------------------- lifecycle
    def _startup(self):
        self.render_content()
        if not scanner.vlc_exe():
            self.use_vlc = False
            try:
                self.vlc_btn.setStyleSheet(self._btn_qss(CARD2, CARD, SUBTLE, 10))
            except Exception:
                pass
            self.toast("VLC not found - set VLC path in Settings")
        if not (self.db.get("movies") or self.db.get("series")):
            self.scan_now()

    def scan_now(self):
        if self._scanning:
            self.toast("A scan is already running...")
            return
        self._scanning = True
        self.set_status("Scanning folders", 0.0, busy=True)
        self.toast("Scanning folders... this can take a while")

        def work():
            try:
                db = scanner.scan(progress=self._progress_cb, use_online=True)
            except Exception:
                db = self.db
            self.scan_done_sig.emit(db)
        threading.Thread(target=work, daemon=True).start()

    def _progress_cb(self, msg, frac=None):
        # called on the worker thread -> marshal through a queued signal
        self.progress_sig.emit(msg, frac)

    def _scan_done(self, db):
        self._scanning = False
        self.db = db
        self._img_cache.clear()
        self.set_status("Ready")
        self._rebuild_tree()
        self.render_content()
        total = len(db.get("movies", [])) + len(db.get("series", []))
        self.toast(f"Library ready  \u00b7  {total} titles")

    def _toggle_vlc(self):
        if not scanner.vlc_exe():
            self.toast("VLC not found - set VLC path in Settings", error=True)
            return
        self.use_vlc = not self.use_vlc
        if self.use_vlc:
            self.vlc_btn.setStyleSheet(self._btn_qss(ACCENT, ACCENT_HI, "#ffffff", 10))
        else:
            self.vlc_btn.setStyleSheet(self._btn_qss(CARD2, CARD, TEXT, 10))
        self.toast("Playback: " + ("VLC" if self.use_vlc else "default player"))

    def add_folder(self):
        folder = QFileDialog.getExistingDirectory(
            self, "Select a folder with movies / series")
        if not folder:
            return
        db = self.db if isinstance(self.db, dict) else scanner.load() or scanner.empty_db()
        folders = db.setdefault("settings", {}).setdefault(
            "folders", list(scanner.DEFAULT_FOLDERS))
        if folder not in folders:
            folders.append(folder)
        scanner.save(db)
        self.db = scanner.load() or db
        self._rebuild_tree()
        self.toast("Folder added  \u00b7  scanning...")
        self.scan_now()

    # -------------------------------------------------------------- settings
    def open_settings(self):
        win = self._settings_win
        if win is not None:
            try:
                win.show()
                win.raise_()
                win.activateWindow()
                return
            except Exception:
                self._settings_win = None
        self._settings_win = SettingsWindow(self)
        self._settings_win.show()

    def apply_settings(self, s):
        """Persist + apply theme/display settings and rebuild the whole UI."""
        self.settings = ensure_vlc_password(dict(s))
        save_app_settings(self.settings)
        apply_theme(self.settings.get("theme", "dark"))
        apply_display(self.settings)
        scanner.set_vlc_path(self.settings.get("vlc_path", ""))
        self.use_vlc = bool(scanner.vlc_exe())
        self._img_cache.clear()
        self._rebuild_ui()

    def _rebuild_ui(self):
        self._detail = None
        self._last_cols = None
        self._build_ui()
        self._apply_qss()
        if self._intro is not None:
            self._intro.raise_()
        self.render_content()

    # -------------------------------------------------------------- render
    def rows(self):
        f = self.filter
        q = (self.search_edit.text() or "").strip().lower() if hasattr(self, "search_edit") else ""
        movies = self.db.get("movies", [])
        series = self.db.get("series", [])

        def title_of(x):
            return (x.get("title", "") + " " + str(x.get("year", ""))).lower()

        def match(items):
            return [x for x in items if not q or q in title_of(x)]

        kind = f[0]
        if kind == "movies":
            return [("Movies", "movie", match(movies))]
        if kind == "series":
            return [("Series", "series", match(series))]
        if kind == "movie_genre":
            g = f[1]
            return [(g, "movie", match([m for m in movies if g in (m.get("genres") or [])]))]
        if kind == "series_genre":
            g = f[1]
            return [(g, "series", match([s for s in series if g in (s.get("genres") or [])]))]
        if kind == "folder":
            p = f[1].lower()
            mm = match([m for m in movies if m.get("path", "").lower().startswith(p)])
            ss = match([s for s in series if s.get("path", "").lower().startswith(p)])
            out = []
            if mm:
                out.append(("Movies", "movie", mm))
            if ss:
                out.append(("Series", "series", ss))
            return out
        if kind == "genre":
            g = f[1]
            mm = match([m for m in movies if g in (m.get("genres") or [])])
            ss = match([s for s in series if g in (s.get("genres") or [])])
            out = []
            if mm:
                out.append(("Movies", "movie", mm))
            if ss:
                out.append(("Series", "series", ss))
            return out
        return [("Movies", "movie", match(movies)), ("Series", "series", match(series))]

    def render_content(self):
        if not hasattr(self, "scroll_lay"):
            return
        clear_layout(self.scroll_lay)
        f = self.filter
        if f[0] in ("show", "season"):
            self._render_show_view(f)
            self.scroll_lay.addStretch(1)
            self._scroll_top()
            return

        if f[0] in ("all", "movies", "series", "genre", "movie_genre", "series_genre"):
            self._genre_strip()

        rows = [(t, k, items) for (t, k, items) in self.rows() if items]
        if not rows:
            self._render_empty()
            self.scroll_lay.addStretch(1)
            self._scroll_top()
            return

        self._render_hero(rows[0][2][0], rows[0][1])
        for title, kind, items in rows:
            self._section(title.upper(), kind, items)
        self.scroll_lay.addStretch(1)
        self._scroll_top()

    def _scroll_top(self):
        try:
            self.scroll.verticalScrollBar().setValue(0)
        except Exception:
            pass

    def _render_empty(self):
        box = QFrame()
        box.setStyleSheet(
            f"QFrame {{ background: {PANEL}; border: 1px solid {LINE}; border-radius: 16px; }}")
        bl = QVBoxLayout(box)
        bl.setContentsMargins(20, 40, 20, 26)
        bl.setSpacing(4)
        icon = QLabel("\u25c8")
        icon.setAlignment(Qt.AlignCenter)
        icon.setFont(F(44, "bold", HEAD_FAMS))
        icon.setStyleSheet(f"color: {ACCENT}; border: none;")
        t = QLabel("NOTHING TO SHOW")
        t.setAlignment(Qt.AlignCenter)
        t.setFont(F(22, "bold", HEAD_FAMS))
        t.setStyleSheet(f"color: {TEXT}; border: none;")
        s = QLabel("Run SCAN, pick another section, or clear the search.")
        s.setAlignment(Qt.AlignCenter)
        s.setFont(F(12))
        s.setStyleSheet(f"color: {MUTED}; border: none;")
        bl.addWidget(icon)
        bl.addWidget(t)
        bl.addWidget(s)
        row = QWidget()
        rl = QHBoxLayout(row)
        rl.setContentsMargins(0, 22, 0, 0)
        rl.addStretch(1)
        rl.addWidget(self._btn("SCAN NOW", ACCENT, ACCENT_HI, "#ffffff", height=40,
                               width=160, font=F(11, "bold"), radius=10, clicked=self.scan_now))
        rl.addStretch(1)
        bl.addWidget(row)
        wrap = QWidget()
        wl = QVBoxLayout(wrap)
        wl.setContentsMargins(10, 40, 10, 20)
        wl.addWidget(box)
        self.scroll_lay.addWidget(wrap)

    def _render_show_view(self, f):
        sid = f[1]
        s = next((x for x in self.db.get("series", []) if x.get("id") == sid), None)
        if not s:
            self._render_empty()
            return
        episodes = s.get("episodes", [])
        if f[0] == "season":
            episodes = [e for e in episodes if e.get("season", 1) == f[2]]
        self._render_hero(s, "series", subtitle=f"{len(episodes)} episode(s)")

        sec = QWidget()
        sl = QVBoxLayout(sec)
        sl.setContentsMargins(6, 10, 6, 6)
        sl.setSpacing(6)
        label = f"SEASON {f[2]}" if f[0] == "season" else "EPISODES"
        cap = QLabel(label)
        cap.setFont(F(16, "bold", HEAD_FAMS))
        cap.setStyleSheet(f"color: {TEXT};")
        sl.addWidget(cap)
        for e in episodes:
            self._episode_row(sl, e)
        self.scroll_lay.addWidget(sec)

    # ------------------------------------------------------- genre strip
    def _genre_counts(self):
        counts = {}
        kind = self.filter[0]
        movies = list(self.db.get("movies", []))
        series = list(self.db.get("series", []))
        if kind in ("movies", "movie_genre"):
            items = movies
        elif kind in ("series", "series_genre", "show", "season"):
            items = series
        else:
            items = movies + series
        for it in items:
            for g in (it.get("genres") or []):
                if g:
                    counts[g] = counts.get(g, 0) + 1
        return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))

    def _genre_strip(self):
        chips = self._genre_counts()
        if not chips:
            return
        f = self.filter
        cur = f[1] if f[0] in ("genre", "movie_genre", "series_genre") else None

        wrap = QWidget()
        wl = QVBoxLayout(wrap)
        wl.setContentsMargins(8, 6, 8, 2)
        wl.setSpacing(6)
        cap = QLabel("BROWSE BY GENRE")
        cap.setFont(F(9, "bold", MONO_FAMS))
        cap.setStyleSheet(f"color: {SUBTLE};")
        wl.addWidget(cap)
        flow_host = QWidget()
        flow = FlowLayout(flow_host, margin=0, spacing=8)
        wl.addWidget(flow_host)
        self.scroll_lay.addWidget(wrap)

        def add(text, active, cmd):
            b = QPushButton(text)
            b.setCursor(Qt.PointingHandCursor)
            b.setFont(F(11, "bold"))
            b.setFixedHeight(30)
            border = "none" if active else f"1px solid {LINE}"
            b.setStyleSheet(
                f"QPushButton {{ background: {ACCENT if active else CARD};"
                f" color: {'#ffffff' if active else MUTED}; border: {border};"
                f" border-radius: 15px; padding: 0 14px; }}"
                f"QPushButton:hover {{ background: {ACCENT_HI if active else CARD2}; }}")
            b.clicked.connect(cmd)
            flow.addWidget(b)

        add("All", f[0] == "all", lambda: self._set_genre(None))
        for g, n in chips:
            add(f"{g}  {n}", g == cur, lambda g=g: self._set_genre(g))

    def _set_genre(self, g):
        if not g:
            self.filter = ("all",)
        else:
            ctx = self.filter[0]
            if ctx == "movies":
                self.filter = ("movie_genre", g)
            elif ctx == "series":
                self.filter = ("series_genre", g)
            else:
                self.filter = ("genre", g)
        self._apply_active()
        self.render_content()

    def _section(self, label, kind, items):
        sec = QWidget()
        sl = QVBoxLayout(sec)
        sl.setContentsMargins(0, 6, 0, 16)
        sl.setSpacing(10)

        head = QWidget()
        hl = QHBoxLayout(head)
        hl.setContentsMargins(8, 0, 8, 0)
        hl.setSpacing(8)
        t = QLabel(label)
        t.setFont(F(16, "bold", HEAD_FAMS))
        t.setStyleSheet(f"color: {TEXT};")
        c = QLabel(str(len(items)))
        c.setFont(F(10, family=MONO_FAMS))
        c.setStyleSheet(f"color: {SUBTLE};")
        hl.addWidget(t)
        hl.addWidget(c)
        hl.addStretch(1)
        sl.addWidget(head)

        grid = QWidget()
        gl = QGridLayout(grid)
        gl.setContentsMargins(2, 0, 2, 0)
        gl.setHorizontalSpacing(CARD_GAP)
        gl.setVerticalSpacing(CARD_GAP)
        cols = self._calc_cols()
        for idx, it in enumerate(items):
            gl.addWidget(Card(self, it, kind), idx // cols, idx % cols,
                         Qt.AlignTop | Qt.AlignLeft)
        sl.addWidget(grid)
        self.scroll_lay.addWidget(sec)

    # -------------------------------------------------------------- hero
    def _render_hero(self, item, kind, subtitle=None):
        wrap = QWidget()
        wl = QVBoxLayout(wrap)
        wl.setContentsMargins(4, 4, 4, 14)
        wl.setSpacing(0)

        holder = {}

        def draw():
            hero = holder.get("h")
            if hero is None:
                return
            self._draw_hero(hero, item, kind, subtitle)
            y = max(0, hero.height() - 26 - 44)
            holder["play"].move(40, y)
            holder["info"].move(190, y)
            holder["play"].raise_()
            holder["info"].raise_()

        hero = DrawLabel(draw, 90, wrap)
        hero.setMinimumHeight(HERO_H)
        hero.setScaledContents(True)
        holder["h"] = hero
        wl.addWidget(hero)
        self.scroll_lay.addWidget(wrap)

        path = self._primary_path(item, kind)
        holder["play"] = self._btn("\u25b6  PLAY", ACCENT, ACCENT_HI, "#ffffff",
                                   height=44, width=140, font=F(13, "bold"), radius=8,
                                   clicked=lambda: self.play_path(path))
        holder["info"] = self._btn("\u2139  INFO", BTN2, BTN2_HI, TEXT,
                                   height=44, width=120, font=F(13, "bold"), radius=8,
                                   clicked=lambda: self.open_detail(item, kind))
        holder["play"].setParent(hero)
        holder["info"].setParent(hero)
        holder["play"].show()
        holder["info"].show()
        hero.kick(10)

    def _draw_hero(self, hero, item, kind, subtitle):
        try:
            w = max(hero.width(), 400)
            h = max(hero.height(), 200)
        except Exception:
            return
        img = self._load_cover_img(item.get("cover", ""), w, h, item.get("title", ""))
        img = ImageEnhance.Brightness(img.convert("RGB")).enhance(0.62).convert("RGBA")
        shade = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        sd = ImageDraw.Draw(shade)
        for x in range(min(w, int(w * 0.75))):
            a = int(235 * (1 - x / (w * 0.75)) ** 1.4)
            if a > 0:
                sd.line([(x, 0), (x, h)], fill=(11, 11, 15, a))
        bstart = int(h * 0.5)
        span = max(1, h - bstart)
        for y in range(bstart, h):
            t = (y - bstart) / span
            a = int(232 * (t ** 1.3))
            sd.line([(0, y), (w, y)], fill=(11, 11, 15, a))
        img = Image.alpha_composite(img, shade)

        d = ImageDraw.Draw(img)
        title = item.get("title", "")
        badge = "SERIES" if kind == "series" else "MOVIE"
        d.text((40, 54), badge, font=_font(15, True),
               fill=ACCENT2_RGB if kind == "series" else ACCENT_RGB)
        d.text((40, 76), title[:52], font=_font(40, True), fill=(245, 245, 247))

        meta = self._meta_line(item, kind)
        if subtitle:
            meta = subtitle + ("   \u00b7   " + meta if meta else "")
        d.text((42, h - 124), meta, font=_font(16), fill=(200, 200, 208))
        overview = (item.get("overview") or "").strip()
        if overview:
            line = overview[:150] + ("..." if len(overview) > 150 else "")
            d.text((42, h - 98), line, font=_font(14), fill=(170, 170, 180))

        try:
            hero.setPixmap(pil_to_pixmap(img.convert("RGB")))
        except Exception:
            pass

    # -------------------------------------------------------------- images
    def _resolve_cover_path(self, path):
        if not path:
            return ""
        p = Path(path)
        if p.exists():
            return str(p)
        name = p.name
        for base in (getattr(scanner, "COVERS_DIR", None), APP_DIR / "data" / "covers",
                     ROOT / "movie_library" / "data" / "covers"):
            if not base:
                continue
            cand = Path(base) / name
            if cand.exists():
                return str(cand)
        return ""

    def _load_cover_img(self, path, w, h, name=""):
        img = None
        resolved = self._resolve_cover_path(path)
        if resolved:
            try:
                src = Image.open(resolved).convert("RGB")
                iw, ih = src.size
                if iw / ih <= w / h:
                    scale = max(w / iw, h / ih)
                    bw, bh = max(1, int(iw * scale)), max(1, int(ih * scale))
                    bg = src.resize((bw, bh), Image.LANCZOS)
                    bg = bg.crop(((bw - w) // 2, (bh - h) // 2,
                                  (bw - w) // 2 + w, (bh - h) // 2 + h))
                    bg = bg.filter(ImageFilter.GaussianBlur(max(10, w // 28)))
                    bg = ImageEnhance.Brightness(bg).enhance(0.5)
                    fh = max(1, int(h * 0.9))
                    fs = fh / ih
                    fw = max(1, int(iw * fs))
                    fg = src.resize((fw, fh), Image.LANCZOS)
                    bg.paste(fg, ((w - fw) // 2, (h - fh) // 2))
                    img = bg.convert("RGBA")
                else:
                    scale = max(w / iw, h / ih)
                    nw, nh = max(1, int(iw * scale)), max(1, int(ih * scale))
                    img = src.resize((nw, nh), Image.LANCZOS)
                    img = img.crop(((nw - w) // 2, (nh - h) // 2,
                                    (nw - w) // 2 + w, (nh - h) // 2 + h)).convert("RGBA")
            except Exception:
                img = None
        if img is None:
            img = self._placeholder(w, h, name)
        return img

    def _placeholder(self, w, h, name):
        img = _gradient(w, h, (30, 30, 38), (14, 14, 18)).convert("RGBA")
        d = ImageDraw.Draw(img)
        for i in range(0, w + h, 30):
            d.line([(i, 0), (i - h, h)], fill=(255, 255, 255, 8), width=1)
        d.rectangle([0, 0, 6, h], fill=ACCENT_RGB + (200,))
        initials = "".join(p[0] for p in (name or "?").split()[:2]).upper() or "?"
        d.text((w * 0.5, h * 0.42), initials, font=_font(max(18, int(h * 0.33)), True),
               fill=(240, 240, 245, 230), anchor="mm")
        d.text((w * 0.5, h * 0.72), "NO ART", font=_font(max(9, int(h * 0.075))),
               fill=(150, 150, 160, 200), anchor="mm")
        return img

    def _rounded(self, img, radius=12):
        mask = Image.new("L", img.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, img.size[0] - 1, img.size[1] - 1),
                                               radius=radius, fill=255)
        img = img.copy()
        img.putalpha(mask)
        return img

    def _card_image(self, item, kind):
        key = ("card", item.get("id"), item.get("cover", ""), item.get("title"), kind,
               item.get("episode_count"), item.get("duration_min"), CARD_W, CARD_H, UPSCALE)
        if key in self._img_cache:
            return self._img_cache[key]
        w, h = CARD_W, CARD_H
        U = UPSCALE
        W, H = max(1, int(round(w * U))), max(1, int(round(h * U)))

        def s(v):
            return int(round(v * U))

        img = self._load_cover_img(item.get("cover", ""), W, H, item.get("title", ""))
        img = ImageEnhance.Brightness(img.convert("RGB")).enhance(0.86).convert("RGBA")

        shade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        sd = ImageDraw.Draw(shade)
        for y in range(int(H * 0.45), H):
            t = max(0.0, (y - H * 0.45) / (H * 0.55))
            a = int(235 * (t ** 1.3))
            sd.line([(0, y), (W, y)], fill=(8, 8, 11, min(a, 235)))
        img = Image.alpha_composite(img, shade)

        d = ImageDraw.Draw(img)
        accent = ACCENT_RGB if kind == "movie" else ACCENT2_RGB
        label = "MOVIE" if kind == "movie" else "SERIES"
        lf = _font(s(12), True)
        tw = d.textlength(label, font=lf)
        d.rounded_rectangle([s(10), s(10), s(10) + tw + s(18), s(32)], radius=s(6),
                            fill=(0, 0, 0, 160))
        d.text((s(19), s(14)), label, font=lf, fill=accent)

        title = item.get("title", "")
        if len(title) > 30:
            title = title[:29] + "\u2026"
        d.text((s(12), H - s(52)), title, font=_font(s(18), True), fill=(245, 245, 247))
        meta = self._meta_line(item, kind)
        d.text((s(13), H - s(26)), meta[:44], font=_font(s(12)), fill=(190, 190, 200))

        if (W, H) != (w, h):
            img = img.resize((w, h), Image.LANCZOS)
        img = self._rounded(img, 12)
        pm = pil_to_pixmap(img)
        self._img_cache[key] = pm
        return pm

    def _meta_line(self, item, kind):
        if kind == "movie":
            parts = [str(item.get("year")) if item.get("year") else "",
                     fmt_dur(item.get("duration_min")),
                     f"\u2605 {item.get('rating')}" if item.get("rating") else "",
                     ", ".join((item.get("genres") or [])[:2])]
        else:
            sea = item.get("season_count", 0)
            ep = item.get("episode_count", len(item.get("episodes", [])))
            parts = [str(item.get("year")) if item.get("year") else "",
                     f"{sea} season{'s' if sea != 1 else ''}",
                     f"{ep} eps",
                     f"\u2605 {item.get('rating')}" if item.get("rating") else "",
                     ", ".join((item.get("genres") or [])[:2])]
        return "  \u00b7  ".join(p for p in parts if p)

    # -------------------------------------------------------------- episodes
    def _episode_row(self, lay, e):
        row = QFrame()
        row.setObjectName("eprow")
        row.setStyleSheet(
            f"QFrame#eprow {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 10px; }}")
        rl = QHBoxLayout(row)
        rl.setContentsMargins(12, 6, 8, 6)
        rl.setSpacing(10)
        code = QLabel(f"S{e.get('season', 1):02d}E{e.get('episode', 0):02d}")
        code.setFont(F(10, "bold", MONO_FAMS))
        code.setStyleSheet(f"color: {ACCENT}; border: none;")
        code.setFixedWidth(60)
        rl.addWidget(code)
        title = QLabel((e.get("title") or f"Episode {e.get('episode', '')}")[:60])
        title.setFont(F(12, "bold"))
        title.setStyleSheet(f"color: {TEXT}; border: none;")
        rl.addWidget(title, 1)
        meta = "  \u00b7  ".join(x for x in (fmt_dur(e.get("duration_min")),
                                            fmt_size(e.get("size"))) if x)
        mlbl = QLabel(meta)
        mlbl.setFont(F(9, family=MONO_FAMS))
        mlbl.setStyleSheet(f"color: {SUBTLE}; border: none;")
        rl.addWidget(mlbl)
        path = e.get("path", "")
        rl.addWidget(self._btn("\u25b6 PLAY", ACCENT, ACCENT_HI, "#ffffff", height=32,
                               width=84, font=F(10, "bold"), radius=8,
                               clicked=lambda: self.play_path(path)))
        rl.addWidget(self._btn("\U0001F4C1", CARD2, LINE, TEXT, height=32, width=40,
                               font=F(12), radius=8, clicked=lambda: open_folder(path)))
        lay.addWidget(row)

    # -------------------------------------------------------------- helpers
    def _primary_path(self, item, kind):
        if kind == "series" or item.get("episodes"):
            eps = item.get("episodes", [])
            return eps[0]["path"] if eps else item.get("path", "")
        return item.get("path", "")

    def play_path(self, path):
        if not path:
            self.toast("No playable file for this item", error=True)
            return
        opts = playback_options(self.settings)
        ok, msg = scanner.play(path, prefer_vlc=self.use_vlc, **opts)
        if not ok:
            self.toast("Can't play: " + msg, error=True)
            if self.use_vlc:
                ok2, msg2 = scanner.open_default(path)
                if ok2:
                    self.toast("Opened with default player instead")
                else:
                    self.toast("Default player also failed: " + msg2, error=True)

    def open_detail(self, item, kind):
        if self._detail is None:
            self._detail = DetailOverlay(self.main, self)
        self._detail.present(item, kind)

    def _menu(self, pos, item, kind):
        title = item.get("title", "")
        year = item.get("year")

        def act(menu, text, slot):
            a = QAction(text, menu)
            a.triggered.connect(slot)
            menu.addAction(a)
            return a

        m = QMenu(self)
        act(m, "\u25b6  Play" + (" (VLC)" if self.use_vlc else ""),
            lambda: self.play_path(self._primary_path(item, kind)))
        act(m, "\U0001F4CB  Details", lambda: self.open_detail(item, kind))
        act(m, "\U0001F4C1  Open folder", lambda: open_folder(item.get("path", "")))
        m.addSeparator()
        info = m.addMenu("\U0001F310  More info / watch links")
        for name, url in WEB_SITES:
            act(info, "   " + name, lambda u=url: open_site(u, title, year))
        m.addSeparator()
        act(m, "\U0001F5BC  Set artwork...", lambda: self.set_cover(item, kind))
        rm = act(m, "\u274C  Remove from library", lambda: self.remove_item(item, kind))
        rm.setForeground(QBrush(QColor(DANGER)))
        m.exec(pos)

    def set_cover(self, item, kind):
        f, _ = QFileDialog.getOpenFileName(
            self, "Pick an image (16:9 looks best)", "",
            "Images (*.png *.jpg *.jpeg *.webp);;All files (*.*)")
        if not f:
            return
        try:
            scanner.COVERS_DIR.mkdir(parents=True, exist_ok=True)
            dest = scanner.COVERS_DIR / (scanner._cover_key(
                f"manual|{kind}|{item.get('title')}|{f}") + Path(f).suffix)
            dest.write_bytes(Path(f).read_bytes())
        except Exception as e:
            self.toast("Could not set artwork: " + str(e), error=True)
            return
        db = scanner.load() or self.db
        for coll in ("movies", "series"):
            for x in db.get(coll, []):
                if x.get("id") == item.get("id"):
                    x["cover"] = str(dest)
        scanner.save(db)
        self.db = scanner.load() or db
        self._img_cache.clear()
        self.render_content()
        self.toast("Artwork updated")

    def remove_item(self, item, kind):
        resp = QMessageBox.question(
            self, "Remove", "Remove from the library? Files on disk are not deleted.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if resp != QMessageBox.Yes:
            return
        db = scanner.load() or self.db
        if kind == "movie":
            paths = [item.get("path", "")]
            db["movies"] = [m for m in db.get("movies", []) if m.get("id") != item.get("id")]
        else:
            paths = [e.get("path", "") for e in item.get("episodes", [])]
            db["series"] = [s for s in db.get("series", []) if s.get("id") != item.get("id")]
        hidden = db.setdefault("settings", {}).setdefault("hidden", [])
        for p in paths:
            if p and p not in hidden:
                hidden.append(p)
        scanner.save(db)
        self.db = scanner.load() or db
        self._img_cache.clear()
        self._rebuild_tree()
        self.render_content()
        self.toast("Removed from library")


# ===========================================================================
# Detail overlay
# ===========================================================================
class DetailOverlay(QFrame):
    """Full-area detail view that slides over the library grid inside the main
    window, so opening a card feels like the card expanding in place."""

    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self._item = None
        self._kind = "movie"
        self.setObjectName("detail")
        self.setStyleSheet(f"QFrame#detail {{ background: {BG}; }}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        head = QFrame(self)
        head.setStyleSheet(f"background: {TOPBAR};")
        head.setFixedHeight(56)
        hl = QHBoxLayout(head)
        hl.setContentsMargins(16, 10, 16, 10)
        hl.setSpacing(10)
        back = self.app._btn("\u2190  BACK", BTN2, BTN2_HI, TEXT, height=36, width=104,
                             font=F(11, "bold"), radius=10, clicked=self.dismiss)
        hl.addWidget(back)
        self.head_title = QLabel("")
        self.head_title.setFont(F(15, "bold", HEAD_FAMS))
        self.head_title.setStyleSheet(f"color: {TEXT};")
        hl.addWidget(self.head_title)
        hl.addStretch(1)
        lay.addWidget(head)

        self.hero = DrawLabel(self._draw_hero, 90, self)
        self.hero.setMinimumHeight(280)
        self.hero.setMaximumHeight(320)
        self.hero.setScaledContents(True)
        self.hero.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        lay.addWidget(self.hero)

        self.scroll = QScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll_host = QWidget()
        self.scroll_lay = QVBoxLayout(self.scroll_host)
        self.scroll_lay.setContentsMargins(0, 0, 0, 20)
        self.scroll_lay.setSpacing(0)
        self.scroll_lay.addStretch(1)
        self.scroll.setWidget(self.scroll_host)
        lay.addWidget(self.scroll, 1)

    # ---------------------------------------------------------- show / hide
    def present(self, item, kind):
        self._item = item
        self._kind = kind
        self.head_title.setText((item.get("title") or "Details")[:70])
        self.setGeometry(self.app.main.rect())
        super().show()
        self.raise_()
        self._fill()
        self.hero.kick(10)

    def dismiss(self):
        self.hide()

    def _wrap_width(self):
        return max(420, self.width() - 90)

    # ---------------------------------------------------------------- body
    def _fill(self):
        clear_layout(self.scroll_lay)
        item, kind = self._item, self._kind
        accent = ACCENT if kind == "movie" else ACCENT2
        accent_hi = ACCENT_HI if kind == "movie" else ACCENT2_HI
        path = self.app._primary_path(item, kind)

        act = QWidget()
        al = QHBoxLayout(act)
        al.setContentsMargins(26, 18, 26, 4)
        al.setSpacing(10)
        al.addWidget(self.app._btn(
            "\u25b6  PLAY" + ("  (VLC)" if self.app.use_vlc else ""),
            accent, accent_hi, "#ffffff", height=46, width=184, font=F(12, "bold"),
            radius=10, clicked=lambda: self.app.play_path(path)))
        al.addWidget(self.app._btn(
            "\U0001F4C1  FOLDER", BTN2, BTN2_HI, TEXT, height=46, width=144,
            font=F(12, "bold"), radius=10,
            clicked=lambda: open_folder(item.get("path", ""))))
        al.addStretch(1)
        self.scroll_lay.addWidget(act)

        genres = item.get("genres") or []
        if genres or item.get("rating"):
            chips = QWidget()
            cl = QHBoxLayout(chips)
            cl.setContentsMargins(26, 12, 26, 0)
            cl.setSpacing(8)
            for g in genres[:8]:
                c = QLabel(g)
                c.setFont(F(10, "bold", MONO_FAMS))
                c.setStyleSheet(
                    f"background: {CARD2}; color: {TEXT}; border-radius: 8px; padding: 5px 12px;")
                cl.addWidget(c)
            if item.get("rating"):
                r = QLabel(f"\u2605 {item['rating']}")
                r.setFont(F(10, "bold", MONO_FAMS))
                r.setStyleSheet(
                    "background: #20240f; color: #e9d27a; border-radius: 8px; padding: 5px 12px;")
                cl.addWidget(r)
            cl.addStretch(1)
            self.scroll_lay.addWidget(chips)

        ov = (item.get("overview") or "").strip()
        if ov:
            lbl = QLabel(ov)
            lbl.setWordWrap(True)
            lbl.setFont(F(12))
            lbl.setStyleSheet(f"color: {MUTED};")
            lbl.setContentsMargins(26, 16, 26, 0)
            self.scroll_lay.addWidget(lbl)

        meta = self.app._meta_line(item, kind)
        if kind == "movie" and item.get("size"):
            meta = "  \u00b7  ".join(x for x in (meta, fmt_size(item.get("size"))) if x)
        if meta:
            mlbl = QLabel(meta)
            mlbl.setFont(F(10, family=MONO_FAMS))
            mlbl.setStyleSheet(f"color: {SUBTLE};")
            mlbl.setContentsMargins(26, 14, 26, 0)
            self.scroll_lay.addWidget(mlbl)
        if item.get("path"):
            plbl = QLabel(item.get("path", ""))
            plbl.setWordWrap(True)
            plbl.setFont(F(9, family=MONO_FAMS))
            plbl.setStyleSheet("color: #6b6b78;")
            plbl.setContentsMargins(26, 8, 26, 0)
            self.scroll_lay.addWidget(plbl)

        if kind == "series":
            self._episodes(item, accent, accent_hi)

        self.scroll_lay.addStretch(1)

    def _episodes(self, item, accent, accent_hi):
        eps = item.get("episodes", [])
        cap = QLabel("EPISODES")
        cap.setFont(F(14, "bold", HEAD_FAMS))
        cap.setStyleSheet(f"color: {TEXT};")
        cap.setContentsMargins(26, 22, 26, 6)
        self.scroll_lay.addWidget(cap)
        if not eps:
            lbl = QLabel("No episodes indexed.")
            lbl.setFont(F(11))
            lbl.setStyleSheet(f"color: {MUTED};")
            lbl.setContentsMargins(26, 0, 26, 0)
            self.scroll_lay.addWidget(lbl)
            return
        by_season = {}
        for e in eps:
            by_season.setdefault(e.get("season", 1), []).append(e)
        for season in sorted(by_season):
            slbl = QLabel(f"SEASON {season}")
            slbl.setFont(F(10, "bold", MONO_FAMS))
            slbl.setStyleSheet(f"color: {accent};")
            slbl.setContentsMargins(26, 12, 26, 4)
            self.scroll_lay.addWidget(slbl)
            for e in sorted(by_season[season], key=lambda x: x.get("episode", 0)):
                row = QFrame()
                row.setObjectName("deperow")
                row.setStyleSheet(
                    f"QFrame#deperow {{ background: {CARD}; border: 1px solid {LINE};"
                    f" border-radius: 10px; }}")
                rl = QHBoxLayout(row)
                rl.setContentsMargins(14, 6, 14, 6)
                rl.setSpacing(10)
                code = QLabel(f"S{e.get('season', 1):02d}E{e.get('episode', 0):02d}")
                code.setFont(F(10, "bold", MONO_FAMS))
                code.setStyleSheet(f"color: {accent}; border: none;")
                code.setFixedWidth(60)
                rl.addWidget(code)
                inf = QWidget()
                il = QVBoxLayout(inf)
                il.setContentsMargins(0, 0, 0, 0)
                il.setSpacing(0)
                tt = QLabel((e.get("title") or "?")[:60])
                tt.setFont(F(11, "bold"))
                tt.setStyleSheet(f"color: {TEXT}; border: none;")
                mm = QLabel("  \u00b7  ".join(x for x in (fmt_dur(e.get("duration_min")),
                                                          fmt_size(e.get("size"))) if x))
                mm.setFont(F(8, family=MONO_FAMS))
                mm.setStyleSheet(f"color: {SUBTLE}; border: none;")
                il.addWidget(tt)
                il.addWidget(mm)
                rl.addWidget(inf, 1)
                p1 = e.get("path", "")
                rl.addWidget(self.app._btn("\u25b6 PLAY", accent, accent_hi, "#ffffff",
                                           height=32, width=84, font=F(10, "bold"), radius=8,
                                           clicked=lambda p=p1: self.app.play_path(p)))
                rl.addWidget(self.app._btn("\U0001F4C1", CARD2, LINE, TEXT, height=32,
                                           width=42, font=F(12), radius=8,
                                           clicked=lambda p=p1: open_folder(p)))
                wrap = QWidget()
                wl = QVBoxLayout(wrap)
                wl.setContentsMargins(26, 3, 26, 3)
                wl.addWidget(row)
                self.scroll_lay.addWidget(wrap)

    # ---------------------------------------------------------------- hero
    def _draw_hero(self):
        item = self._item
        if not item:
            return
        kind = self._kind
        w = max(self.hero.width(), 500)
        h = max(self.hero.height(), 200)
        img = self.app._load_cover_img(item.get("cover", ""), w, h, item.get("title", ""))
        img = ImageEnhance.Brightness(img.convert("RGB")).enhance(0.62).convert("RGBA")
        shade = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        sd = ImageDraw.Draw(shade)
        for y in range(int(h * 0.30), h):
            a = int(238 * ((y - h * 0.30) / (h * 0.70)) ** 1.25)
            sd.line([(0, y), (w, y)], fill=(11, 11, 15, min(a, 238)))
        for x in range(min(w, 420)):
            a = int(150 * (1 - x / 420) ** 1.3)
            if a > 0:
                sd.line([(x, 0), (x, h)], fill=(11, 11, 15, a))
        img = Image.alpha_composite(img, shade)
        d = ImageDraw.Draw(img)
        badge = "SERIES" if kind == "series" else "MOVIE"
        d.text((34, h - 120), badge, font=_font(14, True),
               fill=ACCENT2_RGB if kind == "series" else ACCENT_RGB)
        d.text((34, h - 98), item.get("title", "")[:60], font=_font(36, True), fill=(246, 246, 248))
        d.text((36, h - 50), self.app._meta_line(item, kind), font=_font(15), fill=(200, 200, 208))
        try:
            self.hero.setPixmap(pil_to_pixmap(img.convert("RGB")))
        except Exception:
            pass


# ===========================================================================
# Settings window
# ===========================================================================
class SettingsWindow(QDialog):
    """Runtime settings - theme, card size / resolution and layout tweaks."""

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.work = dict(app.settings)
        self.setWindowTitle("Settings")
        self.resize(620, 800)
        self.setMinimumSize(560, 640)
        self.setStyleSheet(f"QDialog {{ background: {BG}; }}")
        self._sliders = {}
        self._labels = {}
        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(0, 0, 0, 0)
        self._root.setSpacing(0)
        self._build()

    # -------------------------------------------------------------- pieces
    def _section(self, lay, text):
        lbl = QLabel(text)
        lbl.setFont(F(10, "bold", MONO_FAMS))
        lbl.setStyleSheet(f"color: {SUBTLE};")
        lbl.setContentsMargins(8, 16, 8, 6)
        lay.addWidget(lbl)

    def _slider(self, lay, key, label, value, lo, hi, step=1):
        wrap = QWidget()
        wl = QVBoxLayout(wrap)
        wl.setContentsMargins(8, 3, 8, 3)
        wl.setSpacing(2)
        top = QWidget()
        tl = QHBoxLayout(top)
        tl.setContentsMargins(0, 0, 0, 0)
        lb = QLabel(label)
        lb.setFont(F(11))
        lb.setStyleSheet(f"color: {MUTED};")
        val = QLabel(str(value))
        val.setFont(F(10, "bold", MONO_FAMS))
        val.setStyleSheet(f"color: {ACCENT};")
        tl.addWidget(lb)
        tl.addStretch(1)
        tl.addWidget(val)
        wl.addWidget(top)
        s = QSlider(Qt.Horizontal)
        s.setMinimum(lo)
        s.setMaximum(hi)
        if step > 1:
            s.setSingleStep(step)
            s.setPageStep(step)
        s.setValue(int(value))
        s.valueChanged.connect(lambda v, k=key: self._on_slide(k, v))
        wl.addWidget(s)
        lay.addWidget(wrap)
        self._sliders[key] = s
        self._labels[key] = val

    def _on_slide(self, key, v):
        lb = self._labels.get(key)
        if lb is not None:
            lb.setText(str(int(v)))

    def _sval(self, key, default=0):
        s = self._sliders.get(key)
        return s.value() if s is not None else int(default)

    def _set_slider(self, key, value):
        s = self._sliders.get(key)
        if s is not None:
            s.setValue(int(value))
        lb = self._labels.get(key)
        if lb is not None:
            lb.setText(str(int(value)))

    # -------------------------------------------------------------- build
    def _build(self):
        clear_layout(self._root)
        self._sliders = {}
        self._labels = {}

        head = QFrame(self)
        head.setStyleSheet(f"background: {TOPBAR};")
        head.setFixedHeight(66)
        hl = QHBoxLayout(head)
        hl.setContentsMargins(22, 12, 22, 12)
        hl.setSpacing(12)
        ico = QLabel("\u2699")
        ico.setFont(F(24, "bold", HEAD_FAMS))
        ico.setStyleSheet(f"color: {ACCENT}; border: none;")
        hl.addWidget(ico)
        tt = QWidget()
        tl = QVBoxLayout(tt)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(0)
        t1 = QLabel("SETTINGS")
        t1.setFont(F(17, "bold", HEAD_FAMS))
        t1.setStyleSheet(f"color: {TEXT}; border: none;")
        t2 = QLabel("LOOK, SIZE & QUALITY - NO CODE NEEDED")
        t2.setFont(F(8, "bold", MONO_FAMS))
        t2.setStyleSheet(f"color: {SUBTLE}; border: none;")
        tl.addWidget(t1)
        tl.addWidget(t2)
        hl.addWidget(tt)
        hl.addStretch(1)
        self._root.addWidget(head)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        host = QWidget()
        body = QVBoxLayout(host)
        body.setContentsMargins(10, 8, 10, 8)
        body.setSpacing(0)
        scroll.setWidget(host)
        self._root.addWidget(scroll, 1)

        # theme ---------------------------------------------------------
        self._section(body, "APPEARANCE / THEME")
        trow = QWidget()
        trl = QHBoxLayout(trow)
        trl.setContentsMargins(4, 0, 4, 4)
        trl.setSpacing(8)
        for key, label in THEME_LABELS:
            active = self.work.get("theme") == key
            b = self.app._btn(label, ACCENT if active else CARD,
                              ACCENT_HI if active else CARD2,
                              "#ffffff" if active else TEXT, height=46,
                              font=F(12, "bold"), radius=12,
                              border_color=LINE, clicked=lambda k=key: self._set_theme(k))
            trl.addWidget(b, 1)
        body.addWidget(trow)

        # scan folders --------------------------------------------------
        self._section(body, "SCAN FOLDERS")
        fwrap = QWidget()
        fl = QVBoxLayout(fwrap)
        fl.setContentsMargins(8, 0, 8, 4)
        fl.setSpacing(3)
        folders = []
        try:
            db = self.app.db if isinstance(getattr(self.app, "db", None), dict) \
                else scanner.load() or scanner.empty_db()
            folders = list(db.get("settings", {}).get("folders", []))
        except Exception:
            folders = []
        if not folders:
            lbl = QLabel("No folders configured.")
            lbl.setFont(F(11))
            lbl.setStyleSheet(f"color: {MUTED};")
            fl.addWidget(lbl)
        for folder in folders:
            row = QFrame()
            row.setObjectName("frow")
            row.setStyleSheet(
                f"QFrame#frow {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 10px; }}")
            rl = QHBoxLayout(row)
            rl.setContentsMargins(10, 6, 8, 6)
            rl.setSpacing(6)
            exists = Path(folder).exists()
            dot = QLabel("\u25cf")
            dot.setFont(F(10))
            dot.setFixedWidth(20)
            dot.setStyleSheet(
                f"color: {ACCENT2 if exists else DANGER}; border: none;")
            rl.addWidget(dot)
            pathlbl = QLabel(folder)
            pathlbl.setFont(F(10, family=MONO_FAMS))
            pathlbl.setStyleSheet(f"color: {TEXT if exists else MUTED}; border: none;")
            rl.addWidget(pathlbl, 1)
            rl.addWidget(self.app._btn("Remove", CARD2, BTN2_HI, TEXT, height=30, width=72,
                                       font=F(10, "bold"), radius=8,
                                       clicked=lambda p=folder: self._remove_folder(p)))
            fl.addWidget(row)
        body.addWidget(fwrap)
        arow = QWidget()
        arl = QHBoxLayout(arow)
        arl.setContentsMargins(8, 4, 8, 0)
        arl.setSpacing(10)
        arl.addWidget(self.app._btn("+  Add Folder", ACCENT, ACCENT_HI, "#ffffff",
                                    height=38, font=F(11, "bold"), radius=10,
                                    clicked=self._add_folder))
        note = QLabel("Add folders then run SCAN to index them.")
        note.setFont(F(10))
        note.setStyleSheet(f"color: {SUBTLE};")
        arl.addWidget(note)
        arl.addStretch(1)
        body.addWidget(arow)

        # vlc ------------------------------------------------------------
        self._section(body, "VLC PLAYER (LINUX/WINDOWS)")
        vwrap = QWidget()
        vl = QVBoxLayout(vwrap)
        vl.setContentsMargins(8, 0, 8, 4)
        vl.setSpacing(6)
        detected = scanner.vlc_exe() or ""
        self._vlc_status_lbl = QLabel(
            f"Detected: {detected}" if detected
            else "Not detected. Install VLC or set path manually.")
        self._vlc_status_lbl.setWordWrap(True)
        self._vlc_status_lbl.setFont(F(10, family=MONO_FAMS))
        self._vlc_status_lbl.setStyleSheet(f"color: {ACCENT2 if detected else DANGER};")
        vl.addWidget(self._vlc_status_lbl)
        vrow = QWidget()
        vrl = QHBoxLayout(vrow)
        vrl.setContentsMargins(0, 0, 0, 0)
        vrl.setSpacing(8)
        self.vlc_edit = QLineEdit()
        self.vlc_edit.setFixedHeight(38)
        self.vlc_edit.setText(str(self.work.get("vlc_path", "")))
        self.vlc_edit.setPlaceholderText(
            "Auto-detect (or enter /usr/bin/vlc, flatpak run org.videolan.VLC)")
        vrl.addWidget(self.vlc_edit, 1)
        vrl.addWidget(self.app._btn("Browse", CARD, CARD2, TEXT, height=38, width=84,
                                    font=F(11, "bold"), radius=10, border_color=LINE,
                                    clicked=self._browse_vlc))
        vrl.addWidget(self.app._btn("Auto", CARD, CARD2, TEXT, height=38, width=70,
                                    font=F(11, "bold"), radius=10, border_color=LINE,
                                    clicked=self._autodetect_vlc))
        vrl.addWidget(self.app._btn("Test", CARD, CARD2, TEXT, height=38, width=70,
                                    font=F(11, "bold"), radius=10, border_color=LINE,
                                    clicked=self._test_vlc))
        vl.addWidget(vrow)

        brow = QWidget()
        brl = QHBoxLayout(brow)
        brl.setContentsMargins(0, 10, 0, 2)
        brl.setSpacing(18)
        self.one_check = QCheckBox("Reuse one VLC window")
        self.one_check.setFont(F(11))
        self.one_check.setChecked(bool(self.work.get("vlc_one_instance", True)))
        self.resume_check = QCheckBox("Resume where I left off")
        self.resume_check.setFont(F(11))
        self.resume_check.setChecked(bool(self.work.get("vlc_resume", True)))
        brl.addWidget(self.one_check)
        brl.addWidget(self.resume_check)
        brl.addStretch(1)
        vl.addWidget(brow)

        prow = QWidget()
        prl = QHBoxLayout(prow)
        prl.setContentsMargins(0, 6, 0, 2)
        prl.setSpacing(8)
        plbl = QLabel("Resume status port (loopback only)")
        plbl.setFont(F(11))
        plbl.setStyleSheet(f"color: {MUTED};")
        prl.addWidget(plbl)
        self.port_edit = QLineEdit(str(self.work.get("vlc_http_port", 47913)))
        self.port_edit.setFixedSize(90, 32)
        self.port_edit.setFont(F(10, family=MONO_FAMS))
        prl.addWidget(self.port_edit)
        pnote = QLabel("Resume needs VLC started by this app.")
        pnote.setFont(F(10))
        pnote.setStyleSheet(f"color: {SUBTLE};")
        prl.addWidget(pnote)
        prl.addStretch(1)
        vl.addWidget(prow)
        body.addWidget(vwrap)

        # card size & resolution ---------------------------------------
        self._section(body, "CARD SIZE & RESOLUTION")
        rrow = QWidget()
        rrl = QHBoxLayout(rrow)
        rrl.setContentsMargins(4, 0, 4, 6)
        rrl.setSpacing(6)
        rlbl = QLabel("Aspect ratio")
        rlbl.setFont(F(11))
        rlbl.setStyleSheet(f"color: {MUTED};")
        rrl.addWidget(rlbl)
        for label, ratio in (("16:9", 16 / 9), ("16:10", 16 / 10),
                             ("4:3", 4 / 3), ("21:9", 21 / 9)):
            rrl.addWidget(self.app._btn(label, CARD, CARD2, TEXT, height=32, width=62,
                                        font=F(10, "bold", MONO_FAMS), radius=8,
                                        border_color=LINE,
                                        clicked=lambda r=ratio: self._set_ratio(r)))
        rrl.addStretch(1)
        body.addWidget(rrow)

        self._slider(body, "w", "Card width", int(self.work.get("card_w", CARD_W)), 180, 620)
        self._slider(body, "h", "Card height", int(self.work.get("card_h", CARD_H)), 110, 400)
        self._slider(body, "gap", "Spacing between cards", int(self.work.get("card_gap", CARD_GAP)), 4, 48)
        self._slider(body, "hero", "Hero banner height", int(self.work.get("hero_h", HERO_H)), 200, 560)
        self._slider(body, "up", "Image sharpness / upscale (%)",
                     int(round(float(self.work.get("upscale", 1.0)) * 100)), 100, 200, step=5)
        self._slider(body, "cols", "Columns  (0 = automatic)",
                     int(self.work.get("max_cols", 0)), 0, 8)

        foot = QWidget()
        fl2 = QHBoxLayout(foot)
        fl2.setContentsMargins(18, 8, 18, 16)
        fl2.setSpacing(10)
        fl2.addWidget(self.app._btn("RESET", CARD, CARD2, TEXT, height=44, width=110,
                                    font=F(11, "bold"), radius=10, border_color=LINE,
                                    clicked=self._reset))
        fl2.addStretch(1)
        fl2.addWidget(self.app._btn("\u2713  APPLY", ACCENT, ACCENT_HI, "#ffffff",
                                    height=44, width=150, font=F(11, "bold"), radius=10,
                                    clicked=self._apply))
        fl2.addWidget(self.app._btn("CLOSE", CARD, CARD2, TEXT, height=44, width=110,
                                    font=F(11, "bold"), radius=10, border_color=LINE,
                                    clicked=self.hide))
        self._root.addWidget(foot)

    # -------------------------------------------------------------- actions
    def _collect(self):
        try:
            port = int(self.port_edit.text().strip()) if hasattr(self, "port_edit") \
                else int(self.work.get("vlc_http_port", 47913))
        except Exception:
            port = 47913
        if not (1 <= port <= 65535):
            port = 47913
        self.work.update({
            "card_w": self._sval("w", CARD_W), "card_h": self._sval("h", CARD_H),
            "card_gap": self._sval("gap", CARD_GAP), "hero_h": self._sval("hero", HERO_H),
            "upscale": self._sval("up", 100) / 100.0, "max_cols": self._sval("cols", 0),
            "vlc_path": (self.vlc_edit.text() or "").strip()
            if hasattr(self, "vlc_edit") else self.work.get("vlc_path", ""),
            "vlc_one_instance": bool(self.one_check.isChecked())
            if hasattr(self, "one_check") else bool(self.work.get("vlc_one_instance", True)),
            "vlc_resume": bool(self.resume_check.isChecked())
            if hasattr(self, "resume_check") else bool(self.work.get("vlc_resume", True)),
            "vlc_http_port": port,
        })
        return dict(self.work)

    def _set_theme(self, key):
        self._collect()
        self.work["theme"] = key
        self.app.apply_settings(dict(self.work))
        self.setStyleSheet(f"QDialog {{ background: {BG}; }}")
        self._build()

    def _set_ratio(self, ratio):
        w = self._sval("w", CARD_W)
        h = max(80, int(round(w / ratio)))
        self._set_slider("h", h)

    def _add_folder(self):
        folder = QFileDialog.getExistingDirectory(
            self, "Select a folder with movies / series")
        if not folder:
            return
        db = self.app.db if isinstance(getattr(self.app, "db", None), dict) \
            else scanner.load() or scanner.empty_db()
        folders = db.setdefault("settings", {}).setdefault(
            "folders", list(scanner.DEFAULT_FOLDERS))
        if folder not in folders:
            folders.append(folder)
            scanner.save(db)
            self.app.db = scanner.load() or db
            self.app._rebuild_tree()
            self.app.toast("Folder added  -  run SCAN to index it")
        else:
            self.app.toast("Folder already added")
        self._collect()
        self._build()

    def _remove_folder(self, folder):
        db = self.app.db if isinstance(getattr(self.app, "db", None), dict) \
            else scanner.load() or scanner.empty_db()
        folders = db.setdefault("settings", {}).setdefault(
            "folders", list(scanner.DEFAULT_FOLDERS))
        if folder in folders:
            folders.remove(folder)
            scanner.save(db)
            self.app.db = scanner.load() or db
            self.app._rebuild_tree()
            self.app.toast("Folder removed  -  run SCAN to refresh")
        self._collect()
        self._build()

    def _browse_vlc(self):
        p, _ = QFileDialog.getOpenFileName(self, "Select VLC executable", "")
        if p:
            self.vlc_edit.setText(p)
            self._collect()

    def _autodetect_vlc(self):
        self.vlc_edit.setText("")
        self._collect()
        scanner.set_vlc_path("")
        found = scanner.vlc_exe() or ""
        self._vlc_status_lbl.setText(
            f"Detected: {found}" if found else "Not detected. Install VLC or set path manually.")
        self._vlc_status_lbl.setStyleSheet(f"color: {ACCENT2 if found else DANGER};")
        self.app.toast("VLC: " + (found if found else "not found"))

    def _test_vlc(self):
        """Run VLC --version in the background and report the result."""
        self._collect()
        scanner.set_vlc_path((self.vlc_edit.text() or "").strip())
        self._vlc_status_lbl.setText("Testing VLC...")
        self._vlc_status_lbl.setStyleSheet(f"color: {SUBTLE};")
        result = {}

        def work():
            result["value"] = scanner.vlc_probe()

        threading.Thread(target=work, daemon=True).start()

        def check():
            if "value" not in result:
                QTimer.singleShot(120, check)
                return
            ok, path, detail = result["value"]
            if ok:
                self._vlc_status_lbl.setText(f"OK: {path}\n{detail}")
                self._vlc_status_lbl.setStyleSheet(f"color: {ACCENT2};")
                self.app.toast("VLC is working")
            else:
                self._vlc_status_lbl.setText(f"VLC test failed: {detail}")
                self._vlc_status_lbl.setStyleSheet(f"color: {DANGER};")
                self.app.toast("VLC test failed", error=True)

        QTimer.singleShot(120, check)

    def _apply(self):
        self.app.apply_settings(self._collect())
        try:
            self.app.toast("Settings applied")
        except Exception:
            pass

    def _reset(self):
        self.work = dict(DEFAULT_SETTINGS)
        self.app.apply_settings(dict(self.work))
        self.setStyleSheet(f"QDialog {{ background: {BG}; }}")
        self._build()


def _open_from_args():
    """Handle 'Open with', drag-onto-exe and ``app movie.mkv`` launches."""
    settings = ensure_vlc_password(load_app_settings())
    opts = playback_options(settings)
    for raw in sys.argv[1:]:
        if raw.startswith("-"):
            continue
        target = raw
        if raw.lower().startswith("file://"):
            try:
                target = unquote(urlparse(raw).path)
            except Exception:
                target = raw
        try:
            p = Path(target).expanduser()
        except Exception:
            continue
        try:
            if not p.exists():
                continue
        except Exception:
            continue
        if p.is_dir():
            db = scanner.load() or scanner.empty_db()
            folders = db.setdefault("settings", {}).setdefault(
                "folders", list(scanner.DEFAULT_FOLDERS))
            if str(p) not in folders:
                folders.append(str(p))
                scanner.save(db)
        elif scanner.vlc_exe():
            scanner.play(str(p), prefer_vlc=True, **opts)
        else:
            scanner.open_default(str(p))
        break


def main():
    _open_from_args()
    try:
        app = QApplication.instance() or QApplication(sys.argv)
        app.setApplicationName("Movies & Series Library")
        if not app.style().objectName().lower().startswith("fusion"):
            app.setStyle("Fusion")
        win = App()
        win.show()
        sys.exit(app.exec())
    except Exception:
        import traceback
        import datetime as _dt
        try:
            (APP_DIR / "movie_lib_crash.log").write_text(
                f"[{_dt.datetime.now()}]\n{traceback.format_exc()}", encoding="utf-8")
        except Exception:
            pass
        try:
            QMessageBox.critical(None, "Movies & Series Library Error", traceback.format_exc())
        except Exception:
            traceback.print_exc()


if __name__ == "__main__":
    main()

