from pathlib import Path

import click

from .config import CREDITS_PER_SONG, load_config
from .generator import (
    CoverJob,
    JobResult,
    build_artist_cover_jobs,
    build_cover_jobs,
    build_mashup_jobs,
    run_jobs,
    sanitize_filename,
)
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
    elif mode == "artist-cover":
        subfolder = f"artist_cover_{ts}"
    else:
        subfolder = f"mashup_{ts}"
    return Path(base) / folder / subfolder


def _run_with_retries(
    jobs: list[CoverJob],
    client: SonautoClient,
    output_path: Path,
    concurrency: int,
    m3u_name: str,
) -> list[JobResult]:
    results = run_jobs(jobs, client, output_path, concurrency)

    while True:
        failed = [r for r in results if not r.success]
        if not failed:
            break

        click.echo(f"\n{len(failed)} failed track(s):")
        for r in failed:
            click.echo(f"  - {r.job.output_filename}: {r.error}")

        if not click.confirm(f"\nRetry {len(failed)} failed track(s)?", default=True):
            break

        retry_jobs = [r.job for r in failed]
        retry_results = run_jobs(retry_jobs, client, output_path, concurrency)

        result_map = {r.job.output_filename: r for r in results}
        for r in retry_results:
            result_map[r.job.output_filename] = r
        results = list(result_map.values())

    # Sort results back to original playlist order
    job_order = {j.output_filename: i for i, j in enumerate(jobs)}
    results.sort(key=lambda r: job_order.get(r.job.output_filename, 0))

    write_m3u(results, output_path, m3u_name)
    return results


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
    results = _run_with_retries(jobs, client, output_path, concurrency, "covers")
    successes = sum(1 for r in results if r.success)
    click.echo(f"Done. {successes}/{len(results)} songs generated.")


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
    results = _run_with_retries(jobs, client, output_path, concurrency, "mashup")
    successes = sum(1 for r in results if r.success)
    click.echo(f"Done. {successes}/{len(results)} songs generated.")


@main.command(name="artist-cover")
@click.argument("playlist_url")
@click.argument("artists", nargs=-1, required=True)
@click.option("-o", "--output", default="output", help="Output directory")
@click.option("-c", "--concurrency", default=3, help="Max concurrent generations")
@click.option("--dry-run", is_flag=True, help="Show prompts without calling API")
def artist_cover(
    playlist_url: str,
    artists: tuple[str, ...],
    output: str,
    concurrency: int,
    dry_run: bool,
) -> None:
    """Randomly assign artists to cover each song in a playlist.

    Pass a Spotify playlist URL followed by one or more artist names.

    Example: sonauto-covers artist-cover <URL> "Wilco" "The Smiths" "The Shins"
    """
    config = load_config()
    result = get_playlist_tracks(
        config.spotify_client_id, config.spotify_client_secret, playlist_url
    )
    click.echo(f"Found {len(result.tracks)} tracks in {result.name}")
    output_path = _build_output_path(output, result.name, "artist-cover", None)
    jobs = build_artist_cover_jobs(result.tracks, list(artists), output_path)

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
    results = _run_with_retries(jobs, client, output_path, concurrency, "artist_covers")
    successes = sum(1 for r in results if r.success)
    click.echo(f"Done. {successes}/{len(results)} songs generated.")


