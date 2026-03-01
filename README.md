# Sonauto Covers

CLI tool that reads a Spotify playlist, generates AI cover songs via the Sonauto API, downloads the resulting MP3s, and creates a local M3U playlist.

## Setup

If you have Claude Code, run `/onboard` for a guided setup experience. Otherwise:

1. Create a Spotify app at https://developer.spotify.com/dashboard — set redirect URI to `http://127.0.0.1:8888/callback`
2. Get a Sonauto API key at https://sonauto.ai/developers (free 1500 credits = ~15 songs)
3. Copy and fill in credentials:
   ```bash
   cp .env.example .env
   # Fill in SPOTIFY_CLIENT_ID, SPOTIFY_CLIENT_SECRET, SONAUTO_API_KEY
   ```
4. Install and run:
   ```bash
   uv sync
   uv run sonauto-covers --help
   ```

## Usage

```bash
# Interactive guided flow (recommended)
sonauto-covers go

# Cover: one artist covers every song
sonauto-covers cover <PLAYLIST_URL> "<ARTIST>" [-o output_dir] [-c concurrency] [--dry-run]

# Mashup: artists randomly cover each other's songs (no self-covers)
sonauto-covers mashup <PLAYLIST_URL> [-o output_dir] [-c concurrency] [--dry-run]

# Check credit balance
sonauto-covers balance

# Manage Spotify session
sonauto-covers login
sonauto-covers logout
```
