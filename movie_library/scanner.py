"""
Movie & Series Library - scanner / backend.

Scans configured folders for video files, works out their durations using a
bundled ffmpeg (imageio-ffmpeg, with a system ffmpeg as fallback), decides
whether each file is a movie or a series episode (by duration / episode
markers), groups episodes into shows and enriches everything with metadata.

Art is always 16:9 (Netflix-style).  Sources, in order:
    1. TMDB backdrop  (needs TMDB_API_KEY, see src/.env)
    2. OMDb poster    (needs OMDB_API_KEY)
    3. iTunes artwork (no key needed)
    4. a frame grabbed from the video itself (always available)

Genres / overview / rating come from TMDB, then OMDb, then Groq (AI) as a
last resort for genre tagging.  All keys live in src/.env and are optional.

The result is a plain JSON database stored next to this file.
"""

import os
import re
import sys
import json
import time
import base64
import shutil
import hashlib
import datetime
import tempfile
import threading
import subprocess
import urllib.request
from pathlib import Path

# --------------------------------------------------------------------------
# paths / defaults
# --------------------------------------------------------------------------
if getattr(sys, "frozen", False):
    # running from a PyInstaller build: keep the database next to the .exe
    BASE_DIR = Path(sys.executable).resolve().parent
else:
    BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
COVERS_DIR = DATA_DIR / "covers"
DB_PATH = DATA_DIR / "library.json"
RESUME_PATH = DATA_DIR / "resume.json"

# resume / VLC http tracking state
_RESUME_POLL_SECONDS = 5.0
_resume_lock = threading.Lock()
_resume_gen = 0

def _default_folders():
    """Sensible per-platform media locations (used for a fresh database)."""
    home = Path.home()
    if os.name == "nt":
        return [
            str(home / "Downloads"),
            r"C:\Users\Administrator\Desktop\Seagate Expansion Drive\backup\movies",
            r"C:\Users\Administrator\Desktop\localdiskD",
        ]
    # Linux (Arch) / macOS: only include folders that conventionally exist.
    cands = [home / "Downloads", home / "Videos", home / "Movies",
             home / "Videos" / "Movies", home / "Videos" / "Series"]
    out = [str(p) for p in cands if p.exists()]
    return out or [str(home)]


DEFAULT_FOLDERS = _default_folders()

VIDEO_EXT = {".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm",
             ".m4v", ".mpg", ".mpeg", ".ts", ".m2ts", ".divx", ".ogv"}

# folders that are clearly application/asset dumps, never media libraries
SKIP_PATH_PARTS = {
    "assets", "required", "uxp", "inappmessaging", "plugins", "plugin",
    "resources", "component", "components", "cache", "__pycache__", ".git",
    "site-packages", "node_modules", "windows", "program files",
    "program files (x86)", "programdata",
}
SKIP_NAME_KEYWORDS = ("adobe", "photoshop", "premiere", "after effects",
                      "installer", "uninstall")

# tokens that mark the end of the "title" part of a release filename
CUT_TAGS = {
    "480p", "540p", "576p", "720p", "1080p", "1440p", "2160p", "4k", "8k",
    "uhd", "hdr", "hdr10", "hdr10plus", "dv", "dolbyvision", "dovi",
    "x264", "x265", "h264", "h265", "hevc", "avc", "av1", "vp9", "10bit",
    "8bit", "10-bit", "web", "webrip", "web-rip", "webdl", "web-dl",
    "bluray", "blu-ray", "brrip", "bdrip", "bdremux", "remux", "hdrip",
    "hdtv", "dvdrip", "dvd", "hdcam", "hq", "imax", "remastered",
    "proper", "repack", "extended", "uncut", "camrip", "predvd",
}

LANG_WORDS = {
    "hindi", "tamil", "telugu", "malayalam", "kannada", "bengali",
    "marathi", "punjabi", "indonesian", "english", "spanish", "french",
    "german", "italian", "japanese", "korean", "chinese", "russian",
    "arabic", "turkish", "portuguese", "dutch", "multi", "dual",
}

EP_MARKER = re.compile(r"[Ss](\d{1,2})[\s._-]*[Ee](\d{1,3})")
EP_MARKER_ALT = re.compile(r"(?<!\d)(\d{1,2})x(\d{1,3})(?!\d)")
EP_WORDS = re.compile(r"season[\s._-]*(\d{1,2}).*?episode[\s._-]*(\d{1,3})", re.I)
YEAR_RE = re.compile(r"(?<!\d)((?:19|20)\d{2})(?!\d)")
YEAR_PAREN = re.compile(r"\(\s*((?:19|20)\d{2})\s*\)")

ITUNES_URL = "https://itunes.apple.com/search"
TMDB_API = "https://api.themoviedb.org/3"
TMDB_IMG = "https://image.tmdb.org/t/p/w780"
OMDB_URL = "https://www.omdbapi.com/"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL = "openai/gpt-oss-20b"

WIDE_W, WIDE_H = 640, 360      # 16:9

_CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0
_UA = "Mozilla/5.0 MovieLibrary/2.0"


