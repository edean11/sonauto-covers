import os
import sys
from dataclasses import dataclass

from dotenv import load_dotenv

SONAUTO_BASE_URL = "https://api.sonauto.ai/v1"
POLL_INTERVAL = 5
MAX_CONCURRENT = 3
CREDITS_PER_SONG = 100


@dataclass
class Config:
    spotify_client_id: str
    spotify_client_secret: str
    sonauto_api_key: str


def load_config() -> Config:
    load_dotenv()

    spotify_client_id = os.environ.get("SPOTIFY_CLIENT_ID", "")
    spotify_client_secret = os.environ.get("SPOTIFY_CLIENT_SECRET", "")
    sonauto_api_key = os.environ.get("SONAUTO_API_KEY", "")

    missing = [
        name
        for name, value in [
            ("SPOTIFY_CLIENT_ID", spotify_client_id),
            ("SPOTIFY_CLIENT_SECRET", spotify_client_secret),
            ("SONAUTO_API_KEY", sonauto_api_key),
        ]
        if not value
    ]

    if missing:
        print(
            f"Error: missing required environment variables: {', '.join(missing)}",
            file=sys.stderr,
        )
        sys.exit(1)

    return Config(
        spotify_client_id=spotify_client_id,
        spotify_client_secret=spotify_client_secret,
        sonauto_api_key=sonauto_api_key,
    )
