"""DY-12: the provenance of the outside rookie rankings. The original 2027 snapshot is an immutable research record
(its checksum is pinned here and in its manifest), every snapshot needs a manifest with the sources' pages, the
collection, the methodology, the permitted use and the validation evidence, and no provider is public without its
permission on record."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from league_lab import prospect_rankings as R

ROOT = Path(__file__).resolve().parents[1]
SNAP = ROOT / "config" / "prospect_rankings" / "2027_2026-12-17.csv"
# the original research snapshot of 2026-12-17, byte for byte: never edit it (a correction is a new file)
SNAP_SHA256 = "cfcb2ac97f02896b6a386e542028d7709ab9337689b3d1ce9109866a326bc33b"


def _manifest() -> dict:
    return json.loads(R.manifest_path(SNAP).read_text(encoding="utf-8"))


def test_the_original_snapshot_is_unchanged():
    assert R.sha256(SNAP) == SNAP_SHA256 == _manifest()["sha256"]


def test_every_snapshot_has_a_manifest_that_passes():
    files = R.snapshot_files()
    assert files
    for f in files:
        m = R.read_manifest(f, R.read_snapshot(f))
        assert m["snapshot"] == f.name


def test_the_verified_pages_are_registered():
    s = _manifest()["sources"]
    assert s["draftsharks"]["url_1qb"] == "https://www.draftsharks.com/article/2027-rookie-rankings"
    assert s["draftsharks"]["url_superflex"] == "https://www.draftsharks.com/article/2027-superflex-rookie-rankings"
    assert s["draftsharks"]["analyst"] == "Shane Hallam"
    assert s["bigboard"]["url"] == "https://www.thebigboard.gg/dynasty/rookie-rankings-2027"
    assert s["fantasytrade"]["url_superflex"] == "https://fantasytrade.pro/dynasty-rookie-rankings/"
    assert s["fantasytrade"]["url_1qb"] == "https://fantasytrade.pro/dynasty-rookie-rankings/1qb/"
    assert s["fantasytrade"]["methodology_url"] == "https://fantasytrade.pro/methodology/"
    assert s["fantasytrade"]["terms_url"] == "https://fantasytrade.pro/terms/"
    assert s["freegm"]["url"] == "https://freegm.com/2027-dynasty-rookie-rankings/"
    assert s["freegm"]["terms_url"] == "https://freegm.com/terms/"
    assert s["ultimatebigboard"]["url"] == "https://ultimatebigboard.com/nfl/2027/big-board/"


def test_provenance_is_not_permission():
    for sid, d in _manifest()["sources"].items():
        assert d["provenance_status"] in ("reconciled", "spot_checked"), sid
        assert d["permission_individual"] != "granted" and d["permission_consensus"] != "granted", sid


def _copy(tmp_path: Path) -> tuple[Path, dict]:
    f = tmp_path / SNAP.name
    shutil.copy(SNAP, f)
    m = _manifest()
    return f, m


def _write(f: Path, m: dict) -> None:
    R.manifest_path(f).write_text(json.dumps(m), encoding="utf-8")


def test_a_changed_snapshot_stops_the_load(tmp_path):
    f, m = _copy(tmp_path)
    _write(f, m)
    R.read_manifest(f)
    f.write_bytes(f.read_bytes().replace(b"Jeremiah Smith", b"Jeremiah Smyth"))
    with pytest.raises(ValueError, match="immutable"):
        R.read_manifest(f)


def test_no_manifest_stops_the_load(tmp_path):
    f, _ = _copy(tmp_path)
    with pytest.raises(ValueError, match="no manifest"):
        R.read_manifest(f)


@pytest.mark.parametrize("path, value, words", [
    (("collection", "collected_at"), "last week", "collected_at"),
    (("permitted_usage", "summary"), "", "permitted_usage"),
    (("validation",), [], "validation"),
    (("methodology", "consensus"), "v2", "methodology"),
    (("sources", "freegm", "url"), "http://freegm.com/", "freegm: url"),
    (("sources", "bigboard", "permission_consensus"), "probably", "bigboard: permission_consensus"),
    (("sources", "draftsharks", "provenance_status"), "trusted", "draftsharks: provenance_status"),
    (("sources", "fantasytrade", "permission_note"), " ", "fantasytrade: no permission_note"),
])
def test_a_manifest_missing_what_an_import_needs(tmp_path, path, value, words):
    f, m = _copy(tmp_path)
    d = m
    for k in path[:-1]:
        d = d[k]
    d[path[-1]] = value
    _write(f, m)
    with pytest.raises(ValueError, match=words):
        R.read_manifest(f)


def test_a_source_left_out_of_the_manifest(tmp_path):
    f, m = _copy(tmp_path)
    del m["sources"]["ultimatebigboard"]
    _write(f, m)
    with pytest.raises(ValueError, match="no entry for source ultimatebigboard"):
        R.read_manifest(f)


def test_the_manifest_holds_no_provider_rank():
    """The manifest records counts and statuses, never a provider's ranks (those are not ours to republish)."""
    text = R.manifest_path(SNAP).read_text(encoding="utf-8")
    assert "Jeremiah Smith" not in text and "Mestemaker" not in text