# --------------------------------------------------------------------------
# config: .env + api keys + player
# --------------------------------------------------------------------------
def _load_env():
    try:
        from dotenv import load_dotenv
    except Exception:
        return
    candidates = [
        BASE_DIR / ".env",
        BASE_DIR.parent / ".env",
        BASE_DIR.parent / "src" / ".env",
        Path.cwd() / ".env",
    ]
    for c in candidates:
        try:
            if c.exists():
                load_dotenv(c, override=False)
        except Exception:
            pass


def _clean_key(val):
    val = (val or "").strip().strip('"').strip("'")
    if val.lower() in ("", "your_key_here", "none", "null"):
        return ""
    return val


_load_env()
TMDB_API_KEY = _clean_key(os.getenv("TMDB_API_KEY"))
OMDB_API_KEY = _clean_key(os.getenv("OMDB_API_KEY"))
GROQ_API_KEY = _clean_key(os.getenv("GROQ_API_KEY") or os.getenv("groq_api"))


_VLC_OVERRIDE = ""


def set_vlc_path(path):
    """Set a manual VLC executable/command path (or empty to auto-detect)."""
    global _VLC_OVERRIDE
    _VLC_OVERRIDE = _clean_key(path)


def get_vlc_path_setting():
    return _VLC_OVERRIDE


def _vlc_command():
    """Return the command prefix to launch VLC as a list, or None."""
    p = _clean_key(_VLC_OVERRIDE) or _clean_key(os.getenv("VLC_PATH"))
    if p:
        # allow a flatpak command string like: flatpak run org.videolan.VLC
        if " " in p and not Path(p).exists():
            parts = p.split()
            if parts and (shutil.which(parts[0]) or Path(parts[0]).exists()):
                return parts
        if Path(p).exists():
            return [p]
        found = shutil.which(p)
        if found:
            return [found]
    if os.name == "nt":
        for c in (r"C:\Program Files\VideoLAN\VLC\vlc.exe",
                  r"C:\Program Files (x86)\VideoLAN\VLC\vlc.exe"):
            if Path(c).exists():
                return [c]
    else:
        home = Path.home()
        for c in ("/usr/bin/vlc", "/usr/local/bin/vlc", "/snap/bin/vlc",
                  "/var/lib/flatpak/exports/bin/org.videolan.VLC",
                  str(home / ".local/share/flatpak/exports/bin/org.videolan.VLC"),
                  str(home / ".local/bin/vlc"), str(home / "bin/vlc"),
                  "/usr/bin/vlc-wrapper"):
            if Path(c).exists():
                return [c]
        for name in ("vlc", "cvlc"):
            found = shutil.which(name)
            if found:
                return [found]
        # Linux fallback: Flatpak install
        if shutil.which("flatpak"):
            try:
                r = subprocess.run(["flatpak", "info", "org.videolan.VLC"],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   timeout=6)
                if r.returncode == 0:
                    return ["flatpak", "run", "org.videolan.VLC"]
            except Exception:
                pass
        # Linux fallback: Snap install
        if shutil.which("snap"):
            try:
                r = subprocess.run(["snap", "list", "vlc"],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   timeout=6)
                if r.returncode == 0:
                    return ["snap", "run", "vlc"]
            except Exception:
                pass
    found = shutil.which("vlc")
    if found:
        return [found]
    return None


def vlc_exe():
    """Return a usable VLC executable/command, or None."""
    cmd = _vlc_command()
    if not cmd:
        return None
    return " ".join(cmd) if len(cmd) > 1 else cmd[0]


def vlc_probe(timeout=10):
    """Verify VLC actually runs.

    Returns (ok, path, detail) where detail is the version line or an error.
    """
    cmd = _vlc_command()
    if not cmd:
        return False, "", "VLC not found"
    shown = " ".join(cmd)
    try:
        r = subprocess.run(list(cmd) + ["--version"],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           text=True, timeout=timeout,
                           creationflags=_CREATE_NO_WINDOW)
        out = (r.stdout or "").strip()
        first = next((ln.strip() for ln in out.splitlines() if ln.strip()), "")
        if r.returncode == 0 and first:
            return True, shown, first
        return False, shown, first or f"VLC exited with code {r.returncode}"
    except Exception as e:
        return False, shown, f"{shown}: {e}"


