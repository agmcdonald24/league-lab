"""SEO-1: which crawlers fetch the public pages — counts per crawler family since this process started, from the
User-Agent alone (no address, no cookie, nothing per visitor). Shown on ``GET /api/public/status``.

The User-Agent can be spoofed; these counts say what asked, not who it was. Verification (reverse DNS, published IP
ranges) is the search engines' own tools' job (docs/SEO.md § Monitoring).
"""

from __future__ import annotations

import threading
import time

# token → (family, purpose). Purpose: search (an index), user (fetched for one person's question), training.
TOKENS: tuple[tuple[str, str, str], ...] = (
    ("googlebot", "Googlebot", "search"), ("google-inspectiontool", "Googlebot", "search"),
    ("bingbot", "Bingbot", "search"), ("oai-searchbot", "OAI-SearchBot", "search"),
    ("chatgpt-user", "ChatGPT-User", "user"), ("gptbot", "GPTBot", "training"),
    ("perplexitybot", "PerplexityBot", "search"), ("perplexity-user", "Perplexity-User", "user"),
    ("claude-searchbot", "Claude-SearchBot", "search"), ("claude-user", "Claude-User", "user"),
    ("claudebot", "ClaudeBot", "training"), ("applebot", "Applebot", "search"),
    ("duckduckbot", "DuckDuckBot", "search"), ("duckassistbot", "DuckAssistBot", "user"),
    ("yandex", "YandexBot", "search"), ("ccbot", "CCBot", "training"), ("bytespider", "Bytespider", "training"),
    ("meta-externalagent", "meta-externalagent", "training"), ("amazonbot", "Amazonbot", "search"),
)

_lock = threading.Lock()
_counts: dict[str, int] = {}
_last: dict[str, float] = {}
_started = time.time()


def family(user_agent: str | None) -> str | None:
    ua = (user_agent or "").lower()
    if not ua:
        return None
    for token, fam, _ in TOKENS:
        if token in ua:
            return fam
    return None


def note(user_agent: str | None) -> None:
    fam = family(user_agent)
    if fam is None:
        return
    with _lock:
        _counts[fam] = _counts.get(fam, 0) + 1
        _last[fam] = time.time()


def snapshot() -> dict:
    with _lock:
        return {"since": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(_started)),
                "requests": dict(sorted(_counts.items())),
                "last_seen": {k: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(v)) for k, v in sorted(_last.items())}}


def reset() -> None:
    with _lock:
        _counts.clear()
        _last.clear()
