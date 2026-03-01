from pathlib import Path

from .generator import JobResult

SONG_DURATION = 95  # Sonauto v2 generates 1:35 songs = 95 seconds


def write_m3u(
    results: list[JobResult], output_dir: Path, playlist_name: str
) -> Path | None:
    successful = [r for r in results if r.success]
    if not successful:
        print("No successful generations -- skipping playlist.")
        return None

    m3u_path = output_dir / f"{playlist_name}.m3u"
    lines = ["#EXTM3U"]
    for r in successful:
        lines.append(
            f"#EXTINF:{SONG_DURATION},{r.job.cover_artist} - {r.job.track.name}"
        )
        lines.append(r.job.output_filename)

    m3u_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return m3u_path