@main.command()
@click.argument("song")
@click.argument("original_artist")
@click.argument("cover_artist")
@click.option("-o", "--output", default=".", help="Output directory")
@click.option("--dry-run", is_flag=True, help="Show prompt without calling API")
@click.option("--instrumental", is_flag=True, help="Treat as instrumental track")
def one(
    song: str,
    original_artist: str,
    cover_artist: str,
    output: str,
    dry_run: bool,
    instrumental: bool,
) -> None:
    """Generate a single cover song (no Spotify needed)."""
    from .spotify import Track

    track = Track(
        name=song, artists=[original_artist], album="", is_instrumental=instrumental
    )
    output_path = Path(output)
    jobs = build_cover_jobs([track], cover_artist, output_path)
    job = jobs[0]

    if dry_run:
        click.echo(f"  {job.output_filename}: {job.prompt}")
        return

    config = load_config()
    client = SonautoClient(config.sonauto_api_key)
    balance = client.get_balance()
    click.echo(f"Credits: {balance} available, {CREDITS_PER_SONG} needed")

    output_path.mkdir(parents=True, exist_ok=True)
    results = _run_with_retries(jobs, client, output_path, 1, "covers")
    if results[0].success:
        click.echo(f"Done: {output_path / job.output_filename}")
    else:
        click.echo(f"Failed: {results[0].error}", err=True)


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
    selected = inquirer.fuzzy(  # pyright: ignore[reportPrivateImportUsage]
        message="Select a playlist:",
        choices=playlist_choices,
    ).execute()

    # Step 3: Select mode
    mode = inquirer.select(  # pyright: ignore[reportPrivateImportUsage]
        message="Mode:",
        choices=[
            {"name": "Cover        — one artist covers every song", "value": "cover"},
            {
                "name": "Artist Cover — external artists randomly cover every song",
                "value": "artist-cover",
            },
            {
                "name": "Mashup       — artists randomly cover each other",
                "value": "mashup",
            },
        ],
    ).execute()

    # Step 4: Get artist name(s)
    artist: str | None = None
    artist_list: list[str] = []
    if mode == "cover":
        raw: str = inquirer.text(  # pyright: ignore[reportPrivateImportUsage]
            message="Cover artist:",
            validate=lambda x: len(x.strip()) > 0,
            invalid_message="Artist name cannot be empty.",
        ).execute()
        artist = raw.strip()
    elif mode == "artist-cover":
        raw_artists: str = inquirer.text(  # pyright: ignore[reportPrivateImportUsage]
            message="Artists (comma-separated):",
            validate=lambda x: len(x.strip()) > 0,
            invalid_message="Enter at least one artist.",
        ).execute()
        artist_list = [a.strip() for a in raw_artists.split(",") if a.strip()]
        if not artist_list:
            click.echo("No artists provided. Cancelled.")
            return

    # Step 5: Fetch tracks
    click.echo(f"\nFetching tracks from {selected.name}...")
    result = get_playlist_tracks(
        config.spotify_client_id, config.spotify_client_secret, selected.id
    )
    click.echo(f"Found {len(result.tracks)} tracks")

    # Step 6: Track inclusion checkbox
    track_choices = [
        {
            "name": f"{t.name} — {', '.join(t.artists)}",
            "value": i,
            "enabled": True,
        }
        for i, t in enumerate(result.tracks)
    ]
    included_indices: list[int] = inquirer.checkbox(  # pyright: ignore[reportPrivateImportUsage]
        message="Select tracks to include:",
        choices=track_choices,
    ).execute()

    if not included_indices:
        click.echo("No tracks selected. Cancelled.")
        return

    included_tracks = [result.tracks[i] for i in included_indices]

    # Step 7: Instrumental toggle checkbox
    instrumental_choices = [
        {
            "name": f"{t.name} — {', '.join(t.artists)}",
            "value": i,
            "enabled": t.is_instrumental,
        }
        for i, t in enumerate(included_tracks)
    ]
    instrumental_indices: list[int] = inquirer.checkbox(  # pyright: ignore[reportPrivateImportUsage]
        message="Toggle instrumental tracks:",
        choices=instrumental_choices,
    ).execute()

    instrumental_set = set(instrumental_indices)
    for i, track in enumerate(included_tracks):
        track.is_instrumental = i in instrumental_set

    # Step 8: Build jobs
    if mode == "mashup" and len(included_tracks) < 2:
        click.echo("Need at least 2 tracks for mashup mode.", err=True)
        return

    output_path = _build_output_path(output, selected.name, mode, artist)
    if mode == "cover":
        assert artist is not None
        jobs = build_cover_jobs(included_tracks, artist, output_path)
        m3u_name = "covers"
    elif mode == "artist-cover":
        jobs = build_artist_cover_jobs(included_tracks, artist_list, output_path)
        m3u_name = "artist_covers"
    else:
        jobs = build_mashup_jobs(included_tracks, output_path)
        m3u_name = "mashup"

    # Step 9: Check credits and confirm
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

    # Step 10: Execute
    output_path.mkdir(parents=True, exist_ok=True)
    results = _run_with_retries(jobs, client, output_path, concurrency, m3u_name)
    successes = sum(1 for r in results if r.success)
    click.echo(f"\nDone. {successes}/{len(results)} songs generated.")
