import re
from dataclasses import dataclass
from typing import Any

import spotipy  # type: ignore[import-untyped]
from spotipy.oauth2 import SpotifyClientCredentials  # type: ignore[import-untyped]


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


def get_playlist_tracks(
    client_id: str, client_secret: str, playlist_url: str
) -> list[Track]:
    playlist_id = extract_playlist_id(playlist_url)
    sp = spotipy.Spotify(
        auth_manager=SpotifyClientCredentials(
            client_id=client_id, client_secret=client_secret
        )
    )
    results: Any = sp.playlist_items(playlist_id, additional_types=["track"])
    tracks: list[Track] = []
    while True:
        for item in results["items"]:
            if item.get("is_local"):
                continue
            track = item.get("track")
            if track is None:
                continue
            tracks.append(
                Track(
                    name=track["name"],
                    artists=[a["name"] for a in track["artists"]],
                    album=track["album"]["name"],
                )
            )
        if results["next"] is None:
            break
        results = sp.next(results)
    return tracks
