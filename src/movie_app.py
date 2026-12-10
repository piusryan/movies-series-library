"""
Movies & Series Library - Netflix-style desktop UI.

Visual layer over ``movie_library/scanner.py``:
  * 16:9 landscape cards (backdrops / video frames), never posters
  * a tree sidebar to navigate  Movies > genre, Series > show > season, Folders
  * metadata (genres / rating / synopsis) pulled from .env APIs (TMDB/OMDb)
    with Groq AI genre-tagging as a fallback
  * playback always goes through VLC when it is installed
"""

import os
import sys
import json
import threading
import subprocess
import webbrowser
from pathlib import Path
from urllib.parse import quote_plus

import tkinter as tk
from tkinter import messagebox, filedialog

import customtkinter as ctk
from PIL import Image, ImageTk, ImageFilter, ImageEnhance, ImageDraw, ImageFont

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

if sys.platform.startswith("win"):
    HEAD = "Bahnschrift"
    BODY = "Segoe UI"
    MONO = "Consolas"
elif sys.platform == "darwin":
    HEAD = "Helvetica Neue"
    BODY = "Helvetica"
    MONO = "Menlo"
else:
    # Linux / Arch: DejaVu ships with virtually every distro; Tk falls back
    # gracefully if a family is missing.
    HEAD = "DejaVu Sans"
    BODY = "DejaVu Sans"
    MONO = "DejaVu Sans Mono"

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
    try:
        ctk.set_appearance_mode("light" if name == "light" else "dark")
    except Exception:
        pass


def apply_display(s):
    """Rebind the card / layout globals from a settings dict."""
    global CARD_W, CARD_H, CARD_GAP, HERO_H, UPSCALE, MAX_COLS
    CARD_W = int(s.get("card_w", CARD_W))
    CARD_H = int(s.get("card_h", CARD_H))
    CARD_GAP = int(s.get("card_gap", CARD_GAP))
    HERO_H = int(s.get("hero_h", HERO_H))
    UPSCALE = max(1.0, float(s.get("upscale", 1.0)))
    MAX_COLS = int(s.get("max_cols", 0))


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


apply_theme("dark")
apply_display(DEFAULT_SETTINGS)


def F(size, weight="normal", family=BODY):
    return (family, size, weight)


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
    names = ("arialbd.ttf", "seguisb.ttf") if bold else ("arial.ttf", "segoeui.ttf")
    for n in names:
        try:
            return ImageFont.truetype(n, size)
        except Exception:
            continue
    return ImageFont.load_default()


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


