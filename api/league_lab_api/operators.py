"""Who may read the server's own numbers (pool, slots, caches, budgets, usage counts, stored events, crawler counts).

An operator is either
* a request with the header ``X-League-Lab-Operator: <token>`` equal to ``LEAGUE_LAB_OPERATOR_TOKEN`` (compared in
  constant time; at least ``MIN_TOKEN`` characters, a shorter value is ignored and logged once), what the console's Data
  Status page and curl send; or
* a browser signed in to an account listed in ``LEAGUE_LAB_EDITORS`` (docs/BLOG.md): the same people, no token.

Neither configured: nobody is an operator (closed, never open). The header is its own, not ``Authorization``, because
the password gate (auth.py) reads that one. ``GET /api/status`` answers everyone with what the screens and the
after-publish check read, and an operator with the rest; a route that is an operator's alone depends on ``required``.
"""

from __future__ import annotations

import hashlib
import hmac
import logging

from fastapi import Request

from .settings import env

HEADER = "x-league-lab-operator"
ENV = "OPERATOR_TOKEN"
MIN_TOKEN = 24
WORDS = "This is for the people who run the site."
log = logging.getLogger(__name__)
_warned = False


class NotOperator(Exception):  # noqa: N818 - an answer (403), not an error
    """An operator's route asked by someone else (main.py answers 403 ``operator_only``)."""


def _token() -> str:
    global _warned
    t = env(ENV).strip()
    if t and len(t) < MIN_TOKEN:
        if not _warned:
            _warned = True
            log.warning("LEAGUE_LAB_%s is shorter than %d characters: ignored", ENV, MIN_TOKEN)
        return ""
    return t


def token_ok(given: str | None) -> bool:
    want = _token()
    if not want or not given:
        return False
    # digests of equal length: neither the value nor its length shows in the time taken
    return hmac.compare_digest(hashlib.sha256(given.strip().encode("utf-8", "replace")).digest(),
                               hashlib.sha256(want.encode()).digest())


def _editor(request: Request) -> bool:
    from . import accounts, blog_store
    if not request.cookies.get(accounts.COOKIE):
        return False
    try:
        ids = blog_store.editors()
        if not ids or not accounts.state()[0]:
            return False
        who = accounts.current_user(request)
    except Exception as exc:  # noqa: BLE001 - the account could not be read: not an operator
        log.info("operators: the account was not read (%s)", exc.__class__.__name__)
        return False
    return who is not None and who[0].lower() in ids


def is_operator(request: Request) -> bool:
    return token_ok(request.headers.get(HEADER)) or _editor(request)


def required(request: Request) -> None:
    if not is_operator(request):
        raise NotOperator()
