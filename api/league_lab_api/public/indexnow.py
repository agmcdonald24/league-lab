"""SEO-1: the IndexNow client — tell participating search engines which canonical URLs were added, changed or removed.

Protocol (https://www.indexnow.org/documentation, checked 2026-12-18): ``POST https://api.indexnow.org/indexnow`` with
``Content-Type: application/json; charset=utf-8`` and ``{"host", "key", "keyLocation", "urlList"}``; at most 10,000
URLs a request, all of the key's host; the key (8–128 of ``[a-zA-Z0-9-]``) is served as a text file at
``keyLocation`` (``public/routes.py``: ``/<key>.txt``). Answers: 200 ok, 202 accepted (key validation pending), 400 bad
request, 403 key not valid, 422 URLs not of the host, 429 too many requests. Participants share submissions with one
another (Bing, Yandex, Naver, Seznam, ...); Google does not take part — it reads the sitemap.

``submit`` is pure apart from the injected ``post``: it filters (https, the canonical host only), deduplicates,
batches, retries what is worth retrying (429, 5xx, a network error: 3 attempts, exponential backoff through the
injected ``sleep``) and never what is not (400, 403, 422 and any other 4xx), and returns what happened. It never
raises: a failed submission is recorded by the caller and the nightly goes on.
"""

from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from urllib.parse import urlparse

from . import config

log = logging.getLogger("league_lab_api.public.indexnow")

ENDPOINT = "https://api.indexnow.org/indexnow"
MAX_URLS = 10_000
ATTEMPTS = 3
BACKOFF_S = 2.0                     # 2 s, then 4 s
TIMEOUT_S = 30.0
USER_AGENT = "isaf-indexnow/1.0 (+https://isuckatfantasy.io/)"
OK = (200, 202)

# post(url, body, headers, timeout) -> (http status, response text); raises OSError / URLError on a network failure
Post = Callable[[str, bytes, dict[str, str], float], tuple[int, str]]


@dataclass
class Attempt:
    batch: int                      # 0-based batch index
    attempt: int                    # 1-based
    url_count: int
    status: int | None              # None: no answer (network error)
    excerpt: str


@dataclass
class Result:
    mode: str
    submitted: int = 0              # URLs in batches that were answered 200/202
    accepted: bool = False          # every batch answered 200/202
    dropped: int = 0                # not https or not the canonical host
    duplicates: int = 0
    batches: int = 0
    attempts: list[Attempt] = field(default_factory=list)
    urls: list[str] = field(default_factory=list)     # what was (or, dry, would be) sent
    deferred: str = ""              # the preflight's reason when nothing was sent

    @property
    def status(self) -> str:
        """off | dry | deferred | nothing | ok | partial | failed — the word publish.runs.indexnow_status records."""
        if self.mode in ("off", "dry"):
            return self.mode
        if self.deferred:
            return "deferred"
        if not self.urls:
            return "nothing"
        if self.accepted:
            return "ok"
        return "partial" if self.submitted else "failed"

    def as_dict(self) -> dict:
        return {"mode": self.mode, "status": self.status, "deferred": self.deferred, "submitted": self.submitted, "dropped": self.dropped,
                "duplicates": self.duplicates, "batches": self.batches, "urls": len(self.urls),
                "attempts": [a.__dict__ for a in self.attempts]}


def urllib_post(url: str, body: bytes, headers: dict[str, str], timeout: float) -> tuple[int, str]:
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 - a fixed https endpoint
            return resp.status, resp.read(2000).decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:            # 4xx/5xx are answers, not network errors
        try:
            text = exc.read(2000).decode("utf-8", "replace")
        except Exception:  # noqa: BLE001
            text = ""
        return exc.code, text or str(exc.reason)


# get(url, timeout) -> (http status, body text); raises on a network failure
Get = Callable[[str, float], tuple[int, str]]


def urllib_get(url: str, timeout: float) -> tuple[int, str]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 - our own origin
            return resp.status, resp.read(4000).decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, ""