# ===========================================================================
# App
# ===========================================================================
class App(ctk.CTk):
    def __init__(self):
        self.settings = load_app_settings()
        apply_theme(self.settings.get("theme", "dark"))
        apply_display(self.settings)
        scanner.set_vlc_path(self.settings.get("vlc_path", ""))
        super().__init__(fg_color=BG)
        self.title("Movies & Series Library")
        self.geometry("1400x880")
        self.minsize(1080, 700)
        self.configure(fg_color=BG)

        self.db = scanner.load() or scanner.empty_db()
        self.filter = ("all",)
        self.use_vlc = bool(scanner.vlc_exe())
        self._scanning = False

        self._img_cache = {}
        self._hero_photo = None
        self._last_cols = None
        self._maximized = False
        self._normal_geo = None
        self._drag_offset = (0, 0)
        self._resize_dir = None
        self._resize_start = None
        # Custom frameless chrome is only reliable on Windows. On Linux/macOS
        # (X11, Wayland, Aqua) keep native window decorations instead.
        self._custom_chrome = (os.name == "nt")
        self._icon_img = None

        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self.render_content())

        self._load_icon()
        self._apply_custom_titlebar()
        self._show_intro()
        self.update_idletasks()
        self._build_ui()
        self._bind_resize()
        self.after(60, self._fade_in)
        self.after(250, self._startup)
        self.after(700, self._hide_intro)

    # ------------------------------------------------------------------ icon
    def _load_icon(self):
        self._ico_path = None
        try:
            base = Path(getattr(sys, "_MEIPASS", ASSETS))
            for ico in (base / "movie.ico", ASSETS / "movie.ico"):
                if ico.exists():
                    self._ico_path = str(ico)
                    if os.name == "nt":
                        self.iconbitmap(self._ico_path)
                    else:
                        # Tk on Linux has no .ico window-icon support; convert
                        # the embedded PNG-in-ICO to a PhotoImage.
                        im = Image.open(ico).convert("RGBA")
                        im.thumbnail((64, 64))
                        self._icon_img = ImageTk.PhotoImage(im)
                        self.iconphoto(True, self._icon_img)
                    break
        except Exception:
            self._ico_path = None

    # -------------------------------------------------------------- window
    def _apply_custom_titlebar(self):
        if not self._custom_chrome:
            return
        try:
            self.overrideredirect(True)
        except Exception:
            pass

    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        self._build_topbar()
        self._build_navbar()

        self.body = ctk.CTkFrame(self, corner_radius=0, fg_color=BG)
        self.body.grid(row=2, column=0, sticky="nsew")
        self.body.grid_columnconfigure(1, weight=1)
        self.body.grid_rowconfigure(0, weight=1)

        self._build_sidebar()
        self._build_main()
        self.after(80, self._initial_layout_fix)

    # ------------------------------------------------------------- top bar
    def _build_topbar(self):
        bar = ctk.CTkFrame(self, height=64, corner_radius=0, fg_color=TOPBAR)
        bar.grid(row=0, column=0, sticky="ew")
        bar.grid_propagate(False)
        bar.grid_columnconfigure(1, weight=1)
        bar.grid_rowconfigure(0, weight=1)
        self._titlebar = bar

        # brand ---------------------------------------------------------
        left = ctk.CTkFrame(bar, fg_color="transparent")
        left.grid(row=0, column=0, sticky="w", padx=(18, 10))
        badge = ctk.CTkFrame(left, width=34, height=34, corner_radius=10, fg_color=ACCENT)
        badge.pack(side="left")
        badge.pack_propagate(False)
        ctk.CTkLabel(badge, text="\u25b6", text_color="#ffffff",
                     font=(BODY, 13, "bold")).place(relx=0.5, rely=0.5, anchor="center")
        word = ctk.CTkFrame(left, fg_color="transparent")
        word.pack(side="left", padx=(12, 0))
        ctk.CTkLabel(word, text="MOVIES & SERIES", text_color=TEXT, font=(HEAD, 15, "bold"),
                     anchor="w").pack(anchor="w")
        ctk.CTkLabel(word, text="PERSONAL LIBRARY", text_color=SUBTLE, font=(MONO, 8, "bold"),
                     anchor="w").pack(anchor="w")

        # search --------------------------------------------------------
        mid = ctk.CTkFrame(bar, fg_color="transparent")
        mid.grid(row=0, column=1, sticky="nsew")
        search_box = ctk.CTkFrame(mid, width=360, height=42, fg_color=SEARCH,
                                  corner_radius=12, border_width=1, border_color=LINE)
        search_box.place(relx=0.5, rely=0.5, anchor="center")
        search_box.pack_propagate(False)
        ctk.CTkLabel(search_box, text="\u2315", text_color=SUBTLE, font=(BODY, 16)).pack(
            side="left", padx=(14, 0))
        self.search_entry = ctk.CTkEntry(
            search_box, textvariable=self.search_var,
            placeholder_text="Search movies, series, genres...",
            fg_color="transparent", border_width=0, text_color=TEXT,
            placeholder_text_color=SUBTLE, font=F(12))
        self.search_entry.pack(side="left", fill="both", expand=True, padx=(8, 10))

        # controls ------------------------------------------------------
        ctrls = ctk.CTkFrame(bar, fg_color="transparent")
        ctrls.grid(row=0, column=2, sticky="e", padx=(10, 14))
        self.vlc_btn = ctk.CTkButton(
            ctrls, text="\u25b6  VLC", width=86, height=38, corner_radius=10,
            fg_color=ACCENT if self.use_vlc else CARD2,
            hover_color=ACCENT_HI if self.use_vlc else CARD,
            text_color="#ffffff", font=F(11, "bold"), command=self._toggle_vlc)
        self.vlc_btn.pack(side="left", padx=(0, 10))
        self.scan_btn = ctk.CTkButton(
            ctrls, text="\u27f3  SCAN", width=98, height=38, corner_radius=10,
            fg_color=CARD2, hover_color=CARD, border_width=1, border_color=LINE,
            text_color=TEXT, font=F(11, "bold"), command=self.scan_now)
        self.scan_btn.pack(side="left", padx=(0, 14))
        ctk.CTkFrame(ctrls, width=1, height=26, fg_color=LINE, corner_radius=0).pack(
            side="left", padx=(0, 10))
        self._title_btn(ctrls, "\u2013", self._minimize).pack(side="left", padx=2)
        self._title_btn(ctrls, "\u25a1", self._toggle_maximize).pack(side="left", padx=2)
        self._title_btn(ctrls, "\u00d7", self._close_app, hover=CLOSE_HI,
                        hover_text="#ffffff").pack(side="left", padx=2)

        ctk.CTkFrame(bar, height=1, fg_color=LINE, corner_radius=0).place(
            relx=0, rely=1.0, anchor="sw", relwidth=1.0)

        for w in (bar, left, word, badge, mid):
            w.bind("<ButtonPress-1>", self._start_move)
            w.bind("<B1-Motion>", self._on_move)
            w.bind("<Double-Button-1>", lambda _e: self._toggle_maximize())
        for child in list(badge.winfo_children()) + list(word.winfo_children()):
            child.bind("<ButtonPress-1>", self._start_move)
            child.bind("<B1-Motion>", self._on_move)
            child.bind("<Double-Button-1>", lambda _e: self._toggle_maximize())

    def _title_btn(self, parent, text, command, hover=CARD2, hover_text=None):
        b = ctk.CTkButton(parent, text=text, width=42, height=38, corner_radius=10,
                          fg_color="transparent", hover_color=hover, text_color=MUTED,
                          font=F(14, "bold"), command=command)
        b.bind("<Enter>", lambda _e: b.configure(text_color=hover_text or TEXT))
        b.bind("<Leave>", lambda _e: b.configure(text_color=MUTED))
        return b

    def _start_move(self, event):
        if self._maximized:
            return
        self._drag_offset = (event.x_root - self.winfo_x(), event.y_root - self.winfo_y())

    def _on_move(self, event):
        if self._maximized:
            return
        self.geometry(f"+{event.x_root - self._drag_offset[0]}+{event.y_root - self._drag_offset[1]}")

    def _minimize(self):
        if not self._custom_chrome:
            try:
                self.iconify()
            except Exception:
                pass
            return
        self.overrideredirect(False)
        self.iconify()

        def restore():
            if not self.winfo_exists():
                return
            if str(self.state()) == "iconic":
                self.after(120, restore)
            else:
                try:
                    self.overrideredirect(True)
                except Exception:
                    pass
        self.after(120, restore)

    def _toggle_maximize(self):
        if not self._maximized:
            self._normal_geo = self.geometry()
            try:
                if os.name == "nt" and not self._custom_chrome:
                    self.state("zoomed")
                else:
                    self.geometry(f"{self.winfo_screenwidth()}x"
                                  f"{self.winfo_screenheight()}+0+0")
            except Exception:
                self.geometry(f"{self.winfo_screenwidth()}x"
                              f"{self.winfo_screenheight()}+0+0")
            self._maximized = True
        else:
            try:
                if os.name == "nt" and not self._custom_chrome:
                    self.state("normal")
                elif self._normal_geo:
                    self.geometry(self._normal_geo)
            except Exception:
                if self._normal_geo:
                    self.geometry(self._normal_geo)
            self._maximized = False

    def _close_app(self):
        self.destroy()

    # -------------------------------------------------------------- resizing
    def _bind_resize(self):
        if not self._custom_chrome:
            return  # native window manager handles resizing on Linux/macOS
        self._resize_margin = 10
        self.bind_all("<Motion>", self._on_resize_motion, add="+")
        self.bind_all("<ButtonPress-1>", self._start_resize, add="+")
        self.bind_all("<B1-Motion>", self._do_resize, add="+")
        self.bind_all("<ButtonRelease-1>", self._stop_resize, add="+")

    def _edge_dir(self, x, y):
        if self._maximized:
            return None
        w, h, m = self.winfo_width(), self.winfo_height(), self._resize_margin
        left, right, top, bottom = x <= m, x >= w - m, y <= m, y >= h - m
        if top and left: return "nw"
        if top and right: return "ne"
        if bottom and left: return "sw"
        if bottom and right: return "se"
        if left: return "w"
        if right: return "e"
        if top: return "n"
        if bottom: return "s"
        return None

    @staticmethod
    def _cursor_for(d):
        return {"n": "size_ns", "s": "size_ns", "e": "size_we", "w": "size_we",
                "nw": "size_nw_se", "se": "size_nw_se",
                "ne": "size_ne_sw", "sw": "size_ne_sw"}.get(d, "")

    def _on_resize_motion(self, event):
        if self._resize_dir:
            return
        try:
            x = event.x_root - self.winfo_rootx()
            y = event.y_root - self.winfo_rooty()
        except Exception:
            return
        if not (0 <= x <= self.winfo_width() and 0 <= y <= self.winfo_height()):
            self.configure(cursor="")
            return
        d = self._edge_dir(x, y)
        self.configure(cursor=self._cursor_for(d) if d else "")

    def _start_resize(self, event):
        try:
            x = event.x_root - self.winfo_rootx()
            y = event.y_root - self.winfo_rooty()
        except Exception:
            return
        d = self._edge_dir(x, y)
        if not d:
            return
        self._resize_dir = d
        self._resize_start = (event.x_root, event.y_root, self.winfo_x(), self.winfo_y(),
                              self.winfo_width(), self.winfo_height())

    def _do_resize(self, event):
        if not self._resize_dir or not self._resize_start:
            return
        sx, sy, ox, oy, ow, oh = self._resize_start
        dx, dy = event.x_root - sx, event.y_root - sy
        x, y, w, h = ox, oy, ow, oh
        minw, minh = 1080, 700
        d = self._resize_dir
        if "e" in d: w = max(minw, ow + dx)
        if "s" in d: h = max(minh, oh + dy)
        if "w" in d:
            nw = max(minw, ow - dx); x = ox + (ow - nw); w = nw
        if "n" in d:
            nh = max(minh, oh - dy); y = oy + (oh - nh); h = nh
        self.geometry(f"{w}x{h}+{x}+{y}")

    def _stop_resize(self, _event=None):
        self._resize_dir = None
        self._resize_start = None

    # -------------------------------------------------------------- nav bar
    def _build_navbar(self):
        nb = ctk.CTkFrame(self, height=54, corner_radius=0, fg_color=NAVBAR)
        nb.grid(row=1, column=0, sticky="ew")
        nb.grid_propagate(False)
        self._navbar = nb

        pills = ctk.CTkFrame(nb, fg_color="transparent")
        pills.place(x=18, rely=0.5, anchor="w")
        self._nav_pills = {}
        for key, label in (("all", "Home"), ("movies", "Movies"), ("series", "Series")):
            b = ctk.CTkButton(pills, text=label, height=34, width=100, corner_radius=17,
                              fg_color="transparent", hover_color=NAV_HOVER, text_color=MUTED,
                              font=F(12, "bold"), command=lambda k=key: self._choose_nav(k))
            b.pack(side="left", padx=(0, 8))
            self._nav_pills[key] = b

        stats = ctk.CTkFrame(nb, fg_color="transparent")
        stats.place(relx=1.0, x=-18, rely=0.5, anchor="e")
        self._stat_lbl = ctk.CTkLabel(stats, text="", text_color=SUBTLE,
                                      font=(MONO, 10, "bold"))
        self._stat_lbl.pack(side="right")

        ctk.CTkFrame(nb, height=1, fg_color=LINE, corner_radius=0).place(
            relx=0, rely=1.0, anchor="sw", relwidth=1.0)

    # -------------------------------------------------------------- sidebar
    def _build_sidebar(self):
        sb = ctk.CTkFrame(self.body, width=300, corner_radius=0, fg_color=SIDEBAR)
        sb.grid(row=0, column=0, sticky="nsw")
        sb.grid_propagate(False)
        self.sidebar = sb

        head = ctk.CTkFrame(sb, fg_color="transparent")
        head.pack(fill="x", padx=20, pady=(20, 10))
        ctk.CTkLabel(head, text="LIBRARY", text_color=SUBTLE, font=(MONO, 11, "bold")).pack(
            side="left")
        self.count_lbl = ctk.CTkLabel(head, text="", text_color=MUTED, font=(MONO, 10))
        self.count_lbl.pack(side="right")

        self.settings_btn = ctk.CTkButton(
            sb, text="\u2699   Settings", height=42, corner_radius=12, anchor="w",
            fg_color=CARD, hover_color=CARD2, border_width=1, border_color=LINE,
            text_color=TEXT, font=F(13, "bold"), command=self.open_settings)
        self.settings_btn.pack(fill="x", padx=14, pady=(0, 8))

        self.add_folder_btn = ctk.CTkButton(
            sb, text="+   Add Folder", height=42, corner_radius=12, anchor="w",
            fg_color=CARD, hover_color=CARD2, border_width=1, border_color=LINE,
            text_color=TEXT, font=F(13, "bold"), command=self.add_folder)
        self.add_folder_btn.pack(fill="x", padx=14, pady=(0, 10))

        self._nav_area = ctk.CTkScrollableFrame(
            sb, fg_color="transparent", corner_radius=0,
            scrollbar_button_color=CARD, scrollbar_button_hover_color=LINE)
        self._nav_area.pack(fill="both", expand=True, padx=4, pady=(0, 6))

        foot = ctk.CTkFrame(sb, fg_color="transparent")
        foot.pack(fill="x", padx=20, pady=(4, 16))
        self.status_lbl = ctk.CTkLabel(foot, text="READY", text_color=SUBTLE,
                                       font=(MONO, 9, "bold"), anchor="w")
        self.status_lbl.pack(fill="x")
        self.progress = ctk.CTkProgressBar(foot, height=5, corner_radius=3,
                                           progress_color=ACCENT, fg_color=CARD)
        self.progress.set(0)

        self._nav_btns = {}
        self._nav_children = {}
        self._nav_open = {}
        self._rebuild_tree()

    # ---------------------------------------------------------- nav items
    def _bind_hover(self, iid, *widgets):
        for w in widgets:
            w.bind("<Enter>", lambda _e, i=iid: self._on_hover(i, True))
            w.bind("<Leave>", lambda _e, i=iid: self._on_hover(i, False))

    def _on_hover(self, iid, on):
        d = self._nav_btns.get(iid)
        if not d or iid == self._current_iid():
            return
        d["row"].configure(fg_color=NAV_HOVER if on else "transparent")

    def _nav_header(self, parent, iid, title, icon, count, tint, open_=True):
        group = ctk.CTkFrame(parent, fg_color="transparent")
        group.pack(fill="x", pady=(6, 0))
        row = ctk.CTkFrame(group, fg_color="transparent", corner_radius=10, height=40)
        row.pack(fill="x", padx=2)
        row.pack_propagate(False)
        chev = ctk.CTkLabel(row, text="\u25be" if open_ else "\u25b8", width=20,
                            text_color=SUBTLE, font=(MONO, 11))
        chev.pack(side="left", padx=(8, 0))
        ico = ctk.CTkLabel(row, text=icon, width=24, text_color=MUTED, font=(BODY, 13))
        ico.pack(side="left")
        lbl = ctk.CTkLabel(row, text=title, anchor="w", text_color=TEXT, font=F(13, "bold"))
        lbl.pack(side="left", padx=(4, 0))
        cnt = ctk.CTkLabel(row, text=str(count), text_color=SUBTLE, font=(MONO, 10))
        cnt.pack(side="right", padx=14)

        child = ctk.CTkFrame(group, fg_color="transparent")
        child.pack(fill="x", pady=(2, 0))
        if not open_:
            child.pack_forget()

        self._nav_btns[iid] = {"row": row, "lbl": lbl, "cnt": cnt, "tint": tint,
                               "chev": chev, "ico": ico, "bar": None}
        self._nav_children[iid] = (group, child)
        self._nav_open[iid] = open_

        chev.bind("<Button-1>",
                  lambda _e, i=iid: self._set_open(i, not self._nav_open.get(i, True)))
        for w in (row, ico, lbl, cnt):
            w.bind("<Button-1>", lambda _e, i=iid: self._choose(i))
        self._bind_hover(iid, row, ico, lbl, cnt)
        return child

    def _nav_leaf(self, parent, iid, text, count=None, tint="neutral", indent=0, icon=None):
        row = ctk.CTkFrame(parent, fg_color="transparent", corner_radius=9, height=34)
        row.pack(fill="x", padx=(10 + indent * 16, 8), pady=1)
        row.pack_propagate(False)
        bar = ctk.CTkFrame(row, width=3, height=16, corner_radius=2, fg_color="transparent")
        bar.pack(side="left", padx=(4, 0))
        ico = None
        if icon:
            ico = ctk.CTkLabel(row, text=icon, width=22, text_color=MUTED, font=(BODY, 12))
            ico.pack(side="left")
        lbl = ctk.CTkLabel(row, text=text, anchor="w", text_color=MUTED, font=F(11))
        lbl.pack(side="left", padx=(6, 0))
        cnt = ctk.CTkLabel(row, text=str(count) if count is not None else "",
                           text_color=SUBTLE, font=(MONO, 9))
        cnt.pack(side="right", padx=12)

        self._nav_btns[iid] = {"row": row, "lbl": lbl, "cnt": cnt, "tint": tint,
                               "chev": None, "ico": ico, "bar": bar}
        for w in (row, lbl, cnt):
            w.bind("<Button-1>", lambda _e, i=iid: self._choose(i))
        if ico:
            ico.bind("<Button-1>", lambda _e, i=iid: self._choose(i))
        self._bind_hover(iid, row, lbl, cnt)
        if ico:
            self._bind_hover(iid, ico)

    def _nav_hint(self, parent, text):
        ctk.CTkLabel(parent, text=text, text_color=SUBTLE, font=F(10),
                     anchor="w").pack(fill="x", padx=(30, 10), pady=(2, 4))

    def _set_open(self, iid, open_):
        grp = self._nav_children.get(iid)
        if not grp:
            return
        _group, child = grp
        if open_:
            child.pack(fill="x", pady=(2, 0))
        else:
            child.pack_forget()
        self._nav_open[iid] = open_
        d = self._nav_btns.get(iid)
        if d and d.get("chev"):
            d["chev"].configure(text="\u25be" if open_ else "\u25b8")

    def _rebuild_tree(self):
        nav = self._nav_area
        for w in list(nav.winfo_children()):
            w.destroy()
        self._nav_btns = {}
        self._nav_children = {}
        self._nav_open = {}

        movies = self.db.get("movies", [])
        series = self.db.get("series", [])
        folders = self.db.get("settings", {}).get("folders", [])
        total = len(movies) + len(series)
        self.count_lbl.configure(text=f"{len(movies)}M  \u00b7  {len(series)}S")
        if getattr(self, "_stat_lbl", None):
            self._stat_lbl.configure(
                text=f"{total} TITLES   \u00b7   {len(movies)} MOVIES   \u00b7   {len(series)} SERIES")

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

        self._apply_active()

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

    def _apply_row_style(self, iid, active):
        d = self._nav_btns.get(iid)
        if not d:
            return
        tint = d.get("tint", "neutral")
        fill = {"movie": NAV_M_ACTIVE, "series": NAV_S_ACTIVE}.get(tint, NAV_N_ACTIVE)
        accent = {"movie": ACCENT, "series": ACCENT2}.get(tint, ACCENT_HI)
        if active:
            d["row"].configure(fg_color=fill)
            d["lbl"].configure(text_color=accent)
            if d.get("cnt"): d["cnt"].configure(text_color=accent)
            if d.get("bar"): d["bar"].configure(fg_color=accent)
            if d.get("chev"): d["chev"].configure(text_color=accent)
            if d.get("ico"): d["ico"].configure(text_color=accent)
        else:
            d["row"].configure(fg_color="transparent")
            d["lbl"].configure(text_color=MUTED)
            if d.get("cnt"): d["cnt"].configure(text_color=SUBTLE)
            if d.get("bar"): d["bar"].configure(fg_color="transparent")
            if d.get("chev"): d["chev"].configure(text_color=SUBTLE)
            if d.get("ico"): d["ico"].configure(text_color=MUTED)

    def _apply_active(self):
        cur = self._current_iid()
        for iid in list(self._nav_btns):
            self._apply_row_style(iid, iid == cur)
        kind = self._nav_pill_kind()
        for key, b in getattr(self, "_nav_pills", {}).items():
            active = (key == kind)
            if key == "series":
                b.configure(fg_color=ACCENT2 if active else "transparent",
                            hover_color=ACCENT2_HI if active else NAV_HOVER,
                            text_color="#ffffff" if active else MUTED)
            else:
                b.configure(fg_color=ACCENT if active else "transparent",
                            hover_color=ACCENT_HI if active else NAV_HOVER,
                            text_color="#ffffff" if active else MUTED)

    # -------------------------------------------------------------- main
    def _build_main(self):
        self.main = ctk.CTkFrame(self.body, corner_radius=0, fg_color=BG)
        self.main.grid(row=0, column=1, sticky="nsew")
        self.scroll = ctk.CTkScrollableFrame(
            self.main, fg_color="transparent", corner_radius=0,
            scrollbar_fg_color="transparent", scrollbar_button_color=CARD,
            scrollbar_button_hover_color=LINE)
        self.scroll.pack(fill="both", expand=True, padx=10, pady=(8, 12))
        self.scroll.bind("<Configure>", self._on_scroll_configure, add="+")
        self._bind_scroll_wheel()

        self.toast_lbl = ctk.CTkLabel(self.main, text="", fg_color=ACCENT_SOFT, text_color="#ffd7da",
                                      corner_radius=10, font=F(11, "bold"), padx=18, pady=9)

    def _bind_scroll_wheel(self):
        if getattr(self, "_wheel_bound", False):
            return
        self._wheel_bound = True

        def on_wheel(event):
            try:
                c = self.scroll._parent_canvas
                if c.winfo_height() >= c.bbox("all")[3]:
                    return
                c.yview_scroll(int(-1 * (event.delta / 120)) or -1, "units")
            except Exception:
                pass

        # On Linux, CustomTkinter already installs <Button-4>/<Button-5> wheel
        # bindings; only add the Windows-style <MouseWheel> handler here.
        self.bind_all("<MouseWheel>", on_wheel, add="+")

    def _on_scroll_configure(self, _e=None):
        try:
            self.scroll._parent_canvas.configure(scrollregion=self.scroll._parent_canvas.bbox("all"))
        except Exception:
            pass
        if self._calc_cols() != self._last_cols:
            self._last_cols = self._calc_cols()
            self.after(100, self.render_content)

    def _calc_cols(self):
        w = self.scroll.winfo_width()
        if w < 150:
            w = max(700, self.winfo_width() - 360)
        # winfo widths are physical pixels, but CARD_W/CARD_GAP are logical
        # (DPI-independent). Divide by the window scaling so cards never get
        # squeezed below their real on-screen size (which clips the artwork).
        try:
            scale = ctk.ScalingTracker.get_window_scaling(self) or 1.0
        except Exception:
            scale = 1.0
        logical_w = w / scale
        cols = max(1, int((logical_w - 10) // (CARD_W + CARD_GAP)))
        if MAX_COLS > 0:
            cols = min(cols, MAX_COLS)
        return cols

    def _initial_layout_fix(self):
        if not self.winfo_exists():
            return
        try:
            self.update_idletasks()
            self._last_cols = None
            self.render_content()
        except Exception:
            pass

    # -------------------------------------------------------------- toast
    def toast(self, msg, error=False):
        self.toast_lbl.configure(text=msg, fg_color="#2a0d10" if error else "#101418",
                                 text_color="#ffd7da" if error else "#d7d7dd")
        self.toast_lbl.place(relx=0.5, rely=0.97, anchor="s")
        self.toast_lbl.lift()
        self.after(2600, self.toast_lbl.place_forget)

    def set_status(self, text, frac=None, busy=False):
        try:
            self.status_lbl.configure(text=text[:28].upper(), text_color=ACCENT if busy else SUBTLE)
            if frac is None:
                self.progress.pack_forget()
            else:
                self.progress.pack(fill="x", pady=(6, 0))
                self.progress.set(max(0.0, min(1.0, frac)))
        except Exception:
            pass

    # -------------------------------------------------------------- scanning
    def _startup(self):
        if not scanner.vlc_exe():
            self.use_vlc = False
            try:
                self.vlc_btn.configure(fg_color=CARD2, text_color=SUBTLE)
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
            self.after(0, lambda: self._scan_done(db))
        threading.Thread(target=work, daemon=True).start()

    def _progress_cb(self, msg, frac=None):
        self.after(0, lambda: self.set_status(msg, frac, busy=True))

    def _scan_done(self, db):
        self._scanning = False
        self.db = db
        self._img_cache.clear()
        self.set_status("Ready")
        self._rebuild_tree()
        self.render_content()
        total = len(db.get("movies", [])) + len(db.get("series", []))
        self.toast(f"Library ready  ·  {total} titles")

    def _toggle_vlc(self):
        if not scanner.vlc_exe():
            self.toast("VLC not found - set VLC path in Settings", error=True)
            return
        self.use_vlc = not self.use_vlc
        self.vlc_btn.configure(fg_color=ACCENT if self.use_vlc else CARD2,
                               hover_color=ACCENT_HI if self.use_vlc else CARD)
        self.toast("Playback: " + ("VLC" if self.use_vlc else "default player"))

    def add_folder(self):
        folder = filedialog.askdirectory(title="Select a folder with movies / series", parent=self)
        if not folder:
            return
        db = self.db if isinstance(self.db, dict) else scanner.load() or scanner.empty_db()
        folders = db.setdefault("settings", {}).setdefault("folders", list(scanner.DEFAULT_FOLDERS))
        if folder not in folders:
            folders.append(folder)
        scanner.save(db)
        self.db = scanner.load() or db
        self._rebuild_tree()
        self.toast("Folder added  ·  scanning...")
        self.scan_now()

    # -------------------------------------------------------------- settings
    def open_settings(self):
        win = getattr(self, "_settings_win", None)
        try:
            if win is not None and win.winfo_exists():
                win.deiconify()
                win.lift()
                win.focus_force()
                return
        except Exception:
            self._settings_win = None
        self._settings_win = SettingsWindow(self)

    def apply_settings(self, s):
        """Persist + apply theme/display settings and rebuild the whole UI."""
        self.settings = dict(s)
        save_app_settings(self.settings)
        apply_theme(self.settings.get("theme", "dark"))
        apply_display(self.settings)
        scanner.set_vlc_path(self.settings.get("vlc_path", ""))
        self.use_vlc = bool(scanner.vlc_exe())
        self._img_cache.clear()
        self._rebuild_ui()

    def _rebuild_ui(self):
        for w in list(self.winfo_children()):
            if isinstance(w, ctk.CTkToplevel):
                continue
            w.destroy()
        self.configure(fg_color=BG)
        self._last_cols = None
        self._build_ui()

    # -------------------------------------------------------------- render
    def rows(self):
        f = self.filter
        q = (self.search_var.get() or "").strip().lower()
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
        if not hasattr(self, "scroll"):
            return
        for w in list(self.scroll.winfo_children()):
            w.destroy()

        f = self.filter
        if f[0] in ("show", "season"):
            self._render_show_view(f)
            return

        if f[0] in ("all", "movies", "series", "genre", "movie_genre", "series_genre"):
            self._genre_strip()

        rows = [(t, k, items) for (t, k, items) in self.rows() if items]
        if not rows:
            self._render_empty()
            return

        hero_items = []
        for _t, k, items in rows:
            hero_items.append((items[0], k))
        self._render_hero(hero_items[0][0], hero_items[0][1])

        for title, kind, items in rows:
            if title in ("Movies", "Series") and len(rows) > 1:
                label = title.upper()
            else:
                label = title.upper()
            self._section(label, kind, items)

        try:
            self.scroll.update_idletasks()
            self.scroll._parent_canvas.configure(scrollregion=self.scroll._parent_canvas.bbox("all"))
        except Exception:
            pass

    def _render_empty(self):
        box = ctk.CTkFrame(self.scroll, fg_color=PANEL, corner_radius=16, border_width=1, border_color=LINE)
        box.pack(fill="x", padx=10, pady=40)
        ctk.CTkLabel(box, text="\u25c8", text_color=ACCENT, font=(HEAD, 44, "bold")).pack(pady=(40, 4))
        ctk.CTkLabel(box, text="NOTHING TO SHOW", text_color=TEXT, font=(HEAD, 22, "bold")).pack()
        ctk.CTkLabel(box, text="Run SCAN, pick another section, or clear the search.",
                     text_color=MUTED, font=F(12)).pack(pady=(6, 0))
        ctk.CTkButton(box, text="SCAN NOW", command=self.scan_now, height=40, width=160,
                      corner_radius=10, fg_color=ACCENT, hover_color=ACCENT_HI,
                      text_color="#ffffff", font=F(11, "bold")).pack(pady=26)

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

        sec = ctk.CTkFrame(self.scroll, fg_color="transparent")
        sec.pack(fill="x", padx=6, pady=(10, 6))
        label = f"SEASON {f[2]}" if f[0] == "season" else "EPISODES"
        ctk.CTkLabel(sec, text=label, text_color=TEXT, font=(HEAD, 16, "bold")).pack(anchor="w")
        for e in episodes:
            self._episode_row(sec, e)
        try:
            self.scroll.update_idletasks()
            self.scroll._parent_canvas.configure(scrollregion=self.scroll._parent_canvas.bbox("all"))
        except Exception:
            pass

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

        wrap = ctk.CTkFrame(self.scroll, fg_color="transparent")
        wrap.pack(fill="x", padx=8, pady=(6, 2))
        ctk.CTkLabel(wrap, text="BROWSE BY GENRE", text_color=SUBTLE,
                     font=(MONO, 9, "bold"), anchor="w").pack(fill="x", padx=2, pady=(0, 6))

        flow = ctk.CTkFrame(wrap, fg_color="transparent")
        flow.pack(fill="x")
        max_w = max(320, self._calc_cols() * (CARD_W + CARD_GAP) - 24)

        state = {"row": ctk.CTkFrame(flow, fg_color="transparent"), "used": 0}
        state["row"].pack(fill="x", anchor="w")

        def add(text, active, cmd):
            est = 34 + int(len(text) * 7.4)
            if state["used"] and state["used"] + est > max_w:
                state["row"] = ctk.CTkFrame(flow, fg_color="transparent")
                state["row"].pack(fill="x", anchor="w")
                state["used"] = 0
            b = ctk.CTkButton(
                state["row"], text=text, height=30, corner_radius=15, command=cmd,
                fg_color=ACCENT if active else CARD,
                hover_color=ACCENT_HI if active else CARD2,
                text_color="#ffffff" if active else MUTED, font=F(11, "bold"),
                border_width=0 if active else 1, border_color=LINE)
            b.pack(side="left", padx=(0, 8), pady=4)
            state["used"] += est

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
        sec = ctk.CTkFrame(self.scroll, fg_color="transparent")
        sec.pack(fill="x", pady=(6, 16))
        head = ctk.CTkFrame(sec, fg_color="transparent")
        head.pack(fill="x", padx=8, pady=(0, 10))
        ctk.CTkLabel(head, text=label, text_color=TEXT, font=(HEAD, 16, "bold")).pack(side="left")
        ctk.CTkLabel(head, text=f"   {len(items)}", text_color=SUBTLE, font=(MONO, 10)).pack(side="left")

        grid = ctk.CTkFrame(sec, fg_color="transparent")
        grid.pack(fill="x", padx=2)
        cols = self._calc_cols()
        for c in range(cols):
            grid.grid_columnconfigure(c, weight=1)
        for idx, it in enumerate(items):
            self._card(grid, it, kind, idx // cols, idx % cols)

    # -------------------------------------------------------------- hero
    def _render_hero(self, item, kind, subtitle=None):
        wrap = ctk.CTkFrame(self.scroll, fg_color="transparent")
        wrap.pack(fill="x", padx=4, pady=(4, 14))
        canvas = tk.Canvas(wrap, height=HERO_H, bg=BG, highlightthickness=0, bd=0)
        canvas.pack(fill="x")
        canvas._wrap = wrap

        def draw(_e=None):
            self._draw_hero(canvas, item, kind, subtitle)
        canvas.bind("<Configure>", draw)

        # Place the buttons straight onto the wrap (over the hero canvas) with
        # NO opaque holder frame, so the gap between them shows the artwork
        # instead of a solid dark plank.
        path = self._primary_path(item, kind)

        def add_btn(x, text, width, fg, hi, fg_text, cmd):
            b = ctk.CTkButton(wrap, text=text, height=44, width=width, corner_radius=8,
                              fg_color=fg, hover_color=hi, text_color=fg_text,
                              font=F(13, "bold"), command=cmd)
            b.place(x=x, rely=1.0, y=-26, anchor="sw")
            b.lift()

        add_btn(40, "\u25b6  PLAY", 140, ACCENT, ACCENT_HI, "#ffffff",
                lambda: self.play_path(path))
        add_btn(190, "\u2139  INFO", 120, BTN2, BTN2_HI, TEXT,
                lambda: self.open_detail(item, kind))

        self.after(10, lambda: self._draw_hero(canvas, item, kind, subtitle))

    def _draw_hero(self, canvas, item, kind, subtitle):
        try:
            if not canvas.winfo_exists():
                return
        except Exception:
            return
        w = max(canvas.winfo_width(), 400)
        h = int(canvas.winfo_height())
        if h <= 1:
            h = HERO_H
        h = max(h, 200)
        img = self._load_cover_img(item.get("cover", ""), w, h, item.get("title", ""))
        img = ImageEnhance.Brightness(img.convert("RGB")).enhance(0.62).convert("RGBA")
        shade = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        sd = ImageDraw.Draw(shade)
        for x in range(min(w, int(w * 0.75))):
            a = int(235 * (1 - x / (w * 0.75)) ** 1.4)
            if a > 0:
                sd.line([(x, 0), (x, h)], fill=(11, 11, 15, a))
        # bottom vignette so the artwork fades naturally toward the app
        # background (the PLAY/INFO buttons float directly on the hero)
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
        d.text((40, 54), badge, font=_font(15, True), fill=ACCENT_RGB if kind == "movie" else ACCENT2_RGB)
        d.text((40, 76), title[:52], font=_font(40, True), fill=(245, 245, 247))

        meta = self._meta_line(item, kind)
        if subtitle:
            meta = subtitle + ("   ·   " + meta if meta else "")
        # keep both text lines clear of the PLAY / INFO buttons (top at h-70)
        d.text((42, h - 124), meta, font=_font(16), fill=(200, 200, 208))
        overview = (item.get("overview") or "").strip()
        if overview:
            line = overview[:150] + ("..." if len(overview) > 150 else "")
            d.text((42, h - 98), line, font=_font(14), fill=(170, 170, 180))

        self._hero_photo = ImageTk.PhotoImage(img.convert("RGB"))
        canvas.delete("all")
        canvas.create_image(0, 0, anchor="nw", image=self._hero_photo)

    # -------------------------------------------------------------- images
    def _resolve_cover_path(self, path):
        if not path:
            return ""
        p = Path(path)
        if p.exists():
            return str(p)
        # Heal stale absolute paths from a moved/old install by matching filename.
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
                    # portrait / square poster -> blurred backdrop + framed poster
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
                    # landscape art -> cover crop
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
        photo = ctk.CTkImage(light_image=img, dark_image=img, size=(w, h))
        self._img_cache[key] = photo
        return photo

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
        return "  ·  ".join(p for p in parts if p)

    # -------------------------------------------------------------- cards
    def _card(self, parent, item, kind, row, col):
        border = ACCENT if kind == "movie" else ACCENT2
        frame = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=14, border_width=1,
                             border_color=BG)
        frame.grid(row=row, column=col, padx=CARD_GAP // 2, pady=(0, CARD_GAP), sticky="n")

        photo = self._card_image(item, kind)
        lbl = ctk.CTkLabel(frame, image=photo, text="", fg_color="transparent", cursor="hand2")
        lbl.image = photo
        lbl.pack(padx=2, pady=2)

        overlay = ctk.CTkFrame(frame, fg_color="#000000", corner_radius=10, width=CARD_W - 60, height=40)
        play = ctk.CTkButton(overlay, text="\u25b6  PLAY", height=34, corner_radius=8,
                             fg_color=ACCENT if kind == "movie" else ACCENT2,
                             hover_color=ACCENT_HI if kind == "movie" else ACCENT2_HI,
                             text_color="#ffffff", font=F(11, "bold"),
                             command=lambda: self.play_path(self._primary_path(item, kind)))

        def enter(_e=None):
            frame.configure(border_color=border)
            overlay.place(relx=0.5, rely=0.46, anchor="center")
            play.pack(fill="both", expand=True)
            overlay.lift()

        def leave(_e=None):
            frame.configure(border_color=BG)
            overlay.place_forget()

        for w in (frame, lbl):
            w.bind("<Enter>", enter)
            w.bind("<Leave>", leave)
        lbl.bind("<Button-1>", lambda _e: self.open_detail(item, kind))
        lbl.bind("<Button-3>", lambda e: self._menu(e, item, kind))

    # -------------------------------------------------------------- episodes
    def _episode_row(self, parent, e):
        row = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=10, border_width=1, border_color=LINE)
        row.pack(fill="x", padx=8, pady=3)
        row.grid_columnconfigure(3, weight=1)
        code = f"S{e.get('season', 1):02d}E{e.get('episode', 0):02d}"
        ctk.CTkLabel(row, text=code, text_color=ACCENT, font=(MONO, 10, "bold"), width=60).grid(
            row=0, column=0, padx=(12, 6), pady=10)
        title = e.get("title") or f"Episode {e.get('episode', '')}"
        ctk.CTkLabel(row, text=title[:60], text_color=TEXT, font=F(12, "bold"),
                     anchor="w").grid(row=0, column=3, sticky="w", padx=6)
        meta = "  ·  ".join(x for x in (fmt_dur(e.get("duration_min")), fmt_size(e.get("size"))) if x)
        ctk.CTkLabel(row, text=meta, text_color=SUBTLE, font=(MONO, 9), width=130,
                     anchor="e").grid(row=0, column=4, padx=6)
        path = e.get("path", "")
        ctk.CTkButton(row, text="\u25b6 PLAY", height=32, width=84, corner_radius=8,
                      fg_color=ACCENT, hover_color=ACCENT_HI, text_color="#ffffff",
                      font=F(10, "bold"), command=lambda: self.play_path(path)).grid(
            row=0, column=5, padx=(6, 8))
        ctk.CTkButton(row, text="\U0001F4C1", height=32, width=40, corner_radius=8,
                      fg_color=CARD2, hover_color=LINE, text_color=TEXT, font=(BODY, 12),
                      command=lambda: open_folder(path)).grid(row=0, column=6, padx=(0, 12))

    # -------------------------------------------------------------- helpers
    def _primary_path(self, item, kind):
        if kind == "series" or item.get("episodes"):
            eps = item.get("episodes", [])
            return eps[0]["path"] if eps else item.get("path", "")
        return item.get("path", "")

    def play_path(self, path):
        ok, msg = scanner.play(path, prefer_vlc=self.use_vlc)
        if not ok:
            self.toast("Can't play: " + msg, error=True)
            if self.use_vlc:
                # fallback to system default so the file can still open
                ok2, msg2 = scanner.open_default(path)
                if ok2:
                    self.toast("Opened with default player instead")
                else:
                    self.toast("Default player also failed: " + msg2, error=True)

    def open_detail(self, item, kind):
        if getattr(self, "detail_overlay", None) is None:
            self.detail_overlay = DetailOverlay(self.main, self)
        self.detail_overlay.show(item, kind)

    def _menu(self, event, item, kind):
        title = item.get("title", "")
        year = item.get("year")
        m = tk.Menu(self, tearoff=0, bg=CARD2, fg=TEXT, activebackground=ACCENT,
                    activeforeground="#ffffff", bd=0, relief="flat", font=(BODY, 9))
        m.add_command(label="\u25b6  Play" + (" (VLC)" if self.use_vlc else ""),
                      command=lambda: self.play_path(self._primary_path(item, kind)))
        m.add_command(label="\U0001F4CB  Details",
                      command=lambda: self.open_detail(item, kind))
        m.add_command(label="\U0001F4C1  Open folder",
                      command=lambda: open_folder(item.get("path", "")))
        m.add_separator()
        info = tk.Menu(m, tearoff=0, bg=CARD2, fg=TEXT, activebackground=ACCENT,
                       activeforeground="#ffffff", bd=0, relief="flat", font=(BODY, 9))
        for name, url in WEB_SITES:
            info.add_command(label=f"   {name}", command=lambda u=url: open_site(u, title, year))
        m.add_cascade(label="\U0001F310  More info / watch links", menu=info)
        m.add_separator()
        m.add_command(label="\U0001F5BC  Set artwork...", command=lambda: self.set_cover(item, kind))
        m.add_command(label="\u274C  Remove from library", foreground=DANGER,
                      command=lambda: self.remove_item(item, kind))
        try:
            m.tk_popup(event.x_root, event.y_root, tearoff=False)
        finally:
            m.grab_release()

    def set_cover(self, item, kind):
        f = filedialog.askopenfilename(
            title="Pick an image (16:9 looks best)", parent=self,
            filetypes=[("Images", "*.png *.jpg *.jpeg *.webp"), ("All files", "*.*")])
        if not f:
            return
        try:
            scanner.COVERS_DIR.mkdir(parents=True, exist_ok=True)
            dest = scanner.COVERS_DIR / (scanner._cover_key(f"manual|{kind}|{item.get('title')}|{f}")
                                         + Path(f).suffix)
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
        if not messagebox.askyesno("Remove", "Remove from the library? Files on disk are not deleted.",
                                   parent=self):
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

    # -------------------------------------------------------------- startup
    def _fade_in(self):
        # Window alpha is unreliable on some Linux/X11 + Wayland compositors;
        # skip the effect there instead of risking an invisible window.
        if os.name != "nt":
            try:
                self.attributes("-alpha", 1.0)
            except Exception:
                pass
            return
        try:
            self.attributes("-alpha", 0.0)
        except Exception:
            return

        def step(a=0.0):
            a += 0.09
            if a >= 1.0:
                try:
                    self.attributes("-alpha", 1.0)
                except Exception:
                    pass
                return
            try:
                self.attributes("-alpha", a)
            except Exception:
                return
            self.after(16, lambda: step(a))
        step(0.0)

    def _show_intro(self):
        """Netflix-style intro splash so the UI can load behind it."""
        self._intro = ctk.CTkFrame(self, fg_color="#050508", corner_radius=0)
        self._intro.place(relx=0, rely=0, relwidth=1, relheight=1)
        self._intro.lift()
        inner = ctk.CTkFrame(self._intro, fg_color="transparent")
        inner.place(relx=0.5, rely=0.5, anchor="center")
        badge = ctk.CTkFrame(inner, width=74, height=74, corner_radius=20, fg_color=ACCENT)
        badge.pack()
        badge.pack_propagate(False)
        ctk.CTkLabel(badge, text="\u25b6", text_color="#ffffff",
                     font=(BODY, 30, "bold")).place(relx=0.5, rely=0.52, anchor="center")
        self._intro_title = ctk.CTkLabel(inner, text="MOVIES & SERIES",
                                         text_color="#f2f2f6", font=(HEAD, 34, "bold"))
        self._intro_title.pack(pady=(22, 4))
        ctk.CTkLabel(inner, text="YOUR PERSONAL LIBRARY",
                     text_color=ACCENT2, font=(MONO, 11, "bold")).pack()
        self._intro_bar = ctk.CTkProgressBar(inner, width=260, height=4, corner_radius=2,
                                             progress_color=ACCENT, fg_color="#1a1a24")
        self._intro_bar.pack(pady=(28, 0))
        self._intro_bar.set(0.05)
        self._intro_pulse(0)

    def _intro_pulse(self, step=0):
        if not getattr(self, "_intro", None) or not self._intro.winfo_exists():
            return
        # animate progress while real UI loads behind
        p = min(0.92, 0.08 + step * 0.06)
        try:
            self._intro_bar.set(p)
        except Exception:
            return
        if step < 12:
            self.after(120, lambda: self._intro_pulse(step + 1))

    def _hide_intro(self):
        intro = getattr(self, "_intro", None)
        if not intro or not intro.winfo_exists():
            return
        def fade(a=1.0):
            if not intro.winfo_exists():
                return
            a -= 0.08
            if a <= 0.05:
                try:
                    intro.destroy()
                except Exception:
                    pass
                self._intro = None
                return
            # fade by blending via fg color steps (Tkinter frames don't support alpha)
            # so just shrink/destroy quickly after a short hold
            self.after(30, lambda: fade(a))
        try:
            self._intro_bar.set(1.0)
        except Exception:
            pass
        self.after(350, lambda: fade(1.0))

    def run(self):
        self.mainloop()


# ===========================================================================
# Detail overlay  (in-window - replaces the old separate pop-up window)
# ===========================================================================
class DetailOverlay(ctk.CTkFrame):
    """Full-area detail view that slides over the library grid inside the
    main window, so opening a card feels like the card expanding in place
    instead of a detached pop-up."""

    def __init__(self, master, app):
        super().__init__(master, fg_color=BG, corner_radius=0)
        self.app = app
        self._item = None
        self._kind = "movie"
        self._photo = None

        head = ctk.CTkFrame(self, height=56, fg_color=TOPBAR, corner_radius=0)
        head.pack(fill="x")
        head.pack_propagate(False)
        ctk.CTkButton(head, text="\u2190  BACK", width=104, height=36, corner_radius=10,
                      fg_color=BTN2, hover_color=BTN2_HI, text_color=TEXT, font=F(11, "bold"),
                      command=self.hide).pack(side="left", padx=(16, 14), pady=10)
        self.head_title = ctk.CTkLabel(head, text="", text_color=TEXT, font=(HEAD, 15, "bold"))
        self.head_title.pack(side="left", pady=10)

        # fixed hero banner (artwork + title drawn into the image)
        self.hero = tk.Canvas(self, height=280, bg=BG, highlightthickness=0, bd=0)
        self.hero.pack(fill="x")
        self.hero.bind("<Configure>", lambda _e: self._draw_hero())

        # everything else scrolls underneath the banner
        self.scroll = ctk.CTkScrollableFrame(self, fg_color="transparent", corner_radius=0,
                                             scrollbar_button_color=CARD)
        self.scroll.pack(fill="both", expand=True)

    # ---------------------------------------------------------- show / hide
    def show(self, item, kind):
        self._item = item
        self._kind = kind
        self.head_title.configure(text=(item.get("title") or "Details")[:70])
        self.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.lift()
        self._fill()
        self.after(10, self._draw_hero)

    def hide(self):
        self.place_forget()

    # ---------------------------------------------------------------- body
    def _wrap_width(self):
        return max(420, self.winfo_width() - 90)

    def _fill(self):
        for w in list(self.scroll.winfo_children()):
            w.destroy()
        item, kind = self._item, self._kind
        accent = ACCENT if kind == "movie" else ACCENT2
        accent_hi = ACCENT_HI if kind == "movie" else ACCENT2_HI
        path = self.app._primary_path(item, kind)

        # actions -------------------------------------------------------
        act = ctk.CTkFrame(self.scroll, fg_color="transparent")
        act.pack(fill="x", padx=26, pady=(18, 4))
        ctk.CTkButton(act, text="\u25b6  PLAY" + ("  (VLC)" if self.app.use_vlc else ""),
                      width=184, height=46, corner_radius=10, fg_color=accent, hover_color=accent_hi,
                      text_color="#ffffff", font=F(12, "bold"),
                      command=lambda: self.app.play_path(path)).pack(side="left", padx=(0, 10))
        ctk.CTkButton(act, text="\U0001F4C1  FOLDER", width=144, height=46, corner_radius=10,
                      fg_color=BTN2, hover_color=BTN2_HI, text_color=TEXT, font=F(12, "bold"),
                      command=lambda: open_folder(item.get("path", ""))).pack(side="left")

        # genres / rating ----------------------------------------------
        chips = ctk.CTkFrame(self.scroll, fg_color="transparent")
        chips.pack(fill="x", padx=26, pady=(12, 0))
        for g in (item.get("genres") or [])[:8]:
            ctk.CTkLabel(chips, text=g, fg_color=CARD2, text_color=TEXT, corner_radius=8,
                         font=(MONO, 10, "bold"), padx=12, pady=5).pack(side="left", padx=(0, 8), pady=2)
        if item.get("rating"):
            ctk.CTkLabel(chips, text=f"\u2605 {item['rating']}", fg_color="#20240f",
                         text_color="#e9d27a", corner_radius=8, font=(MONO, 10, "bold"),
                         padx=12, pady=5).pack(side="left", padx=(0, 8), pady=2)

        # overview ------------------------------------------------------
        ov = (item.get("overview") or "").strip()
        if ov:
            ctk.CTkLabel(self.scroll, text=ov, text_color=MUTED, font=F(12), justify="left",
                         anchor="w", wraplength=self._wrap_width()).pack(
                fill="x", padx=26, pady=(16, 0))

        # meta + source path -------------------------------------------
        meta = self.app._meta_line(item, kind)
        if kind == "movie" and item.get("size"):
            meta = "  ·  ".join(x for x in (meta, fmt_size(item.get("size"))) if x)
        if meta:
            ctk.CTkLabel(self.scroll, text=meta, text_color=SUBTLE, font=(MONO, 10),
                         anchor="w").pack(fill="x", padx=26, pady=(14, 0))
        if item.get("path"):
            ctk.CTkLabel(self.scroll, text=item.get("path", ""), text_color="#6b6b78",
                         font=(MONO, 9), justify="left", anchor="w",
                         wraplength=self._wrap_width()).pack(fill="x", padx=26, pady=(8, 0))

        # episodes for series ------------------------------------------
        if kind == "series":
            self._episodes(item, accent, accent_hi)

        try:
            self.scroll.update_idletasks()
            self.scroll._parent_canvas.configure(scrollregion=self.scroll._parent_canvas.bbox("all"))
        except Exception:
            pass

    def _episodes(self, item, accent, accent_hi):
        eps = item.get("episodes", [])
        ctk.CTkLabel(self.scroll, text="EPISODES", text_color=TEXT, font=(HEAD, 14, "bold"),
                     anchor="w").pack(fill="x", padx=26, pady=(22, 6))
        if not eps:
            ctk.CTkLabel(self.scroll, text="No episodes indexed.", text_color=MUTED,
                         font=F(11), anchor="w").pack(fill="x", padx=26)
            return
        by_season = {}
        for e in eps:
            by_season.setdefault(e.get("season", 1), []).append(e)
        for season in sorted(by_season):
            ctk.CTkLabel(self.scroll, text=f"SEASON {season}", text_color=accent,
                         font=(MONO, 10, "bold"), anchor="w").pack(fill="x", padx=26, pady=(12, 4))
            for e in sorted(by_season[season], key=lambda x: x.get("episode", 0)):
                r = ctk.CTkFrame(self.scroll, fg_color=CARD, corner_radius=10,
                                 border_width=1, border_color=LINE)
                r.pack(fill="x", padx=26, pady=3)
                r.grid_columnconfigure(1, weight=1)
                ctk.CTkLabel(r, text=f"S{e.get('season', 1):02d}E{e.get('episode', 0):02d}",
                             text_color=accent, font=(MONO, 10, "bold"), width=60).grid(
                    row=0, column=0, padx=(14, 8), pady=10)
                inf = ctk.CTkFrame(r, fg_color="transparent")
                inf.grid(row=0, column=1, sticky="w", padx=6)
                ctk.CTkLabel(inf, text=(e.get("title") or "?")[:60], text_color=TEXT,
                             font=F(11, "bold"), anchor="w").pack(anchor="w")
                ctk.CTkLabel(inf, text="  ·  ".join(x for x in (fmt_dur(e.get("duration_min")),
                                                                fmt_size(e.get("size"))) if x),
                             text_color=SUBTLE, font=(MONO, 8), anchor="w").pack(anchor="w")
                ctk.CTkButton(r, text="\u25b6 PLAY", height=32, width=84, corner_radius=8,
                              fg_color=accent, hover_color=accent_hi, text_color="#ffffff",
                              font=F(10, "bold"),
                              command=lambda p=e.get("path", ""): self.app.play_path(p)).grid(
                    row=0, column=2, padx=(6, 8))
                ctk.CTkButton(r, text="\U0001F4C1", height=32, width=42, corner_radius=8,
                              fg_color=CARD2, hover_color=LINE, text_color=TEXT, font=(BODY, 12),
                              command=lambda p=e.get("path", ""): open_folder(p)).grid(
                    row=0, column=3, padx=(0, 14))

    # ---------------------------------------------------------------- hero
    def _draw_hero(self):
        item = self._item
        if not item:
            return
        kind = self._kind
        w = max(self.hero.winfo_width(), 500)
        h = max(int(self.hero.winfo_height()), 200)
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
        self._photo = ImageTk.PhotoImage(img.convert("RGB"))
        self.hero.delete("all")
        self.hero.create_image(0, 0, anchor="nw", image=self._photo)


# ===========================================================================
# Settings window
# ===========================================================================
class SettingsWindow(ctk.CTkToplevel):
    """Runtime settings - theme, card size / resolution and layout tweaks."""

    def __init__(self, app):
        super().__init__(app, fg_color=BG)
        self.app = app
        self.work = dict(app.settings)
        self.title("Settings")
        self.geometry("600x780")
        self.minsize(540, 620)
        self.transient(app)
        self._sliders = {}
        self._labels = {}
        self.protocol("WM_DELETE_WINDOW", self.close)
        try:
            self.after(60, self.lift)
        except Exception:
            pass
        self._build()

    def close(self):
        """Hide the window instead of destroying it so it can be reopened anytime."""
        try:
            self.withdraw()
        except Exception:
            pass

    # -------------------------------------------------------------- pieces
    def _clear(self):
        for w in list(self.winfo_children()):
            w.destroy()

    def _section(self, parent, text):
        ctk.CTkLabel(parent, text=text, text_color=SUBTLE, font=(MONO, 10, "bold"),
                     anchor="w").pack(fill="x", padx=8, pady=(16, 6))

    def _slider(self, parent, key, label, var, lo, hi, step=1):
        wrap = ctk.CTkFrame(parent, fg_color="transparent")
        wrap.pack(fill="x", padx=8, pady=3)
        top = ctk.CTkFrame(wrap, fg_color="transparent")
        top.pack(fill="x")
        ctk.CTkLabel(top, text=label, text_color=MUTED, font=F(11), anchor="w").pack(side="left")
        val = ctk.CTkLabel(top, text=str(var.get()), text_color=ACCENT, font=(MONO, 10, "bold"))
        val.pack(side="right")
        s = ctk.CTkSlider(wrap, from_=lo, to=hi, number_of_steps=max(1, (hi - lo) // step),
                          height=16, button_color=ACCENT, button_hover_color=ACCENT_HI,
                          progress_color=ACCENT, fg_color=LINE,
                          command=lambda v, var=var, val=val: self._on_slide(var, val, v))
        s.set(var.get())
        s.pack(fill="x", pady=(6, 0))
        self._sliders[key] = s
        self._labels[key] = val

    def _on_slide(self, var, val, v):
        iv = int(round(v))
        var.set(iv)
        val.configure(text=str(iv))

    def _set_slider(self, key, value):
        s = self._sliders.get(key)
        if s is not None:
            s.set(value)
        lb = self._labels.get(key)
        if lb is not None:
            lb.configure(text=str(int(value)))

    # -------------------------------------------------------------- build
    def _build(self):
        self._clear()
        self._sliders = {}
        self._labels = {}

        head = ctk.CTkFrame(self, fg_color=TOPBAR, corner_radius=0, height=66)
        head.pack(fill="x")
        head.pack_propagate(False)
        ctk.CTkLabel(head, text="\u2699", text_color=ACCENT, font=(HEAD, 24, "bold")).pack(
            side="left", padx=(22, 12))
        tt = ctk.CTkFrame(head, fg_color="transparent")
        tt.pack(side="left", pady=14)
        ctk.CTkLabel(tt, text="SETTINGS", text_color=TEXT, font=(HEAD, 17, "bold"),
                     anchor="w").pack(anchor="w")
        ctk.CTkLabel(tt, text="LOOK, SIZE & QUALITY - NO CODE NEEDED", text_color=SUBTLE,
                     font=(MONO, 8, "bold"), anchor="w").pack(anchor="w")

        body = ctk.CTkScrollableFrame(self, fg_color="transparent", corner_radius=0,
                                      scrollbar_button_color=CARD)
        body.pack(fill="both", expand=True, padx=10, pady=(8, 8))

        # theme ---------------------------------------------------------
        self._section(body, "APPEARANCE / THEME")
        trow = ctk.CTkFrame(body, fg_color="transparent")
        trow.pack(fill="x", padx=4, pady=(0, 4))
        for key, label in THEME_LABELS:
            active = self.work.get("theme") == key
            ctk.CTkButton(trow, text=label, height=46, corner_radius=12,
                          fg_color=ACCENT if active else CARD,
                          hover_color=ACCENT_HI if active else CARD2,
                          text_color="#ffffff" if active else TEXT,
                          border_width=1, border_color=LINE, font=F(12, "bold"),
                          command=lambda k=key: self._set_theme(k)).pack(
                side="left", expand=True, fill="x", padx=4)

        # scan folders --------------------------------------------------
        self._section(body, "SCAN FOLDERS")
        fwrap = ctk.CTkFrame(body, fg_color="transparent")
        fwrap.pack(fill="x", padx=8, pady=(0, 4))
        folders = []
        try:
            db = self.app.db if isinstance(getattr(self.app, "db", None), dict) else scanner.load() or scanner.empty_db()
            folders = list(db.get("settings", {}).get("folders", []))
        except Exception:
            folders = []
        if not folders:
            ctk.CTkLabel(fwrap, text="No folders configured.", text_color=MUTED, font=F(11),
                         anchor="w").pack(fill="x", padx=4, pady=4)
        for folder in folders:
            row = ctk.CTkFrame(fwrap, fg_color=CARD, corner_radius=10, border_width=1, border_color=LINE)
            row.pack(fill="x", pady=3)
            exists = Path(folder).exists()
            dot = ctk.CTkLabel(row, text="\u25cf", text_color=ACCENT2 if exists else DANGER,
                               font=(BODY, 10), width=20)
            dot.pack(side="left", padx=(10, 2), pady=8)
            ctk.CTkLabel(row, text=folder, text_color=TEXT if exists else MUTED, font=(MONO, 10),
                         anchor="w").pack(side="left", fill="x", expand=True, padx=4, pady=8)
            ctk.CTkButton(row, text="Remove", width=72, height=30, corner_radius=8,
                          fg_color=CARD2, hover_color=BTN2_HI, text_color=TEXT,
                          font=F(10, "bold"),
                          command=lambda p=folder: self._remove_folder(p)).pack(side="right", padx=8, pady=6)
        arow = ctk.CTkFrame(body, fg_color="transparent")
        arow.pack(fill="x", padx=8, pady=(4, 0))
        ctk.CTkButton(arow, text="+  Add Folder", height=38, corner_radius=10,
                      fg_color=ACCENT, hover_color=ACCENT_HI, text_color="#ffffff",
                      font=F(11, "bold"), command=self._add_folder).pack(side="left")
        ctk.CTkLabel(arow, text="Add folders then run SCAN to index them.", text_color=SUBTLE,
                     font=F(10)).pack(side="left", padx=10)

        # vlc ------------------------------------------------------------
        self._section(body, "VLC PLAYER (LINUX/WINDOWS)")
        vwrap = ctk.CTkFrame(body, fg_color="transparent")
        vwrap.pack(fill="x", padx=8, pady=(0, 4))
        detected = scanner.vlc_exe() or ""
        status = f"Detected: {detected}" if detected else "Not detected. Install VLC or set path manually."
        self._vlc_status_lbl = ctk.CTkLabel(vwrap, text=status,
                                            text_color=ACCENT2 if detected else DANGER,
                                            font=(MONO, 10), anchor="w", wraplength=500, justify="left")
        self._vlc_status_lbl.pack(fill="x", padx=4, pady=(0, 6))
        vrow = ctk.CTkFrame(vwrap, fg_color="transparent")
        vrow.pack(fill="x")
        self.vlc_var = tk.StringVar(value=str(self.work.get("vlc_path", "")))
        self.vlc_entry = ctk.CTkEntry(vrow, textvariable=self.vlc_var, height=38,
                                      fg_color=SEARCH, border_color=LINE, text_color=TEXT,
                                      placeholder_text="Auto-detect (or enter /usr/bin/vlc, flatpak run org.videolan.VLC)")
        self.vlc_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(vrow, text="Browse", width=84, height=38, corner_radius=10,
                      fg_color=CARD, hover_color=CARD2, border_width=1, border_color=LINE,
                      text_color=TEXT, font=F(11, "bold"),
                      command=self._browse_vlc).pack(side="left", padx=(0, 8))
        ctk.CTkButton(vrow, text="Auto", width=70, height=38, corner_radius=10,
                      fg_color=CARD, hover_color=CARD2, border_width=1, border_color=LINE,
                      text_color=TEXT, font=F(11, "bold"),
                      command=self._autodetect_vlc).pack(side="left")

        # card size & resolution ---------------------------------------
        self._section(body, "CARD SIZE & RESOLUTION")
        rrow = ctk.CTkFrame(body, fg_color="transparent")
        rrow.pack(fill="x", padx=4, pady=(0, 6))
        ctk.CTkLabel(rrow, text="Aspect ratio", text_color=MUTED, font=F(11)).pack(
            side="left", padx=(4, 10))
        for label, ratio in (("16:9", 16 / 9), ("16:10", 16 / 10),
                             ("4:3", 4 / 3), ("21:9", 21 / 9)):
            ctk.CTkButton(rrow, text=label, width=62, height=32, corner_radius=8,
                          fg_color=CARD, hover_color=CARD2, border_width=1, border_color=LINE,
                          text_color=TEXT, font=(MONO, 10, "bold"),
                          command=lambda r=ratio: self._set_ratio(r)).pack(side="left", padx=3)

        self.w_var = tk.IntVar(value=int(self.work.get("card_w", CARD_W)))
        self.h_var = tk.IntVar(value=int(self.work.get("card_h", CARD_H)))
        self.gap_var = tk.IntVar(value=int(self.work.get("card_gap", CARD_GAP)))
        self.hero_var = tk.IntVar(value=int(self.work.get("hero_h", HERO_H)))
        self.up_var = tk.IntVar(value=int(round(float(self.work.get("upscale", 1.0)) * 100)))
        self.cols_var = tk.IntVar(value=int(self.work.get("max_cols", 0)))

        self._slider(body, "w", "Card width", self.w_var, 180, 620)
        self._slider(body, "h", "Card height", self.h_var, 110, 400)
        self._slider(body, "gap", "Spacing between cards", self.gap_var, 4, 48)
        self._slider(body, "hero", "Hero banner height", self.hero_var, 200, 560)
        self._slider(body, "up", "Image sharpness / upscale (%)", self.up_var, 100, 200, step=5)
        self._slider(body, "cols", "Columns  (0 = automatic)", self.cols_var, 0, 8)

        # footer --------------------------------------------------------
        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.pack(fill="x", padx=18, pady=(6, 16))
        ctk.CTkButton(foot, text="RESET", width=110, height=44, corner_radius=10,
                      fg_color=CARD, hover_color=CARD2, border_width=1, border_color=LINE,
                      text_color=TEXT, font=F(11, "bold"), command=self._reset).pack(side="left")
        ctk.CTkButton(foot, text="CLOSE", width=110, height=44, corner_radius=10,
                      fg_color=CARD, hover_color=CARD2, border_width=1, border_color=LINE,
                      text_color=TEXT, font=F(11, "bold"), command=self.close).pack(side="right")
        ctk.CTkButton(foot, text="\u2713  APPLY", width=150, height=44, corner_radius=10,
                      fg_color=ACCENT, hover_color=ACCENT_HI, text_color="#ffffff",
                      font=F(11, "bold"), command=self._apply).pack(side="right", padx=(0, 10))

    # -------------------------------------------------------------- actions
    def _collect(self):
        self.work.update({
            "card_w": self.w_var.get(), "card_h": self.h_var.get(),
            "card_gap": self.gap_var.get(), "hero_h": self.hero_var.get(),
            "upscale": self.up_var.get() / 100.0, "max_cols": self.cols_var.get(),
            "vlc_path": (self.vlc_var.get() or "").strip() if hasattr(self, "vlc_var") else self.work.get("vlc_path", ""),
        })
        return dict(self.work)

    def _set_theme(self, key):
        self._collect()
        self.work["theme"] = key
        self.app.apply_settings(dict(self.work))
        self.after(30, self._build)

    def _set_ratio(self, ratio):
        w = self.w_var.get()
        h = max(80, int(round(w / ratio)))
        self.h_var.set(h)
        self._set_slider("h", h)

    def _add_folder(self):
        folder = filedialog.askdirectory(title="Select a folder with movies / series", parent=self)
        if not folder:
            return
        db = self.app.db if isinstance(getattr(self.app, "db", None), dict) else scanner.load() or scanner.empty_db()
        folders = db.setdefault("settings", {}).setdefault("folders", list(scanner.DEFAULT_FOLDERS))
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
        db = self.app.db if isinstance(getattr(self.app, "db", None), dict) else scanner.load() or scanner.empty_db()
        folders = db.setdefault("settings", {}).setdefault("folders", list(scanner.DEFAULT_FOLDERS))
        if folder in folders:
            folders.remove(folder)
            scanner.save(db)
            self.app.db = scanner.load() or db
            self.app._rebuild_tree()
            self.app.toast("Folder removed  -  run SCAN to refresh")
        self._collect()
        self._build()

    def _browse_vlc(self):
        p = filedialog.askopenfilename(title="Select VLC executable", parent=self)
        if p:
            self.vlc_var.set(p)
            self._collect()

    def _autodetect_vlc(self):
        self.vlc_var.set("")
        self._collect()
        scanner.set_vlc_path("")
        found = scanner.vlc_exe() or ""
        self._vlc_status_lbl.configure(
            text=(f"Detected: {found}" if found else "Not detected. Install VLC or set path manually."),
            text_color=ACCENT2 if found else DANGER)
        self.app.toast("VLC: " + (found if found else "not found"))

    def _apply(self):
        self.app.apply_settings(self._collect())
        try:
            self.app.toast("Settings applied")
        except Exception:
            pass

    def _reset(self):
        self.work = dict(DEFAULT_SETTINGS)
        self.app.apply_settings(dict(self.work))
        self.after(30, self._build)


def main():
    try:
        App().run()
    except Exception:
        import traceback
        import datetime as _dt
        try:
            (APP_DIR / "movie_lib_crash.log").write_text(
                f"[{_dt.datetime.now()}]\n{traceback.format_exc()}", encoding="utf-8")
        except Exception:
            pass
        try:
            messagebox.showerror("Movies & Series Library Error", traceback.format_exc())
        except Exception:
            traceback.print_exc()


if __name__ == "__main__":
    main()
