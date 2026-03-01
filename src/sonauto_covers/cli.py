import click

from .config import CREDITS_PER_SONG, load_config
from .sonauto import SonautoClient


@click.group()
def main():
    """Generate AI cover songs from Spotify playlists via Sonauto."""


@main.command()
@click.argument("playlist_url")
@click.argument("artist")
@click.option("-o", "--output", default="output", help="Output directory")
@click.option("-c", "--concurrency", default=3, help="Max concurrent generations")
@click.option("--dry-run", is_flag=True, help="Show prompts without calling API")
def cover(playlist_url, artist, output, concurrency, dry_run):
    """One artist covers every song in a playlist."""
    raise NotImplementedError


@main.command()
@click.argument("playlist_url")
@click.option("-o", "--output", default="output", help="Output directory")
@click.option("-c", "--concurrency", default=3, help="Max concurrent generations")
@click.option("--dry-run", is_flag=True, help="Show prompts without calling API")
def mashup(playlist_url, output, concurrency, dry_run):
    """Artists randomly cover each other's songs (no self-covers)."""
    raise NotImplementedError


@main.command()
def balance():
    """Check Sonauto credit balance."""
    config = load_config()
    client = SonautoClient(config.sonauto_api_key)
    credits = client.get_balance()
    click.echo(f"Credits: {credits} ({credits // CREDITS_PER_SONG} songs)")
