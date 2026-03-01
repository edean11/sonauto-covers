import re
from dataclasses import dataclass
from typing import Any

import spotipy  # type: ignore[import-untyped]
from spotipy.oauth2 import SpotifyOAuth  # type: ignore[import-untyped]


@dataclass
class Track:
    name: str
    artists: list[str]
    album: str


def extract_playlist_id(url_or_uri: str) -> str:
    if url_or_uri.startswith("https://"):
        match = re.search(r"playlist/([a-zA-Z0-9]+)", url_or_uri)
        if match:
            return match.group(1)
        raise ValueError(f"Could not extract playlist ID from URL: {url_or_uri}")
    if url_or_uri.startswith("spotify:"):
        parts = url_or_uri.split(":")
        if len(parts) == 3 and parts[1] == "playlist":
            return parts[2]
        raise ValueError(f"Unrecognized Spotify URI format: {url_or_uri}")
    if re.fullmatch(r"[a-zA-Z0-9]+", url_or_uri):
        return url_or_uri
    raise ValueError(f"Unrecognized playlist ID format: {url_or_uri}")


def _parse_items(results: dict[str, Any]) -> list[Track]:
    """Parse tracks from a playlist items response page."""
    tracks: list[Track] = []
    for item in results.get("items", []):
        if item.get("is_local"):
            continue
        # Feb 2026 API: nested key is "item"; fall back to "track" for compat
        track = item.get("item") or item.get("track")
        if track is None:
            continue
        tracks.append(
            Track(
                name=track["name"],
                artists=[a["name"] for a in track["artists"]],
                album=track["album"]["name"],
            )
        )
    return tracks


def get_playlist_tracks(
    client_id: str, client_secret: str, playlist_url: str
) -> list[Track]:
    playlist_id = extract_playlist_id(playlist_url)
    sp = spotipy.Spotify(
        auth_manager=SpotifyOAuth(
            client_id=client_id,
            client_secret=client_secret,
            redirect_uri="http://127.0.0.1:8888/callback",
            scope="playlist-read-private",
            open_browser=True,
        )
    )

    # Feb 2026 API: /playlists/{id}/tracks removed, use /items instead.
    # spotipy doesn't support the new endpoint yet, so use raw requests.
    raw: Any = sp._get(  # noqa: SLF001
        f"playlists/{playlist_id}/items",
        limit=100,
        additional_types="track",
    )
    tracks = _parse_items(raw)
    while raw.get("next"):
        raw = sp._get(raw["next"])  # noqa: SLF001
        tracks += _parse_items(raw)
    return tracks
