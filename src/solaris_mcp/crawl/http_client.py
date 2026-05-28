from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential


@dataclass(frozen=True)
class FetchResult:
    url: str
    status_code: int
    text: str
    etag: str | None
    last_modified: str | None
    content_hash: str


def _hash_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@retry(stop=stop_after_attempt(5), wait=wait_exponential(multiplier=0.5, min=0.5, max=8))
def fetch_text(url: str, *, user_agent: str, timeout_s: float = 30.0) -> FetchResult:
    headers = {"User-Agent": user_agent, "Accept": "text/html,*/*"}
    with httpx.Client(timeout=timeout_s, follow_redirects=True, headers=headers) as client:
        resp = client.get(url)
        text = resp.text if resp.text is not None else ""
        # Be polite even in small runs; larger phases should move to an async crawler.
        time.sleep(0.6)
        return FetchResult(
            url=str(resp.url),
            status_code=resp.status_code,
            text=text,
            etag=resp.headers.get("etag"),
            last_modified=resp.headers.get("last-modified"),
            content_hash=_hash_text(text),
        )

