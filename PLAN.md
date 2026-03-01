# Sonauto Covers CLI Tool

## Context

Build a Python CLI tool that reads a Spotify playlist, generates AI cover songs via the Sonauto API, downloads the resulting MP3s, and creates a local M3U playlist. Two modes: **cover** (one artist covers all songs) and **mashup** (artists randomly cover each other's songs).

Spotify playlists can't contain custom audio, so output is local MP3 files + M3U playlist file.

## Project Structure

```
/home/edean/Code/sonauto-covers/
├── pyproject.toml          # uv/hatchling, entry point: sonauto-covers
├── .env.example            # Credential template
├── .gitignore
├── README.md               # Setup guide + usage
└── src/sonauto_covers/
    ├── __init__.py
    ├── cli.py              # Click CLI: cover, mashup, balance commands
    ├── config.py            # .env loading, validation, constants
    ├── spotify.py           # Fetch playlist tracks via spotipy
    ├── sonauto.py           # Sonauto API client (generate, poll, download)
    ├── generator.py         # Concurrent job orchestration
    └── playlist.py          # M3U playlist writer
```

## CLI Interface

```bash
# Cover: one artist covers every song
sonauto-covers cover <PLAYLIST_URL> "<ARTIST>" [-o output_dir] [-c concurrency] [--dry-run]

# Mashup: artists randomly cover each other's songs (no self-covers)
sonauto-covers mashup <PLAYLIST_URL> [-o output_dir] [-c concurrency] [--dry-run]

# Check credit balance
sonauto-covers balance
```

## Implementation Plan

### 1. `config.py` — Environment & Constants
- Load `.env` via `python-dotenv`
- Validate `SPOTIFY_CLIENT_ID`, `SPOTIFY_CLIENT_SECRET`, `SONAUTO_API_KEY` are present
- Constants: `SONAUTO_BASE_URL = "https://api.sonauto.ai/v1"`, `POLL_INTERVAL = 5s`, `MAX_CONCURRENT = 3`, `CREDITS_PER_SONG = 100`

### 2. `spotify.py` — Playlist Extraction
- `Track` dataclass: `name`, `artists: list[str]`, `album`
- `extract_playlist_id()`: parse URL/URI formats
- `get_playlist_tracks()`: use spotipy `SpotifyClientCredentials` (no user login needed for public playlists), handle pagination, skip local/unavailable tracks

### 3. `sonauto.py` — Sonauto API Client
- `SonautoClient` class with `requests.Session` for connection pooling
- `generate(prompt)` → POST `/generations/v2`, returns `task_id` (fixed 1:35 songs, 100 credits each)
- `poll_status(task_id)` → GET `/generations/status/{task_id}`
- `wait_for_completion(task_id)` → poll every 5s until SUCCESS/FAILURE, 5 min timeout
- `get_result(task_id)` → GET `/generations/{task_id}`, extract `song_paths[0]`
- `download(url, dest)` → stream MP3 to disk
- `get_balance()` → GET `/credits/balance`

### 4. `generator.py` — Job Orchestration
- `CoverJob` dataclass: track, cover_artist, prompt, output_filename
- `build_cover_jobs()`: prompt = `"{artist} cover of {song} by {original_artist}"`
- `build_mashup_jobs()`: derangement algorithm — shuffle artists so no one covers their own song, fallback to rotation
- `run_jobs()`: `ThreadPoolExecutor(max_workers=3)` runs jobs concurrently, prints progress as `[3/15] OK: filename.mp3`
- Each thread: generate → poll → download → return `JobResult`
- Individual failures don't abort the batch

### 5. `playlist.py` — M3U Writer
- Extended M3U format with `#EXTINF` metadata
- Relative paths, only includes successful generations
- Output dir structure: `{name}/` containing `.m3u` + all `.mp3` files

### 6. `cli.py` — Click Commands
- `cover`: fetch tracks → build cover jobs → check credits (warn if insufficient) → run jobs → write M3U
- `mashup`: same flow but with `build_mashup_jobs()`
- `balance`: display credit breakdown and songs possible
- `--dry-run`: show prompts without API calls

### 7. `pyproject.toml`
- Dependencies: `click`, `spotipy`, `requests`, `python-dotenv`
- Entry point: `sonauto-covers = "sonauto_covers.cli:main"`
- Build: hatchling

### 8. `README.md` — Setup Guide
- Create Spotify app at developer.spotify.com/dashboard → get client ID/secret
- Get Sonauto API key at sonauto.ai/developers (free 1500 credits = ~15 songs)
- `cp .env.example .env` and fill in credentials
- `uv sync && uv run sonauto-covers cover ...`

## Key Design Decisions
- **Client Credentials Flow** for Spotify (no browser OAuth needed, works for public playlists)
- **Threads, not asyncio** — polling with `time.sleep` is inherently blocking; threads are simpler
- **3 concurrent by default** — conservative to avoid rate limits; configurable via `--concurrency`
- **Sonauto v2** — fixed 1:35 songs, simpler and cheaper than v3-preview
- **Non-fatal individual failures** — one failed generation doesn't stop others

## Verification
1. `uv sync` succeeds
2. `sonauto-covers balance` returns credit info (validates Sonauto key)
3. `sonauto-covers cover <url> "Artist" --dry-run` shows prompts (validates Spotify credentials + playlist parsing)
4. `sonauto-covers cover <url> "Artist"` with a small playlist (~2-3 songs) generates MP3s and M3U
5. Open the M3U in a media player to confirm playback
