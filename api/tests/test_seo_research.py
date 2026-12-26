"""SEO-1 research family (league_lab_api/public/research_pages.py): the committed research JSON is a fresh build of the
committed analysis CSVs, the three pages render from it with counts and small-sample flags, every value is escaped,
unknown research paths 404, the hash is stable and the CSV aggregates start with a header row. No database."""

from __future__ import annotations

import copy
import csv
import importlib.util
import io
import json
import subprocess
from pathlib import Path

import pytest

from league_lab_api.public import research_pages as R
from league_lab_api.public.page import PageNotFound

ROOT = Path(__file__).resolve().parents[2]
BUILDER = ROOT / "scripts" / "build_research_data.py"
PATHS = (R.HUB, R.HIT, R.RM1)


def _builder():
    spec = importlib.util.spec_from_file_location("build_research_data", BUILDER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _committed() -> dict:
    return json.loads(R.DATA.read_text(encoding="utf-8"))


@pytest.fixture
def data(monkeypatch):
    d = copy.deepcopy(_committed())
    monkeypatch.setattr(R, "load", lambda: d)
    return d


# ---- the generated file -------------------------------------------------------------------------------------------


@pytest.mark.skipif(not (ROOT / "analysis" / "rookie_model" / "out").is_dir(), reason="analysis/ not in this checkout")
def test_committed_json_is_a_fresh_build_of_the_committed_csvs():
    b = _builder()
    committed = R.DATA.read_text(encoding="utf-8")
    fresh = b.dumps(b.build(analysis_date=_committed()["analysis_date"]))
    assert committed == fresh, "stale: run `uv run python scripts/build_research_data.py` and commit the JSON"


def test_analysis_date_is_the_commit_date_of_the_analysis_outputs():
    out = ROOT / "analysis" / "rookie_model" / "out"
    try:
        dirty = subprocess.run(["git", "status", "--porcelain", "--", str(out)], cwd=ROOT, capture_output=True,
                               text=True, check=True).stdout.strip()
        day = subprocess.run(["git", "log", "-1", "--format=%cs", "--", str(out)], cwd=ROOT, capture_output=True,
                             text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("git not available")
    if dirty or not day:
        pytest.skip("analysis outputs have uncommitted changes")
    shallow = subprocess.run(["git", "rev-parse", "--is-shallow-repository"], cwd=ROOT, capture_output=True,
                             text=True).stdout.strip() == "true"
    if shallow:                                  # CI's checkout: the oldest commit it has stands for all before it
        assert _committed()["analysis_date"] <= day
    else:
        assert _committed()["analysis_date"] == day


def test_json_is_deterministic_and_carries_provenance():
    d = _committed()
    assert set(d["built_from"]) == {f"analysis/rookie_model/out/{n}" for n in ("dataset.csv", "models.csv",
                                                                               "correlations.csv")}
    for v in d["built_from"].values():
        assert len(v["sha256"]) == 64 and v["rows"] > 0
    assert d["vintage"]["last_nfl_season"] >= d["hit_rates"]["classes"][1] + 2   # three full seasons per class
    text = R.DATA.read_text(encoding="utf-8")
    assert text == json.dumps(d, sort_keys=True, indent=1, ensure_ascii=False) + "\n"
    # the hit-rate rows add up to the class total, position by position
    rows = d["hit_rates"]["rows"]
    assert sum(r["n"] for r in rows if r["position"] != "ALL") == d["hit_rates"]["n_players"]
    assert sum(r["n"] for r in rows if r["position"] == "ALL") == d["hit_rates"]["n_players"]
    assert sum(d["rm1"]["n_by_position"].values()) == d["rm1"]["n_players"]


def test_bucket_edges():
    b = _builder()
    assert b.bucket("1", "12") == "Round 1, picks 1–12"
    assert b.bucket("1", "13") == "Round 1, picks 13 and later"
    assert b.bucket("2", "32") == "Round 2"
    assert b.bucket("5", "170") == "Rounds 4–5"
    assert b.bucket("7", "250") == "Rounds 6–7"
    assert b.bucket("", "") == "Undrafted"


# ---- the pages ----------------------------------------------------------------------------------------------------


def test_hub_lists_both_pages_and_the_other_hubs(data):
    p = R.resolve(R.HUB, {})
    for href in (R.HIT, R.RM1, "/prospects", "/dynasty/rookie-rankings", "/nfl", "/blog"):
        assert f'href="{href}"' in p.body
    assert p.updated == data["analysis_date"]
    assert p.breadcrumbs[0] == ("Home", "/home")


def test_hit_page_shows_n_and_small_sample(data):
    p = R.resolve(R.HIT, {"position": "WR"})
    assert p.path == R.HIT                                   # a query never changes the canonical
    small = [r for r in data["hit_rates"]["rows"] if r["small_sample"]]
    assert small, "the fixture data has small buckets"
    assert p.body.count("small sample (n &lt; 10)") == len(small)
    for r in data["hit_rates"]["rows"]:
        assert f"{r['top12_hits']} of {r['n']}" in p.body
    assert "<th scope=\"col\" class=\"num\">Players</th>" in p.body
    assert "Top-12 season: in at least one of his first three NFL regular seasons" in p.body
    assert f"/data/{R.HIT_CSV}.csv" in p.body
    types = [j["@type"] for j in p.jsonld]
    assert types == ["Article", "Dataset"]
    assert p.jsonld[0]["datePublished"] == p.jsonld[0]["dateModified"] == data["analysis_date"]
    assert "license" not in p.jsonld[1]                       # the owner's decision, not asserted


def test_rm1_page_tables_and_brake(data):
    p = R.resolve(R.RM1, {})
    assert "Read this as a brake" in p.body and 'href="/prospects"' in p.body
    for m in data["rm1"]["models"]:
        assert R.M.esc(m["model"]) in p.body
    assert "Held-out Spearman" in p.body and "After the pick (partial)" in p.body
    assert [j["@type"] for j in p.jsonld] == ["Article", "Dataset"]


def test_missing_value_is_a_dash_not_zero(data):
    data["hit_rates"]["rows"][0]["median_best_ppg"] = None
    data["rm1"]["models"][0]["auc_hit_heldout"] = None
    hit, rm1 = R.resolve(R.HIT, {}), R.resolve(R.RM1, {})
    first_row = hit.body.split("<tbody>")[1].split("</tr>")[0]
    assert R.M.DASH in first_row
    assert R.M.DASH in rm1.body.split("<tbody>")[1].split("</tr>")[0]


def test_values_are_escaped(data):
    data["hit_rates"]["rows"][0]["bucket"] = "O'Neil <b>bold</b>"
    data["rm1"]["correlations"][1]["label"] = "<script>x</script>"
    data["rm1"]["models"][0]["model"] = "<i>m</i>"
    hit, rm1 = R.resolve(R.HIT, {}), R.resolve(R.RM1, {})
    assert "<b>bold</b>" not in hit.body and "&lt;b&gt;bold&lt;/b&gt;" in hit.body
    assert "<script>" not in rm1.body and "&lt;script&gt;" in rm1.body
    assert "<i>m</i>" not in rm1.body


def test_unknown_research_path_404_and_other_paths_none(data):
    with pytest.raises(PageNotFound):
        R.resolve("/research/x", {})
    assert R.resolve("/researchers", {}) is None
    assert R.resolve("/nfl", {}) is None


def test_titles_descriptions_unique_and_hash_stable(data):
    pages = [R.resolve(p, {}) for p in PATHS]
    assert len({p.title for p in pages}) == 3 and len({p.description for p in pages}) == 3
    assert all(p.title.endswith(" | isuckatfantasy") for p in pages)
    assert all(len(p.description) <= 180 for p in pages)
    again = [R.resolve(p, {}) for p in PATHS]
    assert [p.content_hash() for p in pages] == [p.content_hash() for p in again]
    data["hit_rates"]["rows"][0]["n"] += 1
    assert R.resolve(R.HIT, {}).content_hash() != pages[1].content_hash()


def test_entries(data):
    es = R.entries()
    assert [e.path for e in es] == list(PATHS)
    assert all(e.indexable and e.family == "research" and e.updated == data["analysis_date"] for e in es)


def test_no_data_means_no_pages(monkeypatch):
    monkeypatch.setattr(R, "load", lambda: None)
    assert R.resolve(R.HUB, {}) is None and R.entries() == [] and R.csv_text(R.HIT_CSV) is None


# ---- downloads ----------------------------------------------------------------------------------------------------


def test_csv_header_and_rows(data):
    text = R.csv_text(R.HIT_CSV)
    rows = list(csv.reader(io.StringIO(text)))
    assert rows[0][:4] == ["position", "draft_capital", "players", "top12_seasons"]
    assert len(rows) == 1 + len(data["hit_rates"]["rows"])
    m = list(csv.reader(io.StringIO(R.csv_text(R.RM1_CSV))))
    assert m[0][:2] == ["position", "model"] and len(m) == 1 + len(data["rm1"]["models"])
    assert R.csv_text("dataset") is None                     # the player-level file is never served
    assert R.csv_text(R.HIT_CSV) == text                     # stable


def test_no_repository_path_is_named_to_a_reader():
    from league_lab_api.public import research_pages as R
    for path in ("/research/rookie-hit-rates-by-draft-capital", "/research/college-production-vs-draft-capital"):
        body = R.resolve(path, {}).body
        assert "docs/" not in body and "scripts/" not in body and "repository" not in body