# --------------------------------------------------------------------------
# resume / continue watching
# --------------------------------------------------------------------------
def load_resume():
    """Return the saved resume map (path -> {time, length, updated})."""
    try:
        if RESUME_PATH.exists():
            data = json.loads(RESUME_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {}


def _save_resume(data):
    try:
        RESUME_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = RESUME_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(RESUME_PATH)
    except Exception:
        pass


def set_resume_position(path, seconds, length=None):
    key = str(path)
    try:
        seconds = max(0.0, float(seconds or 0))
    except Exception:
        return
    with _resume_lock:
        data = load_resume()
        rec = data.get(key) or {}
        rec["time"] = seconds
        if length:
            try:
                rec["length"] = float(length)
            except Exception:
                pass
        rec["updated"] = datetime.datetime.now().isoformat(timespec="seconds")
        data[key] = rec
        _save_resume(data)


def clear_resume_position(path):
    key = str(path)
    with _resume_lock:
        data = load_resume()
        if key in data:
            del data[key]
            _save_resume(data)


def get_resume_position(path):
    """Seconds to resume a file at, or 0.0 when there is nothing to resume."""
    rec = load_resume().get(str(path)) or {}
    try:
        t = float(rec.get("time") or 0)
        length = float(rec.get("length") or 0)
    except Exception:
        return 0.0
    if t < 5.0:
        return 0.0
    if length and t > length * 0.95:
        clear_resume_position(path)
        return 0.0
    return t


def _vlc_status(port, password, timeout=2.0):
    """Read VLC's HTTP status.json (loopback only)."""
    url = f"http://127.0.0.1:{int(port)}/requests/status.json"
    req = urllib.request.Request(url)
    token = base64.b64encode(f":{password}".encode("utf-8")).decode("ascii")
    req.add_header("Authorization", "Basic " + token)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        payload = r.read().decode("utf-8", "replace")
    return json.loads(payload or "{}")


def _track_resume(path, port, password):
    """Poll VLC's status page and remember the playback position of *path*."""
    global _resume_gen
    _resume_gen += 1
    gen = _resume_gen

    def run():
        misses = 0
        while gen == _resume_gen:
            try:
                data = _vlc_status(port, password)
                misses = 0
            except Exception:
                # VLC may not be up yet, or was started without the http
                # interface (e.g. already running in one-instance mode).
                misses += 1
                if misses >= 12:
                    return
                time.sleep(_RESUME_POLL_SECONDS)
                continue
            if gen != _resume_gen:
                return
            state = str(data.get("state") or "").lower()
            try:
                t = float(data.get("time") or 0)
                length = float(data.get("length") or 0)
            except Exception:
                t, length = 0.0, 0.0
            if state == "stopped":
                if length and t >= length * 0.95:
                    clear_resume_position(path)
                elif t > 5:
                    set_resume_position(path, t, length)
                return
            if t > 0:
                set_resume_position(path, t, length)
            time.sleep(_RESUME_POLL_SECONDS)

    threading.Thread(target=run, daemon=True, name="vlc-resume").start()


def _resume_playlist(path, seconds):
    """Write a tiny m3u so VLC starts one item at a given time."""
    try:
        fd, name = tempfile.mkstemp(prefix="movie-lib-", suffix=".m3u")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write("#EXTM3U\n")
            f.write(f"#EXTVLCOPT:start-time={float(seconds):.1f}\n")
            f.write(str(path) + "\n")
        return name
    except Exception:
        return None


def _cleanup_later(path, delay=90):
    def run():
        time.sleep(delay)
        try:
            os.unlink(path)
        except Exception:
            pass
    threading.Thread(target=run, daemon=True).start()


def play_in_vlc(path, fullscreen=False, one_instance=False, enqueue=False,
                start_time=None, http_port=None, http_password="",
                track_resume=True):
    """Open a file in VLC. Returns (ok, message)."""
    cmd = _vlc_command()
    if not cmd:
        return False, "VLC not found"
    playlist = None
    try:
        args = list(cmd) + ["--started-from-file"]
        if one_instance:
            args.append("--one-instance")
            if enqueue:
                args.append("--playlist-enqueue")
        if fullscreen:
            args.append("--fullscreen")
        if http_port and http_password:
            args += ["--extraintf", "http",
                     "--http-host", "127.0.0.1",
                     "--http-port", str(int(http_port)),
                     "--http-password", str(http_password)]
        target = str(path)
        if start_time:
            try:
                if float(start_time) > 3:
                    playlist = _resume_playlist(path, float(start_time))
                    if playlist:
                        target = playlist
            except Exception:
                playlist = None
        args.append(target)
        subprocess.Popen(args, creationflags=_CREATE_NO_WINDOW)
    except FileNotFoundError:
        return False, f"VLC not found at {cmd[0]}"
    except Exception as e:
        return False, f"VLC found at {cmd[0]} but failed to launch: {e}"
    if playlist:
        _cleanup_later(playlist)
    if track_resume and http_port and http_password:
        _track_resume(path, http_port, http_password)
    return True, "VLC"


def open_default(path):
    """Open with the OS default player (used when VLC is unavailable)."""
    try:
        if os.name == "nt":
            os.startfile(str(path))
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True, "default player"
    except Exception as e:
        return False, str(e)


def play(path, prefer_vlc=True, fullscreen=False, one_instance=False,
         enqueue=False, resume=True, http_port=None, http_password=""):
    """Play a file, preferring VLC. Returns (ok, message)."""
    p = Path(path)
    if not p.exists():
        return False, "File not found"
    if prefer_vlc:
        cmd = _vlc_command()
        if cmd:
            start = get_resume_position(path) if resume else 0.0
            ok, msg = play_in_vlc(
                path, fullscreen=fullscreen,
                one_instance=one_instance, enqueue=enqueue,
                start_time=start or None,
                http_port=http_port, http_password=http_password,
                track_resume=bool(resume and http_port and http_password),
            )
            if ok:
                return ok, msg
            # VLC was found but failed to launch: report it (don't silently hide)
            return False, f"VLC failed to start: {msg}"
        return False, "VLC not found. Set VLC path in Settings or install VLC."
    return open_default(path)


# --------------------------------------------------------------------------
# ffmpeg helpers
# --------------------------------------------------------------------------
def ffmpeg_exe():
    """Return a usable ffmpeg executable path, or None."""
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def _run(args, timeout=40):
    try:
        return subprocess.run(
            args, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            timeout=timeout, creationflags=_CREATE_NO_WINDOW,
        )
    except Exception:
        return None


def probe_duration_minutes(path, ffmpeg=None):
    """Return duration in minutes (float) using ffmpeg, or 0.0 if unknown."""
    if not ffmpeg:
        return 0.0
    proc = _run([ffmpeg, "-hide_banner", "-nostdin", "-i", str(path)], timeout=30)
    if not proc:
        return 0.0
    text = (proc.stderr or b"").decode("utf-8", "ignore")
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", text)
    if not m:
        return 0.0
    h, mm, ss = int(m.group(1)), int(m.group(2)), float(m.group(3))
    return round((h * 3600 + mm * 60 + ss) / 60.0, 2)


def extract_wide_frame(path, dest, ffmpeg=None, at_minutes=None,
                       w=WIDE_W, h=WIDE_H):
    """Grab a single 16:9 crop from a video and save it to dest."""
    if not ffmpeg:
        return False
    sec = 90
    if at_minutes:
        sec = max(10, int(at_minutes * 60 * 0.12))
    vf = (f"scale={w}:{h}:force_original_aspect_ratio=increase,"
          f"crop={w}:{h}")
    for ts in (sec, 30, 8, 0):
        _run([
            ffmpeg, "-hide_banner", "-nostdin", "-y",
            "-ss", str(ts), "-i", str(path),
            "-frames:v", "1", "-vf", vf, "-q:v", "3", str(dest),
        ], timeout=60)
        if dest.exists() and dest.stat().st_size > 1000:
            return True
    return False


# --------------------------------------------------------------------------
# title / filename cleaning
# --------------------------------------------------------------------------
def _tokens_title(raw, fallback_raw=True):
    """Turn a release-style filename into a clean (title, year)."""
    s = raw
    # leading tag groups like [SP] [MM] and @releaser.
    s = re.sub(r"^\s*(?:\[[^\]]*\]\s*)+", " ", s)
    s = re.sub(r"^\s*@\S+?[\.\s]+", " ", s)
    # any bracketed group
    s = re.sub(r"\[[^\]]*\]", " ", s)

    year = None
    my = YEAR_PAREN.search(raw) or YEAR_RE.search(raw)
    if my:
        year = int(my.group(1))

    s = s.replace(".", " ").replace("_", " ")
    s = re.sub(r"\s+", " ", s).strip()

    out = []
    for tok in s.split():
        if tok.startswith("["):          # unbalanced bracket -> stop
            break
        low = tok.strip("()[]{}-,;:!\"'").lower()
        if low in CUT_TAGS:
            break
        if low in LANG_WORDS:
            continue
        if tok.startswith("#") or tok.startswith("@"):
            continue
        if low in {"-", "|", "\u2013", "\u2014"}:
            continue
        out.append(tok)

    cleaned = []
    for tok in out:
        bare = tok.strip("()[]{}")
        if YEAR_RE.fullmatch(bare):                 # standalone year
            continue
        m = re.match(r"^((?:19|20)\d{2})(.*)$", bare)  # year glued to word
        if m and not YEAR_RE.fullmatch(bare):
            rest = m.group(2).strip("-_ ")
            if rest:
                cleaned.append(rest)
            continue
        cleaned.append(tok.strip(".,;:"))

    title = " ".join(cleaned).strip(" -_.:,")
    title = re.sub(r"\s+", " ", title)
    if not title and fallback_raw:
        title = raw.strip()
    return title, year


_JUNK_EP = re.compile(
    r"\d{3,4}p|web|blu-?ray|br-?rip|bd-?rip|x26[45]|h26[45]|hevc|av1|avc|"
    r"hdr|dolby|10bit|8bit|ddp|aac|ac3|dts|esub|multi|dual|remux|hdtv|dvd",
    re.I,
)


def _clean_ep_title(after, episode):
    """Extract a human episode title, or fall back to 'Episode N'."""
    t, _ = _tokens_title(after, fallback_raw=False)
    t = t.strip(" -_.:[]()")
    if not t or not re.search(r"[A-Za-z]{2,}", t) or _JUNK_EP.search(t):
        return f"Episode {episode}"
    return t


def parse_episode(raw):
    """Return (show_title, season, episode, episode_title) or None."""
    m = EP_MARKER.search(raw) or EP_WORDS.search(raw) or EP_MARKER_ALT.search(raw)
    if not m:
        return None
    season, episode = int(m.group(1)), int(m.group(2))
    before = raw[:m.start()]
    after = raw[m.end():]

    show, year = _tokens_title(before)
    ep_title, _ = _tokens_title(after)
    # tidy: drop leftover separators / release guff
    show = show.strip(" -_.")
    ep_title = ep_title.strip(" -_.")
    if ep_title.lower() in {"", show.lower()}:
        ep_title = f"Episode {episode}"
    return show, season, episode, ep_title


# --------------------------------------------------------------------------
# art + metadata providers
# --------------------------------------------------------------------------
def _cover_key(text):
    return hashlib.md5(text.lower().encode("utf-8", "ignore")).hexdigest()[:16]


def _upscale_art(url):
    url = re.sub(r"\d+x\d+bb", "600x600bb", url)
    if "100x100" in url:
        url = url.replace("100x100", "600x600")
    return url


def _session():
    try:
        import requests
        s = requests.Session()
        s.headers.update({"User-Agent": _UA})
        return s
    except Exception:
        return None


def _norm(text):
    return re.sub(r"[^a-z0-9]+", "", (text or "").lower())


# ---- iTunes (poster, no key) --------------------------------------------
def fetch_itunes_art(title, year, kind, session=None, timeout=6):
    if session is None:
        session = _session()
        if session is None:
            return ""
    media = "movie" if kind == "movie" else "tvShow"
    term = f"{title} {year}".strip() if year else title
    art = None
    try:
        for mt in (media, "movie" if media == "tvShow" else "tvShow"):
            r = session.get(ITUNES_URL, params={"term": term, "media": mt, "limit": 5},
                            timeout=timeout)
            if r.status_code != 200:
                continue
            for it in r.json().get("results", []):
                art = it.get("artworkUrl600") or it.get("artworkUrl100") or it.get("artworkUrl60")
                if art:
                    break
            if art:
                break
    except Exception:
        return ""
    return _upscale_art(art) if art else ""


# ---- TMDB ----------------------------------------------------------------
_tmdb_genres = {"movie": {}, "tv": {}}


def _tmdb_genre_map(kind, session):
    cat = "movie" if kind == "movie" else "tv"
    if _tmdb_genres[cat]:
        return _tmdb_genres[cat]
    try:
        r = session.get(f"{TMDB_API}/genre/{cat}/list",
                        params={"api_key": TMDB_API_KEY, "language": "en-US"}, timeout=6)
        if r.status_code == 200:
            _tmdb_genres[cat] = {g["id"]: g["name"] for g in r.json().get("genres", [])}
    except Exception:
        pass
    return _tmdb_genres[cat]


def tmdb_lookup(title, year, kind, session):
    if not TMDB_API_KEY or session is None:
        return None
    endpoint = "search/movie" if kind == "movie" else "search/tv"
    params = {"api_key": TMDB_API_KEY, "query": title,
              "language": "en-US", "include_adult": "false"}
    if year:
        params["year" if kind == "movie" else "first_air_date_year"] = year
    try:
        r = session.get(f"{TMDB_API}/{endpoint}", params=params, timeout=7)
        if r.status_code != 200:
            return None
        results = r.json().get("results") or []
        if not results:
            return None
        top = results[0]
        gmap = _tmdb_genre_map(kind, session)
        genres = [gmap.get(gid) for gid in top.get("genre_ids", []) if gmap.get(gid)]
        date = top.get("release_date") or top.get("first_air_date") or ""
        y = int(date[:4]) if date[:4].isdigit() else year
        art = top.get("backdrop_path") or top.get("poster_path")
        rating = round(float(top.get("vote_average") or 0), 1) or None
        return {
            "overview": (top.get("overview") or "").strip(),
            "genres": genres,
            "rating": rating,
            "year": y,
            "art_url": (TMDB_IMG + art) if art else "",
            "source": "TMDB",
        }
    except Exception:
        return None


# ---- OMDb ----------------------------------------------------------------
def omdb_lookup(title, year, kind, session):
    if not OMDB_API_KEY or session is None:
        return None
    params = {"apikey": OMDB_API_KEY, "t": title, "plot": "short"}
    if year:
        params["y"] = year
    if kind == "series":
        params["type"] = "series"
    try:
        r = session.get(OMDB_URL, params=params, timeout=7)
        if r.status_code != 200:
            return None
        d = r.json()
        if str(d.get("Response")) != "True":
            return None
        genres = [g.strip() for g in (d.get("Genre") or "").split(",") if g.strip()
                  and g.strip() != "N/A"]
        rating = None
        try:
            rating = float(d.get("imdbRating")) if d.get("imdbRating", "N/A") != "N/A" else None
        except Exception:
            rating = None
        y = int(str(d.get("Year", ""))[:4]) if str(d.get("Year", ""))[:4].isdigit() else year
        poster = d.get("Poster") if d.get("Poster", "N/A") != "N/A" else ""
        return {
            "overview": (d.get("Plot") or "").strip() if d.get("Plot") != "N/A" else "",
            "genres": genres,
            "rating": rating,
            "year": y,
            "art_url": poster or "",
            "source": "OMDb",
        }
    except Exception:
        return None


# ---- Groq (AI genre tagging) --------------------------------------------
_AI_GENRES = ("Action", "Adventure", "Animation", "Comedy", "Crime", "Documentary",
              "Drama", "Family", "Fantasy", "Horror", "Mystery", "Romance",
              "Sci-Fi", "Thriller", "War", "Western")


def groq_genres(items, session, timeout=30):
    """items: list of (title, year). Returns {normalized_title: [genres]}."""
    if not GROQ_API_KEY or session is None or not items:
        return {}
    listing = "\n".join(f"- {t} ({y if y else '?'})" for t, y in items[:40])
    prompt = (
        "You are a film librarian. For each title below, reply with 1-3 genres "
        "chosen ONLY from this list: " + ", ".join(_AI_GENRES) + ".\n"
        'Respond with a single JSON object mapping the exact title to an array '
        'of genre strings, e.g. {"Inception": ["Action","Sci-Fi"]}.\n\n'
        "Titles:\n" + listing
    )
    try:
        r = session.post(
            GROQ_URL,
            headers={"Authorization": f"Bearer {GROQ_API_KEY}",
                     "Content-Type": "application/json"},
            json={"model": GROQ_MODEL, "temperature": 0,
                  "response_format": {"type": "json_object"},
                  "messages": [{"role": "user", "content": prompt}]},
            timeout=timeout,
        )
        if r.status_code != 200:
            return {}
        content = r.json()["choices"][0]["message"]["content"]
        data = json.loads(content)
        # map every likely normalized form the model may echo back -> our key
        alias = {}
        for t, y in items:
            key = _norm(t)
            alias[_norm(t)] = key
            if y:
                alias[_norm(str(y) + t)] = key
        out = {}
        for k, v in data.items():
            if isinstance(v, str):
                v = [v]
            if not isinstance(v, list):
                continue
            nk = _norm(str(k))
            key = alias.get(nk)
            if key is None:                       # model echoed a trailing year
                key = re.sub(r"(19|20)\d{2}$", "", nk)
            out[key] = [str(x) for x in v if x]
        return out
    except Exception:
        return {}


def _needs_genres(x):
    g = x.get("genres") or []
    return (not g) or g == ["Uncategorized"]


# --------------------------------------------------------------------------
# art orchestration (always 16:9)
# --------------------------------------------------------------------------
def _download(url, dest, session, timeout=10):
    if not url or session is None:
        return False
    try:
        r = session.get(url, timeout=timeout)
        if r.status_code == 200 and len(r.content) > 1500:
            COVERS_DIR.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(r.content)
            return True
    except Exception:
        pass
    return False


def item_art_meta(path, title, year, kind, duration, ffmpeg, session, force=False):
    """Return (art_path, meta) where art is the card image (or '').

    Online poster art is preferred (TMDB 16:9 backdrop, else the OMDb poster);
    a 16:9 frame from the video itself is only used when there is no internet
    or no online match is found.
    """
    COVERS_DIR.mkdir(parents=True, exist_ok=True)
    key = _cover_key(f"wide|{kind}|{title}|{year}")
    dest = COVERS_DIR / f"{key}.jpg"

    meta = None
    if session is not None:
        meta = tmdb_lookup(title, year, kind, session) or omdb_lookup(title, year, kind, session)

    art = ""
    if dest.exists() and dest.stat().st_size > 800 and not force:
        art = str(dest)
    else:
        # 1) online art first: TMDB backdrop (16:9) or OMDb poster
        if meta and meta.get("art_url"):
            if _download(meta["art_url"], dest, session):
                art = str(dest)
        # 2) keyless iTunes artwork
        if not art and session is not None:
            itunes = fetch_itunes_art(title, year, kind, session)
            if itunes and _download(itunes, dest, session):
                art = str(dest)
        # 3) offline / no match: a real 16:9 frame from the video itself
        if not art and ffmpeg:
            if extract_wide_frame(path, dest, ffmpeg, at_minutes=duration):
                art = str(dest)
    return art, meta


# --------------------------------------------------------------------------
# scanning
# --------------------------------------------------------------------------
def _skip_path(path: Path):
    parts = [p.lower() for p in path.parts]
    for p in parts[:-1]:
        if p in SKIP_PATH_PARTS:
            return True
    low = str(path).lower()
    return any(k in low for k in SKIP_NAME_KEYWORDS)


def _iter_videos(folders):
    seen = set()
    for folder in folders:
        root = Path(folder)
        if not root.exists():
            continue
        for p in root.rglob("*"):
            try:
                if not p.is_file() or p.suffix.lower() not in VIDEO_EXT:
                    continue
            except Exception:
                continue
            if _skip_path(p):
                continue
            key = str(p).lower()
            if key in seen:
                continue
            seen.add(key)
            yield p


def _online_ok(timeout=4):
    try:
        import requests
        r = requests.get(ITUNES_URL, params={"term": "test", "limit": 1}, timeout=timeout)
        return r.status_code == 200
    except Exception:
        return False


def load():
    """Return the saved database, or None if there is no cache yet."""
    if DB_PATH.exists():
        try:
            # utf-8-sig tolerates a BOM written by editors/older tools.
            return json.loads(DB_PATH.read_text(encoding="utf-8-sig"))
        except Exception:
            return None
    return None


def save(db):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    db["generated_at"] = datetime.datetime.now().isoformat(timespec="seconds")
    tmp = DB_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(db, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(DB_PATH)


def empty_db(folders=None):
    return {
        "generated_at": None,
        "settings": {
            "folders": list(folders or DEFAULT_FOLDERS),
            "min_duration_min": 5.0,
            "series_episode_max": 75.0,
            "hidden": [],
        },
        "movies": [],
        "series": [],
    }


def _ensure_genres(items):
    for x in items:
        if not x.get("genres"):
            x["genres"] = ["Uncategorized"]


def scan(progress=None, folders=None, use_online=True, use_metadata=True):
    """Scan configured folders and return a fresh database dict.

    progress: optional callable(message:str, fraction:float).
    """
    def report(msg, frac=None):
        if progress:
            try:
                progress(msg, frac)
            except Exception:
                pass

    db = load() or empty_db(folders)
    settings = db.setdefault("settings", {})
    settings.setdefault("min_duration_min", 5.0)
    settings.setdefault("series_episode_max", 75.0)
    settings.setdefault("hidden", [])
    if folders is not None:
        settings["folders"] = list(folders)
    settings.setdefault("folders", DEFAULT_FOLDERS)

    min_minutes = float(settings["min_duration_min"])
    hidden = {str(h).lower() for h in settings.get("hidden", [])}
    ffmpeg = ffmpeg_exe()

    folders_list = [f for f in settings["folders"] if Path(f).exists()]
    report("Discovering video files...", 0.02)
    files = [p for p in _iter_videos(folders_list) if str(p).lower() not in hidden]

    online = None
    if use_online and _online_ok():
        online = _session()

    total = max(1, len(files))
    movies_raw = []
    series_map = {}

    for i, path in enumerate(files, 1):
        report(f"Reading {path.name[:48]}", 0.02 + 0.68 * (i / total))
        dur = probe_duration_minutes(path, ffmpeg)
        if dur and dur < min_minutes:
            continue  # clips / shorts / UI assets

        raw = path.stem
        ep = parse_episode(raw)
        # Only an explicit episode marker makes something a series. A lone short
        # file (e.g. "Movie Part 2", 40 min) is still a movie - duration alone
        # is not a reliable signal.
        is_series = ep is not None
        try:
            size = path.stat().st_size
        except Exception:
            size = 0
        added = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        if is_series:
            if ep:
                show, season, episode, ep_title = ep
            else:
                show, _ = _tokens_title(raw)
                season = 1
                episode = len(series_map.get(_norm(show), {}).get("episodes", [])) + 1
                ep_title = f"Episode {episode}"
            show = show or path.parent.name or "Unknown Series"
            key = _norm(show) or _norm(str(path.parent))
            year = None
            my = YEAR_PAREN.search(raw) or YEAR_RE.search(raw)
            if my:
                year = int(my.group(1))
            entry = series_map.setdefault(key, {
                "id": key[:12] or _cover_key(show)[:12],
                "title": show,
                "year": year,
                "cover": "",
                "path": str(path.parent),
                "episodes": [],
                "_first_path": str(path),
                "_first_dur": dur,
            })
            if year and not entry.get("year"):
                entry["year"] = year
            epkey = (season, episode)
            # keep the largest file for a duplicated episode
            for existing in entry["episodes"]:
                if (existing.get("season"), existing.get("episode")) == epkey:
                    if size > existing.get("size", 0):
                        existing.update({
                            "title": ep_title, "path": str(path), "size": size,
                            "duration_min": dur, "added": added,
                        })
                    break
            else:
                entry["episodes"].append({
                    "title": ep_title, "path": str(path), "season": season,
                    "episode": episode, "size": size, "duration_min": dur,
                    "added": added,
                })
        else:
            title, year = _tokens_title(raw)
            title = title or raw
            movies_raw.append({
                "title": title, "year": year, "path": str(path),
                "size": size, "duration_min": dur, "added": added,
                "_key": (_norm(title), year),
            })

    # dedupe movies (same title+year -> keep largest file)
    movies = {}
    for m in movies_raw:
        k = m["_key"]
        if k not in movies or m["size"] > movies[k]["size"]:
            movies[k] = m
    movies = list(movies.values())

    # finalise series
    series_list = []
    for s in series_map.values():
        eps = sorted(s["episodes"], key=lambda e: (e.get("season", 1), e.get("episode", 1)))
        seasons = sorted({e.get("season", 1) for e in eps})
        s["episodes"] = eps
        s["season_count"] = len(seasons)
        s["episode_count"] = len(eps)
        s["duration_min"] = round(sum(e.get("duration_min", 0) for e in eps), 2)
        s.pop("_first_path", None)
        s.pop("_first_dur", None)
        series_list.append(s)
    series_list.sort(key=lambda s: (s["title"].lower(), str(s.get("year", ""))))

    # art + metadata (16:9)
    grand = max(1, len(movies) + len(series_list))
    done = 0
    for m in movies:
        done += 1
        report(f"Artwork: {m['title'][:44]}", 0.70 + 0.28 * (done / grand))
        if use_metadata:
            m["cover"], meta = item_art_meta(m["path"], m["title"], m.get("year"),
                                             "movie", m.get("duration_min", 0), ffmpeg, online,
                                             force=bool(online))
            if meta:
                if meta.get("overview"):
                    m["overview"] = meta["overview"]
                if meta.get("genres"):
                    m["genres"] = meta["genres"]
                if meta.get("rating"):
                    m["rating"] = meta["rating"]
                if meta.get("year") and not m.get("year"):
                    m["year"] = meta["year"]
        else:
            m["cover"] = _cover_for_only(m["path"], m.get("duration_min", 0), ffmpeg)
        m["id"] = _cover_key(f"{m['title']}|{m.get('year')}|{m['path']}")
        m.pop("_key", None)
    for s in series_list:
        done += 1
        report(f"Artwork: {s['title'][:44]}", 0.70 + 0.28 * (done / grand))
        first_path = s["episodes"][0]["path"] if s["episodes"] else s.get("path", "")
        first_dur = s["episodes"][0].get("duration_min", 0) if s["episodes"] else 0
        if use_metadata:
            s["cover"], meta = item_art_meta(first_path, s["title"], s.get("year"),
                                             "series", first_dur, ffmpeg, online,
                                             force=bool(online))
            if meta:
                if meta.get("overview"):
                    s["overview"] = meta["overview"]
                if meta.get("genres"):
                    s["genres"] = meta["genres"]
                if meta.get("rating"):
                    s["rating"] = meta["rating"]
                if meta.get("year") and not s.get("year"):
                    s["year"] = meta["year"]
        else:
            s["cover"] = _cover_for_only(first_path, first_dur, ffmpeg)

    # AI genre tagging for anything still missing genres
    if use_metadata and online is not None and GROQ_API_KEY:
        missing = [(x["title"], x.get("year")) for x in (movies + series_list) if _needs_genres(x)]
        if missing:
            report("AI: tagging genres...", 0.985)
            gmap = groq_genres(missing, online)
            for x in movies + series_list:
                if _needs_genres(x):
                    g = gmap.get(_norm(x["title"]))
                    if g:
                        x["genres"] = g

    _ensure_genres(movies + series_list)

    if online:
        try:
            online.close()
        except Exception:
            pass

    movies.sort(key=lambda m: (m["title"].lower(), str(m.get("year", ""))))
    db["movies"] = movies
    db["series"] = series_list
    db["settings"]["folders"] = settings["folders"]
    report("Saving library...", 0.995)
    save(db)
    report("Done", 1.0)
    return db


def _cover_for_only(path, duration, ffmpeg):
    """Offline 16:9 art only (frame grab)."""
    if not ffmpeg:
        return ""
    COVERS_DIR.mkdir(parents=True, exist_ok=True)
    dest = COVERS_DIR / f"{_cover_key(f'frame|{path}')}.jpg"
    if dest.exists() and dest.stat().st_size > 800:
        return str(dest)
    if extract_wide_frame(path, dest, ffmpeg, at_minutes=duration or None):
        return str(dest)
    return ""


def enrich_existing(progress=None, force=False, do_metadata=True):
    """Enrich the already-scanned library (16:9 art + metadata) without
    re-walking the folders or re-probing durations.

    Returns the updated db (also saved).
    """
    def report(msg, frac=None):
        if progress:
            try:
                progress(msg, frac)
            except Exception:
                pass

    db = load()
    if not db:
        return None
    ffmpeg = ffmpeg_exe()
    online = _session() if (do_metadata and _online_ok()) else None

    movies = db.get("movies", [])
    series = db.get("series", [])
    jobs = []
    for m in movies:
        jobs.append(("movie", m, m.get("path", ""), m.get("duration_min", 0)))
    for s in series:
        first = s["episodes"][0] if s.get("episodes") else {}
        jobs.append(("series", s, first.get("path", s.get("path", "")),
                     first.get("duration_min", 0)))

    total = max(1, len(jobs))
    for i, (kind, item, path, dur) in enumerate(jobs, 1):
        report(f"Artwork: {item.get('title', '')[:42]}", 0.02 + 0.9 * (i / total))
        if do_metadata:
            art, meta = item_art_meta(path, item.get("title", ""), item.get("year"),
                                      kind, dur, ffmpeg, online, force=force or bool(online))
            if art:
                item["cover"] = art
            if meta:
                if meta.get("overview"):
                    item["overview"] = meta["overview"]
                if meta.get("genres"):
                    item["genres"] = meta["genres"]
                if meta.get("rating"):
                    item["rating"] = meta["rating"]
                if meta.get("year") and not item.get("year"):
                    item["year"] = meta["year"]
        else:
            art = _cover_for_only(path, dur, ffmpeg)
            if art:
                item["cover"] = art

    if do_metadata and online is not None and GROQ_API_KEY:
        missing = [(x.get("title", ""), x.get("year")) for x in (movies + series)
                   if _needs_genres(x)]
        if missing:
            report("AI: tagging genres...", 0.97)
            gmap = groq_genres(missing, online)
            for x in movies + series:
                if _needs_genres(x):
                    g = gmap.get(_norm(x.get("title", "")))
                    if g:
                        x["genres"] = g

    _ensure_genres(movies + series)
    if online:
        try:
            online.close()
        except Exception:
            pass
    report("Saving library...", 0.99)
    save(db)
    report("Done", 1.0)
    return db


if __name__ == "__main__":
    def _p(msg, frac=None):
        pct = f"{int(frac * 100):3d}%" if frac is not None else "    "
        print(f"[{pct}] {msg}")

    import sys as _sys
    if len(_sys.argv) > 1 and _sys.argv[1] == "enrich":
        result = enrich_existing(progress=_p, force="--force" in _sys.argv)
    else:
        result = scan(progress=_p)
    print(f"\nMovies: {len(result['movies'])}  "
          f"Series: {len(result['series'])}  "
          f"Episodes: {sum(s['episode_count'] for s in result['series'])}")
