import time
from pathlib import Path

import requests

from .config import POLL_INTERVAL, SONAUTO_BASE_URL


class SonautoClient:
    def __init__(self, api_key: str) -> None:
        self.base_url = SONAUTO_BASE_URL
        self.session = requests.Session()
        self.session.headers["Authorization"] = f"Bearer {api_key}"

    def generate(
        self,
        prompt: str,
        *,
        tags: list[str] | None = None,
        instrumental: bool = False,
    ) -> str:
        # Leave prompt_strength/style_scale at server defaults; the API allows
        # at most one of the two above 1.0, and style adherence (the default
        # winner) is what makes output follow the tags. Tags — not prompt
        # text — are the reliable style channel, and artist names are valid
        # tags, so covers pass tags=[cover_artist].
        payload: dict[str, object] = {
            "prompt": prompt,
            "output_format": "mp3",
        }
        if tags:
            payload["tags"] = tags
        if instrumental:
            payload["instrumental"] = True
        resp = self.session.post(
            f"{self.base_url}/generations/v3",
            json=payload,
        )
        if not resp.ok:
            raise requests.HTTPError(
                f"{resp.status_code} {resp.reason}: {resp.text}", response=resp
            )
        return str(resp.json()["task_id"])

    def poll_status(self, task_id: str) -> str:
        resp = self.session.get(f"{self.base_url}/generations/status/{task_id}")
        resp.raise_for_status()
        data = resp.json()
        # API returns a bare string (e.g. "PROMPT") or a dict with "status" key
        if isinstance(data, str):
            return data
        return str(data["status"])

    def wait_for_completion(self, task_id: str, timeout: int = 300) -> str:
        deadline = time.monotonic() + timeout
        while True:
            status = self.poll_status(task_id)
            if status in ("SUCCESS", "FAILURE"):
                return status
            if time.monotonic() >= deadline:
                raise TimeoutError(f"Task {task_id} timed out after {timeout}s")
            time.sleep(POLL_INTERVAL)

    def get_result(self, task_id: str) -> str:
        resp = self.session.get(f"{self.base_url}/generations/{task_id}")
        resp.raise_for_status()
        return str(resp.json()["song_paths"][0])

    def download(self, url: str, dest: Path) -> None:
        dest.parent.mkdir(parents=True, exist_ok=True)
        # Use a plain request for CDN downloads (no auth header)
        resp = requests.get(url, stream=True)
        resp.raise_for_status()
        with dest.open("wb") as f:
            for chunk in resp.iter_content(chunk_size=8192):
                f.write(chunk)

    def get_balance(self) -> int:
        resp = self.session.get(f"{self.base_url}/credits/balance")
        resp.raise_for_status()
        return int(resp.json()["num_credits"])
