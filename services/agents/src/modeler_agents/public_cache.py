"""One platform-wide cache of the public sources' answers (plan 2026-11-28 §4.3 B3, phase 3 slice 2; decision D4: a
shared public cache with rate limiting; R8: each source's rate limit kept, repeated questions answered from the cache).

PubChem, openFDA, ChEMBL, Europe PMC and the web search were asked again on every run, the same question for the same
drug. `CachedTransport` sits under the sources' HTTP clients (each takes a `transport`) and answers a request it has
already answered, while the answer is younger than its source's time to live; a request it has not, it sends, at most
as often as the source allows, and keeps what came back.

Rules:
- **Public data only.** The answers are the public services' own; no client file and nothing read from one is ever sent
  to them or kept here. They are shared by every company of the platform (D4).
- **No question kept in plain text.** An entry is found by the sha256 of the request (method, address with its
  parameters, body); the request itself is not stored, so a query naming a client's compound code is not written down.
  A secret header (the web search's key) is never part of the key or the entry.
- **Only what can be kept.** A 200 answer, and a 404 ("no entry for this name") without its body; a refusal, a rate
  limit (429) or a server error is never kept, and the next request asks again.
- **Rate limits across processes.** Each source's requests are spaced by its minimum interval, under a file lock, so two
  processes do not exceed it together.
- **Clearing it.** Delete the folder (`<read root>/_platform/public_cache`); the next requests ask the services again.

    <root>/<source>/<sha[:2]>/<sha>.json.gz      {"status", "content_type", "content" (base64), "fetched_at"}
    <root>/<source>.rate                         the time of the source's last request sent
"""

from __future__ import annotations

import base64
import gzip
import hashlib
import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx

from pbpk_domain.atomic_io import atomic_write_bytes, file_lock


@dataclass(frozen=True)
class SourcePolicy:
    """How long a source's answers are kept, and how often it may be asked."""

    ttl: timedelta                       # a 200 answer
    min_interval_s: float                # between two requests sent
    ttl_by_path: tuple[tuple[str, timedelta], ...] = ()   # (a path fragment, its time to live) where it differs
    basis: str = ""                      # where the rate limit comes from


DAY = timedelta(days=1)
NOT_FOUND_TTL = DAY                      # a name a source does not know: asked again after a day
POLICIES: dict[str, SourcePolicy] = {
    # PUG REST usage policy: no more than 5 requests a second (and 400 a minute)
    "pubchem": SourcePolicy(ttl=30 * DAY, min_interval_s=0.2, basis="PubChem PUG REST: 5 requests/s, 400/min"),
    # openFDA without a key: 240 requests a minute and 1,000 a day per address; labels change: a week
    "openfda": SourcePolicy(ttl=7 * DAY, min_interval_s=0.25, basis="openFDA without a key: 240 requests/min"),
    # ChEMBL and Europe PMC publish no fixed limit: a polite pace (UNVERIFIED)
    "chembl": SourcePolicy(ttl=30 * DAY, min_interval_s=0.2, basis="no published limit: a polite pace"),
    "europe_pmc": SourcePolicy(ttl=30 * DAY, min_interval_s=0.2, ttl_by_path=(("/search", DAY),),
                               basis="no published limit: a polite pace; a search's results change: a day"),
    "web_search": SourcePolicy(ttl=DAY, min_interval_s=1.0, basis="no published limit: a polite pace"),
}
SECRET_HEADERS = ("authorization", "x-api-key", "api-key", "cookie")


class CachedTransport(httpx.BaseTransport):
    """The transport of one public source's client: answers from the cache, sends the rest (see the module)."""

    def __init__(self, source: str, root: Path, *, send: Callable[[httpx.Request], httpx.Response] | None = None,
                 now: Callable[[], datetime] | None = None, sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.time) -> None:
        if source not in POLICIES:
            raise ValueError(f"no policy for the public source {source!r}")
        self.source, self.root, self.policy = source, Path(root), POLICIES[source]
        self._send = send or _sent
        self._now = now or (lambda: datetime.now(UTC))
        self._sleep, self._clock = sleep, clock

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        key = request_key(request)
        path = self.root / self.source / key[:2] / f"{key}.json.gz"
        kept = self._kept(path, request)
        if kept is not None:
            return kept
        self._wait_turn()
        response = self._send(request)
        content = response.read()
        if response.status_code in (200, 404):
            entry = {"status": response.status_code, "content_type": response.headers.get("content-type", ""),
                     "content": base64.b64encode(content if response.status_code == 200 else b"").decode(),
                     "fetched_at": self._now().isoformat(timespec="seconds")}
            atomic_write_bytes(path, gzip.compress(json.dumps(entry).encode()))
        return httpx.Response(response.status_code, headers=_safe_headers(response.headers.get("content-type", "")),
                              content=content, request=request)

    def _kept(self, path: Path, request: httpx.Request) -> httpx.Response | None:
        if not path.is_file():
            return None
        try:
            entry = json.loads(gzip.decompress(path.read_bytes()))
            fetched = datetime.fromisoformat(entry["fetched_at"])
        except (OSError, ValueError, KeyError):
            return None                                  # an entry that cannot be read is asked again
        ttl = NOT_FOUND_TTL if entry["status"] == 404 else self._ttl(str(request.url))
        if self._now() - fetched > ttl:
            return None
        return httpx.Response(entry["status"], headers=_safe_headers(entry.get("content_type", "")),
                              content=base64.b64decode(entry.get("content", "")), request=request)

    def _ttl(self, url: str) -> timedelta:
        path = httpx.URL(url).path
        return next((ttl for fragment, ttl in self.policy.ttl_by_path if fragment in path), self.policy.ttl)

    def _wait_turn(self) -> None:
        """Space this source's requests by its minimum interval, across threads and processes."""
        stamp = self.root / f"{self.source}.rate"
        with file_lock(stamp):
            try:
                last = float(stamp.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                last = 0.0
            wait = last + self.policy.min_interval_s - self._clock()
            if wait > 0:
                self._sleep(wait)
            atomic_write_bytes(stamp, str(self._clock()).encode())


def request_key(request: httpx.Request) -> str:
    """The sha256 of a request as a public source answers it: its method, its address with its parameters and its body;
    never a secret header."""
    body = request.content if isinstance(request.content, bytes) else b""
    return hashlib.sha256(json.dumps([request.method, str(request.url), hashlib.sha256(body).hexdigest()]).encode()
                          ).hexdigest()


def _safe_headers(content_type: str) -> dict[str, str]:
    # the body is kept decoded: an encoding header would have the client decode it twice
    return {"content-type": content_type} if content_type else {}


def _sent(request: httpx.Request) -> httpx.Response:
    """A request sent as the sources sent it before (the environment's proxy settings kept)."""
    with httpx.Client(timeout=request.extensions.get("timeout", {}).get("read") or 30.0) as client:
        return client.send(request)


def transports(root: Path) -> dict[str, CachedTransport]:
    """Each public source's cached transport under `root` (`<read root>/_platform/public_cache`)."""
    return {source: CachedTransport(source, root) for source in POLICIES}


__all__ = ["NOT_FOUND_TTL", "POLICIES", "CachedTransport", "SourcePolicy", "request_key", "transports"]