def preflight(key: str, key_location: str, live_urls: list[str], *, get: Get | None = None,
              sample: int = 3) -> tuple[bool, str]:
    """Is the site ready for engines to come and look? The key file must answer the key (else IndexNow answers 403 and
    the key may be marked invalid), and a few of the live URLs about to be submitted must answer 200 (the nightly
    renders pages from the repository's code, which can be ahead of what the server runs: a page submitted before its
    deploy is a 404 to the engine). False defers the submission to the next run; never raises."""
    get = get or urllib_get
    try:
        st, body = get(key_location, TIMEOUT_S)
    except Exception as exc:  # noqa: BLE001
        return False, f"key file {key_location}: {type(exc).__name__}"
    if st != 200 or body.strip() != key:
        return False, f"key file {key_location} answered {st}" + ("" if st != 200 else " without the key")
    picks = live_urls if len(live_urls) <= sample else [live_urls[round(i * (len(live_urls) - 1) / (sample - 1))]
                                                         for i in range(sample)]
    for u in dict.fromkeys(picks):
        try:
            st, _ = get(u, TIMEOUT_S)
        except Exception as exc:  # noqa: BLE001
            return False, f"{u}: {type(exc).__name__}"
        if st != 200:
            return False, f"{u} answered {st} (not deployed yet?)"
    return True, "ok"


def clean(urls: Iterable[str], host: str) -> tuple[list[str], int, int]:
    """(kept URLs in first-seen order, dropped, duplicates): https URLs of ``host`` only, each once."""
    kept: list[str] = []
    seen: set[str] = set()
    dropped = dups = 0
    want = host.lower()
    for u in urls:
        u = (u or "").strip()
        try:
            p = urlparse(u)
        except ValueError:
            dropped += 1
            continue
        if p.scheme != "https" or (p.hostname or "").lower() != want or p.username or p.password:
            dropped += 1
            continue
        if u in seen:
            dups += 1
            continue
        seen.add(u)
        kept.append(u)
    return kept, dropped, dups


def retryable(status: int | None) -> bool:
    return status is None or status == 429 or status >= 500


def submit(urls: Iterable[str], *, mode: str | None = None, host: str | None = None, key: str | None = None,
           key_location: str | None = None, post: Post | None = None, sleep: Callable[[float], None] = time.sleep,
           endpoint: str = ENDPOINT, attempts: int = ATTEMPTS, backoff: float = BACKOFF_S,
           max_urls: int = MAX_URLS, check: Callable[[list[str]], tuple[bool, str]] | None = None) -> Result:
    """Send ``urls`` to IndexNow. ``mode``: ``off`` nothing, ``dry`` log only, ``on`` send (default: the environment).
    ``check(urls)`` (``on`` only, before anything is sent): ``(False, reason)`` defers the whole submission."""
    mode = (mode or config.indexnow_mode()).lower()
    if mode not in ("off", "dry", "on"):
        mode = "off"
    host = (host or config.canonical_host()).lower()
    key = key or config.indexnow_key()
    key_location = key_location or config.url(f"/{key}.txt")
    res = Result(mode=mode)
    if mode == "off":
        return res
    res.urls, res.dropped, res.duplicates = clean(urls, host)
    if res.dropped:
        log.warning("indexnow: %d URL(s) dropped (not https://%s)", res.dropped, host)
    batches = [res.urls[i:i + max_urls] for i in range(0, len(res.urls), max_urls)]
    res.batches = len(batches)
    if mode == "dry":
        for i, b in enumerate(batches):
            log.info("indexnow (dry): batch %d would send %d URL(s) for %s, e.g. %s", i, len(b), host, b[:3])
        return res
    if not batches:
        return res
    if check is not None:
        try:
            ready, why = check(res.urls)
        except Exception as exc:  # noqa: BLE001
            ready, why = False, f"preflight: {type(exc).__name__}"
        if not ready:
            res.deferred = why or "preflight failed"
            log.warning("indexnow: nothing sent - %s", res.deferred)
            return res
    post = post or urllib_post
    headers = {"Content-Type": "application/json; charset=utf-8", "User-Agent": USER_AGENT}
    all_ok = True
    for i, batch in enumerate(batches):
        body = json.dumps({"host": host, "key": key, "keyLocation": key_location, "urlList": batch}).encode("utf-8")
        ok = False
        for n in range(1, attempts + 1):
            try:
                status, text = post(endpoint, body, headers, TIMEOUT_S)
            except Exception as exc:  # noqa: BLE001 - a network failure is an outcome, never an exception out of here
                status, text = None, f"{type(exc).__name__}: {exc}"
            res.attempts.append(Attempt(batch=i, attempt=n, url_count=len(batch), status=status,
                                        excerpt=(text or "")[:500]))
            if status in OK:
                ok = True
                break
            log.warning("indexnow: batch %d attempt %d answered %s: %s", i, n, status, (text or "")[:200])
            if not retryable(status) or n == attempts:
                break
            sleep(backoff * (2 ** (n - 1)))
        if ok:
            res.submitted += len(batch)
        else:
            all_ok = False
    res.accepted = all_ok
    return res
