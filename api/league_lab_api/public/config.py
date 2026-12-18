"""SEO-1: every switch of the public discovery layer, read from the environment at call time (tests monkeypatch).

* ``LEAGUE_LAB_PUBLIC_ORIGIN``      the canonical origin (default ``https://isuckatfantasy.io``). Every canonical URL,
                                     sitemap entry and IndexNow submission is built on it.
* ``LEAGUE_LAB_INDEXING``           ``on`` (default) / ``off``. ``off`` = every page ``noindex`` and robots.txt
                                     ``Disallow: /`` — for a staging copy. A request whose Host is not the canonical host
                                     is treated as ``off`` whatever this says (league-lab.onrender.com, previews, local).
* ``LEAGUE_LAB_PUBLIC_THIRD_PARTY`` ``index`` (default) / ``noindex``: pages whose numbers are a third party's
                                     (DynastyProcess, from FantasyPros) — the owner's kill switch (docs/OWNER_SETUP.md).
* ``LEAGUE_LAB_AI_TRAINING``        ``disallow`` (default) / ``allow``: the model-training crawlers in robots.txt.
* ``LEAGUE_LAB_INDEXNOW_KEY``       overrides the committed key (``DEFAULT_INDEXNOW_KEY``); the key is public by design
                                     (it is served at ``/<key>.txt``), so committing it exposes nothing.
* ``LEAGUE_LAB_INDEXNOW``           ``off`` (default everywhere but the nightly) / ``dry`` / ``on``.
* ``LEAGUE_LAB_GOOGLE_SITE_VERIFICATION`` / ``LEAGUE_LAB_BING_SITE_VERIFICATION``: optional meta-tag verification
                                     tokens (the DNS record is the recommended route; docs/OWNER_SETUP.md).
"""

from __future__ import annotations

import os
import re
from urllib.parse import urlparse

DEFAULT_ORIGIN = "https://isuckatfantasy.io"
# 32 hex characters: IndexNow accepts 8–128 of [a-zA-Z0-9-]. Generated once for this site (secrets.token_hex(16)).
DEFAULT_INDEXNOW_KEY = "633a51bfc83ccb9c5cc11db702bd09f2"
KEY_RE = re.compile(r"^[A-Za-z0-9-]{8,128}$")
VERIFY_RE = re.compile(r"^[A-Za-z0-9_-]{8,128}$")


def _env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def origin() -> str:
    o = _env("LEAGUE_LAB_PUBLIC_ORIGIN", DEFAULT_ORIGIN).rstrip("/")
    return o if o.startswith(("https://", "http://")) else DEFAULT_ORIGIN


def canonical_host() -> str:
    return (urlparse(origin()).hostname or "").lower()


def url(path: str) -> str:
    """The canonical absolute URL of a site path ("/" stays "/")."""
    p = "/" + path.lstrip("/") if path and path != "/" else "/"
    return origin() + p


def indexing_on() -> bool:
    return _env("LEAGUE_LAB_INDEXING", "on").lower() not in ("off", "0", "false", "no")


def host_indexable(host: str | None) -> bool:
    """May this request's host be indexed? Only the canonical host, and only with indexing on. A missing Host header
    (the test client sends ``testserver``) is not the canonical host — tests set the origin's host explicitly."""
    if not indexing_on():
        return False
    h = (host or "").split(":")[0].strip().lower()
    return h == canonical_host()


def third_party_indexable() -> bool:
    return _env("LEAGUE_LAB_PUBLIC_THIRD_PARTY", "index").lower() != "noindex"


def ai_training_allowed() -> bool:
    return _env("LEAGUE_LAB_AI_TRAINING", "disallow").lower() == "allow"


def indexnow_key() -> str:
    k = _env("LEAGUE_LAB_INDEXNOW_KEY", DEFAULT_INDEXNOW_KEY)
    return k if KEY_RE.fullmatch(k) else DEFAULT_INDEXNOW_KEY


def indexnow_mode() -> str:
    m = _env("LEAGUE_LAB_INDEXNOW", "off").lower()
    return m if m in ("off", "dry", "on") else "off"


def verification_tokens() -> dict[str, str]:
    out = {}
    for name, env in (("google-site-verification", "LEAGUE_LAB_GOOGLE_SITE_VERIFICATION"),
                      ("msvalidate.01", "LEAGUE_LAB_BING_SITE_VERIFICATION")):
        v = _env(env)
        if v and VERIFY_RE.fullmatch(v):
            out[name] = v
    return out
