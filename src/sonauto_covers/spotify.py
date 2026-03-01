import re
import warnings
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import spotipy  # type: ignore[import-untyped]
from spotipy.oauth2 import SpotifyOAuth  # type: ignore[import-untyped]
from spotipy.oauth2 import SpotifyClientCredentials  # type: ignore[import-untyped]

CACHE_PATH = Path(".cache")
_REDIRECT_URI = "http://127.0.0.1:8888/callback"
_SCOPE = "playlist-read-private"


@dataclass
class Track:
    name: str
    artists: list[str]
    album: str
    id: str | None = field(default=None)
    is_instrumental: bool = field(default=False)


@dataclass
class Playlist:
    name: str
    id: str
    track_count: int
    owner: str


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


def _build_auth_manager(
    client_id: str, client_secret: str, *, open_browser: bool = True
) -> SpotifyOAuth:
    return SpotifyOAuth(
        client_id=client_id,
        client_secret=client_secret,
        redirect_uri=_REDIRECT_URI,
        scope=_SCOPE,
        open_browser=open_browser,
    )


def _build_client(
    client_id: str, client_secret: str, *, open_browser: bool = True
) -> spotipy.Spotify:
    auth = _build_auth_manager(client_id, client_secret, open_browser=open_browser)
    return spotipy.Spotify(auth_manager=auth)


def is_logged_in(client_id: str, client_secret: str) -> bool:
    """Check if a valid cached Spotify token exists."""
    if not CACHE_PATH.exists():
        return False
    auth = _build_auth_manager(client_id, client_secret, open_browser=False)
    token = auth.get_cached_token()
    return token is not None


def do_login(client_id: str, client_secret: str) -> None:
    """Trigger Spotify OAuth flow and cache the token."""
    sp = _build_client(client_id, client_secret, open_browser=True)
    sp.current_user()


def do_logout() -> None:
    """Remove the cached Spotify token."""
    if CACHE_PATH.exists():
        CACHE_PATH.unlink()


def get_user_playlists(client_id: str, client_secret: str) -> list[Playlist]:
    """Fetch all playlists visible to the current user."""
    sp = _build_client(client_id, client_secret)
    playlists: list[Playlist] = []
    results: Any = sp.current_user_playlists(limit=50)
    while results:
        for item in results["items"]:
            if item is None:
                continue
            # Feb 2026 API: "tracks" renamed to "items"
            tracks_info = item.get("items") or item.get("tracks") or {}
            playlists.append(
                Playlist(
                    name=item.get("name", ""),
                    id=item["id"],
                    track_count=tracks_info.get("total", 0),
                    owner=(item.get("owner") or {}).get("display_name")
                    or (item.get("owner") or {}).get("id", ""),
                )
            )
        if results.get("next"):
            results = sp.next(results)
        else:
            break
    return playlists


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
                id=track.get("id"),
            )
        )
    return tracks


@dataclass
class PlaylistResult:
    name: str
    tracks: list[Track]


def get_playlist_tracks(
    client_id: str, client_secret: str, playlist_url: str
) -> PlaylistResult:
    playlist_id = extract_playlist_id(playlist_url)
    sp = _build_client(client_id, client_secret)

    # Fetch playlist name
    playlist_info: Any = sp._get(f"playlists/{playlist_id}")  # noqa: SLF001
    playlist_name: str = playlist_info.get("name", playlist_id)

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
    return PlaylistResult(name=playlist_name, tracks=tracks)


def fetch_audio_features(
    client_id: str, client_secret: str, tracks: list[Track]
) -> None:
    """Batch-fetch audio features and set is_instrumental on tracks."""
    tracks_with_ids = [t for t in tracks if t.id is not None]
    if not tracks_with_ids:
        return

    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", category=DeprecationWarning)
        sp = spotipy.Spotify(
            client_credentials_manager=SpotifyClientCredentials(
                client_id=client_id, client_secret=client_secret
            )
        )

        for i in range(0, len(tracks_with_ids), 100):
            batch = tracks_with_ids[i : i + 100]
            ids = [t.id for t in batch if t.id is not None]
            raw_results: Any = sp.audio_features(ids)
            if raw_results is None:
                continue
            results: list[dict[str, Any] | None] = raw_results
            for track, features in zip(batch, results):
                if features is None:
                    continue
                if features.get("instrumentalness", 0.0) > 0.5:
                    track.is_instrumental = True
