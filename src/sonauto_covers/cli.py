from pathlib import Path

import click

from .config import CREDITS_PER_SONG, load_config
from .generator import build_cover_jobs, build_mashup_jobs, run_jobs, sanitize_filename
from .playlist import write_m3u
from .sonauto import SonautoClient
from .spotify import (
    CACHE_PATH,
    do_login,
    do_logout,
    get_playlist_tracks,
    get_user_playlists,
    is_logged_in,
)


def _build_output_path(
    base: str, playlist_name: str, mode: str, artist: str | None
) -> Path:
    from datetime import datetime

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    folder = sanitize_filename(playlist_name)
    if mode == "cover" and artist:
        subfolder = sanitize_filename(f"cover_{artist}_{ts}")
    else:
        subfolder = f"mashup_{ts}"
    return Path(base) / folder / subfolder


@click.group()
def main() -> None:
    """Generate AI cover songs from Spotify playlists via Sonauto."""


@main.command()
@click.argument("playlist_url")
@click.argument("artist")
@click.option("-o", "--output", default="output", help="Output directory")
@click.option("-c", "--concurrency", default=3, help="Max concurrent generations")
@click.option("--dry-run", is_flag=True, help="Show prompts without calling API")
def cover(
    playlist_url: str,
    artist: str,
    output: str,
    concurrency: int,
    dry_run: bool,
) -> None:
    """One artist covers every song in a playlist."""
    config = load_config()
    result = get_playlist_tracks(
        config.spotify_client_id, config.spotify_client_secret, playlist_url
    )
    click.echo(f"Found {len(result.tracks)} tracks in {result.name}")
    output_path = _build_output_path(output, result.name, "cover", artist)
    jobs = build_cover_jobs(result.tracks, artist, output_path)

    if dry_run:
        for job in jobs:
            click.echo(f"  {job.output_filename}: {job.prompt}")
        return

    client = SonautoClient(config.sonauto_api_key)
    balance = client.get_balance()
    needed = len(jobs) * CREDITS_PER_SONG
    click.echo(f"Credits: {balance} available, {needed} needed")
    if balance < needed:
        click.echo(f"Warning: insufficient credits ({balance} < {needed})", err=True)

    output_path.mkdir(parents=True, exist_ok=True)
    results = run_jobs(jobs, client, output_path, concurrency)
    playlist_file = write_m3u(results, output_path, "covers")
    successes = sum(1 for r in results if r.success)
    click.echo(f"Done. {successes}/{len(results)} songs generated.")
    if playlist_file:
        click.echo(f"Playlist: {playlist_file}")


@main.command()
@click.argument("playlist_url")
@click.option("-o", "--output", default="output", help="Output directory")
@click.option("-c", "--concurrency", default=3, help="Max concurrent generations")
@click.option("--dry-run", is_flag=True, help="Show prompts without calling API")
def mashup(
    playlist_url: str,
    output: str,
    concurrency: int,
    dry_run: bool,
) -> None:
    """Artists randomly cover each other's songs (no self-covers)."""
    config = load_config()
    result = get_playlist_tracks(
        config.spotify_client_id, config.spotify_client_secret, playlist_url
    )
    click.echo(f"Found {len(result.tracks)} tracks in {result.name}")
    output_path = _build_output_path(output, result.name, "mashup", None)
    jobs = build_mashup_jobs(result.tracks, output_path)

    if dry_run:
        for job in jobs:
            click.echo(f"  {job.output_filename}: {job.prompt}")
        return

    client = SonautoClient(config.sonauto_api_key)
    balance = client.get_balance()
    needed = len(jobs) * CREDITS_PER_SONG
    click.echo(f"Credits: {balance} available, {needed} needed")
    if balance < needed:
        click.echo(f"Warning: insufficient credits ({balance} < {needed})", err=True)

    output_path.mkdir(parents=True, exist_ok=True)
    results = run_jobs(jobs, client, output_path, concurrency)
    playlist_file = write_m3u(results, output_path, "mashup")
    successes = sum(1 for r in results if r.success)
    click.echo(f"Done. {successes}/{len(results)} songs generated.")
    if playlist_file:
        click.echo(f"Playlist: {playlist_file}")


