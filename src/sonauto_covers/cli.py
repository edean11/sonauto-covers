from pathlib import Path

import click

from .config import CREDITS_PER_SONG, load_config
from .generator import build_cover_jobs, build_mashup_jobs, run_jobs
from .playlist import write_m3u
from .sonauto import SonautoClient
from .spotify import get_playlist_tracks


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
    tracks = get_playlist_tracks(
        config.spotify_client_id, config.spotify_client_secret, playlist_url
    )
    click.echo(f"Found {len(tracks)} tracks")
    output_path = Path(output)
    jobs = build_cover_jobs(tracks, artist, output_path)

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
    playlist_path = write_m3u(results, output_path, "covers")
    successes = sum(1 for r in results if r.success)
    click.echo(f"Done. {successes}/{len(results)} songs generated.")
    if playlist_path:
        click.echo(f"Playlist: {playlist_path}")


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
    tracks = get_playlist_tracks(
        config.spotify_client_id, config.spotify_client_secret, playlist_url
    )
    click.echo(f"Found {len(tracks)} tracks")
    output_path = Path(output)
    jobs = build_mashup_jobs(tracks, output_path)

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
    playlist_path = write_m3u(results, output_path, "mashup")
    successes = sum(1 for r in results if r.success)
    click.echo(f"Done. {successes}/{len(results)} songs generated.")
    if playlist_path:
        click.echo(f"Playlist: {playlist_path}")


@main.command()
def balance() -> None:
    """Check Sonauto credit balance."""
    config = load_config()
    client = SonautoClient(config.sonauto_api_key)
    credits = client.get_balance()
    click.echo(f"Credits: {credits} ({credits // CREDITS_PER_SONG} songs)")
