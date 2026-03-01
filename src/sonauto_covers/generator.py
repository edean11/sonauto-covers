import random
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

import requests

from .sonauto import SonautoClient
from .spotify import Track

_MAX_RETRIES = 2
_BACKOFF_DELAYS = [10, 30]


@dataclass
class CoverJob:
    track: Track
    cover_artist: str
    prompt: str
    output_filename: str


@dataclass
class JobResult:
    job: CoverJob
    success: bool
    error: str | None = None


def sanitize_filename(name: str) -> str:
    return re.sub(r'[\\/*?:"<>|]', "_", name).strip(". ")


def build_cover_jobs(
    tracks: list[Track], artist: str, output_dir: Path
) -> list[CoverJob]:
    jobs: list[CoverJob] = []
    for track in tracks:
        original = ", ".join(track.artists)
        prompt = (
            f"A full-length cover of '{track.name}' originally by {original}, "
            f"performed in the distinctive style and voice of {artist}"
        )
        filename = sanitize_filename(f"{artist} - {track.name}.mp3")
        jobs.append(
            CoverJob(
                track=track,
                cover_artist=artist,
                prompt=prompt,
                output_filename=filename,
            )
        )
    return jobs


def build_mashup_jobs(tracks: list[Track], output_dir: Path) -> list[CoverJob]:
    n = len(tracks)
    if n < 2:
        raise ValueError("Need at least 2 tracks for mashup")

    perm: list[int] | None = None
    indices = list(range(n))
    for _ in range(20):
        candidate = indices[:]
        random.shuffle(candidate)
        if all(candidate[i] != i for i in range(n)):
            perm = candidate
            break

    if perm is None:
        perm = [(i + 1) % n for i in range(n)]

    jobs: list[CoverJob] = []
    for i, track in enumerate(tracks):
        cover_artist = tracks[perm[i]].artists[0]
        original = ", ".join(track.artists)
        prompt = (
            f"A full-length cover of '{track.name}' originally by {original}, "
            f"performed in the distinctive style and voice of {cover_artist}"
        )
        filename = sanitize_filename(f"{cover_artist} - {track.name}.mp3")
        jobs.append(
            CoverJob(
                track=track,
                cover_artist=cover_artist,
                prompt=prompt,
                output_filename=filename,
            )
        )
    return jobs


def _is_retryable(exc: Exception) -> bool:
    if isinstance(exc, (TimeoutError, requests.ConnectionError)):
        return True
    if isinstance(exc, requests.HTTPError) and exc.response is not None:
        return exc.response.status_code >= 500
    return False


def _execute_job(
    job: CoverJob, client: SonautoClient, output_dir: Path, label: str = ""
) -> JobResult:
    for attempt in range(_MAX_RETRIES + 1):
        try:
            task_id = client.generate(job.prompt)
            status = client.wait_for_completion(task_id)
            if status != "SUCCESS":
                return JobResult(
                    job=job,
                    success=False,
                    error=f"Task ended with status: {status}",
                )
            url = client.get_result(task_id)
            dest = output_dir / job.output_filename
            client.download(url, dest)
            return JobResult(job=job, success=True)
        except Exception as e:
            if attempt < _MAX_RETRIES and _is_retryable(e):
                delay = _BACKOFF_DELAYS[attempt]
                print(
                    f"{label}Retry {attempt + 1}/{_MAX_RETRIES}: "
                    f"{job.output_filename} ({e})... waiting {delay}s"
                )
                time.sleep(delay)
                continue
            return JobResult(job=job, success=False, error=str(e))
    # Unreachable, but satisfies the type checker
    return JobResult(job=job, success=False, error="max retries exceeded")


def run_jobs(
    jobs: list[CoverJob],
    client: SonautoClient,
    output_dir: Path,
    max_workers: int,
) -> list[JobResult]:
    total = len(jobs)
    results: list[JobResult] = []

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_job = {
            executor.submit(_execute_job, job, client, output_dir, f"[?/{total}] "): job
            for job in jobs
        }
        n = 0
        for future in as_completed(future_to_job):
            n += 1
            result = future.result()
            results.append(result)
            if result.success:
                print(f"[{n}/{total}] OK: {result.job.output_filename}")
            else:
                print(
                    f"[{n}/{total}] FAIL: {result.job.output_filename}: {result.error}"
                )

    return results
