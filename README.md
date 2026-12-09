# Movies & Series Library

A **Netflix-style desktop app** that turns your local movie and TV-show folders into a beautiful, browsable library. It scans your drives, detects movies vs. episodes, pulls in artwork and metadata, and plays everything in VLC — all from a fast, modern Python GUI.

> Built with Python, CustomTkinter, Pillow, ffmpeg (imageio-ffmpeg) and optional metadata APIs (TMDB, OMDb, Groq).

---

## ✨ Features

- **Automatic library scan** — point it at folders and it finds every movie and episode.
- **Netflix-style UI** — large 16:9 landscape cards (backdrops / real video frames, never stretched posters), hero banner, genre chips and a collapsible tree sidebar.
- **Smart detection** — separates movies from TV episodes using episode markers and duration, then groups episodes into shows and seasons.
- **Rich metadata** — plot/synopsis, genres, IMDb rating and correct year from **OMDb** and **TMDB**.
- **AI genre tagging (optional)** — uses **Groq** to tag titles that have no genres yet.
- **Automatic artwork** — TMDB backdrop → OMDb poster → free keyless iTunes art → a frame grabbed from the video itself.
- **VLC playback** — prefers VLC when installed, otherwise the default player.
- **Search, filters and themes** — search anywhere, browse by genre/show/season, and switch between Dark, Light, Aqua Blue and Glow themes.
- **One-click build** — `build.bat` packages everything into a single standalone `.exe`.

---

## 🚀 Getting Started (run from source)

```bash
git clone <your-repo-url>
cd "moviesseries library"

# 1. Install dependencies
python -m pip install customtkinter pillow python-dotenv requests imageio-ffmpeg

# 2. Create your private config file
#    (copy the example, then add your own API keys - see below)
copy .env.example src\.env      # Windows
# cp .env.example src/.env       # macOS / Linux

# 3. Launch
python src/movie_app.py
```

> Requires **Python 3.9+**. VLC and ffmpeg are optional but recommended.

---

## 🔑 API Keys (bring your own)

The app works **without any keys** — it simply uses the free keyless iTunes artwork and frames from your own video files. API keys only unlock richer metadata and AI tagging.

**All keys live in `src/.env`, which is git-ignored and never uploaded.** Start from `.env.example`:

```bash
copy .env.example src\.env
```

Then fill in whichever keys you want:

### OMDb — plot, genres, IMDb rating (free)
1. Go to <https://www.omdbapi.com/apikey.aspx>
2. Pick the **FREE** plan (1,000 requests/day) and submit your email.
3. Open the confirmation email and click **Activate**.
4. Copy the key into `OMDB_API_KEY=` in `src/.env`.

### TMDB — high-quality 16:9 backdrops (free)
1. Create an account at <https://www.themoviedb.org/signup>
2. Open <https://www.themoviedb.org/settings/api>
3. Request an API key and choose **Developer**.
4. Copy the **API Key (v3 auth)** into `TMDB_API_KEY=` in `src/.env`.

### Groq — AI genre tagging (free, optional)
1. Create an account at <https://console.groq.com>
2. Open <https://console.groq.com/keys>
3. Click **Create API Key** and copy the `gsk_...` value into `GROQ_API_KEY=` in `src/.env`.

> ⚠️ **Never commit `src/.env`.** It is already in `.gitignore`. If a key ever leaks, revoke it on the provider's dashboard and generate a new one.

---

## 📦 Build a standalone `.exe`

Double-click **`build.bat`** (or run it from a terminal). It installs PyInstaller + dependencies, then produces:

```
dist\MoviesSeriesLibrary.exe
```

The bundled library data (`movie_library\data`) is shipped next to the exe so it opens populated.

---

## 🗂 Project structure

```
moviesseries library/
├─ src/
│  ├─ movie_app.py        # CustomTkinter UI
│  ├─ settings.json       # UI/theme settings (local)
│  ├─ .env                # YOUR private keys (git-ignored)
│  └─ assets/movie.ico
├─ movie_library/
│  ├─ scanner.py          # scanning + metadata backend
│  └─ data/               # library.json + downloaded covers (git-ignored)
├─ .env.example           # template showing which keys exist
├─ build.bat              # one-click PyInstaller build
└─ README.md
```

---

## 🛠 Tech stack

| Layer | Technology |
|-------|------------|
| GUI | CustomTkinter, Tkinter, Pillow |
| Scanning | pathlib, ffmpeg via `imageio-ffmpeg` |
| Metadata | OMDb, TMDB, iTunes Search API, Groq |
| Packaging | PyInstaller |

---

## 📄 License

Add your preferred license here (e.g. MIT). No license file is included yet.