@main.command()
def balance() -> None:
    """Check Sonauto credit balance."""
    config = load_config()
    client = SonautoClient(config.sonauto_api_key)
    credits = client.get_balance()
    click.echo(f"Credits: {credits} ({credits // CREDITS_PER_SONG} songs)")


@main.command()
def login() -> None:
    """Log in to Spotify (opens browser for OAuth)."""
    config = load_config()
    if is_logged_in(config.spotify_client_id, config.spotify_client_secret):
        click.echo("Already logged in to Spotify.")
        return
    click.echo("Opening browser for Spotify login...")
    do_login(config.spotify_client_id, config.spotify_client_secret)
    click.echo("Logged in successfully!")


@main.command()
def logout() -> None:
    """Log out of Spotify (clear cached token)."""
    if CACHE_PATH.exists():
        do_logout()
        click.echo("Logged out of Spotify.")
    else:
        click.echo("Not currently logged in.")


@main.command()
@click.option("-o", "--output", default="output", help="Output directory")
@click.option("-c", "--concurrency", default=3, help="Max concurrent generations")
def go(output: str, concurrency: int) -> None:
    """Interactive guided flow for generating covers."""
    from InquirerPy import inquirer  # type: ignore[import-untyped]

    config = load_config()

    # Step 1: Check/trigger Spotify login
    if not is_logged_in(config.spotify_client_id, config.spotify_client_secret):
        click.echo("Not logged in to Spotify. Starting login...")
        do_login(config.spotify_client_id, config.spotify_client_secret)
        click.echo("Logged in!\n")
    else:
        click.echo("Spotify: logged in\n")

    # Step 2: Select playlist
    click.echo("Fetching your playlists...")
    playlists = get_user_playlists(
        config.spotify_client_id, config.spotify_client_secret
    )

    if not playlists:
        click.echo("No playlists found.", err=True)
        return

    playlist_choices = [
        {"name": f"{p.name} ({p.track_count} tracks)", "value": p} for p in playlists
    ]
    selected = inquirer.select(  # pyright: ignore[reportPrivateImportUsage]
        message="Select a playlist:",
        choices=playlist_choices,
    ).execute()

    # Step 3: Select mode
    mode = inquirer.select(  # pyright: ignore[reportPrivateImportUsage]
        message="Mode:",
        choices=[
            {"name": "Cover  — one artist covers every song", "value": "cover"},
            {"name": "Mashup — artists randomly cover each other", "value": "mashup"},
        ],
    ).execute()

    # Step 4: Get artist name (cover only)
    artist: str | None = None
    if mode == "cover":
        raw: str = inquirer.text(  # pyright: ignore[reportPrivateImportUsage]
            message="Cover artist:",
            validate=lambda x: len(x.strip()) > 0,
            invalid_message="Artist name cannot be empty.",
        ).execute()
        artist = raw.strip()

    # Step 5: Fetch tracks and build jobs
    click.echo(f"\nFetching tracks from {selected.name}...")
    result = get_playlist_tracks(
        config.spotify_client_id, config.spotify_client_secret, selected.id
    )
    click.echo(f"Found {len(result.tracks)} tracks")

    output_path = _build_output_path(output, selected.name, mode, artist)
    if mode == "cover":
        assert artist is not None
        jobs = build_cover_jobs(result.tracks, artist, output_path)
        m3u_name = "covers"
    else:
        jobs = build_mashup_jobs(result.tracks, output_path)
        m3u_name = "mashup"

    # Step 6: Check credits and confirm
    client = SonautoClient(config.sonauto_api_key)
    bal = client.get_balance()
    needed = len(jobs) * CREDITS_PER_SONG
    click.echo(f"Credits: {bal} available, {needed} needed")
    if bal < needed:
        click.echo(f"Warning: insufficient credits ({bal} < {needed})", err=True)

    click.echo(f"Output: {output_path}")
    if not click.confirm("\nStart generation?", default=True):
        click.echo("Cancelled.")
        return

    # Step 7: Execute
    output_path.mkdir(parents=True, exist_ok=True)
    results = run_jobs(jobs, client, output_path, concurrency)
    playlist_file = write_m3u(results, output_path, m3u_name)
    successes = sum(1 for r in results if r.success)
    click.echo(f"\nDone. {successes}/{len(results)} songs generated.")
    if playlist_file:
        click.echo(f"Playlist: {playlist_file}")
