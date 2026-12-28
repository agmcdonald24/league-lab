"""MX-2: an unchanged play-by-play file is loaded again when the loader's column list changed.

Without this a database that already holds a season keeps the old columns for ever (the checksum is the same), and the
staging model that reads the credited defenders fails on it. No database: the connection is a stand-in."""

from __future__ import annotations

import dataclasses
import io

import polars as pl

from league_lab.ingest import nflverse as N
from league_lab.manifest import schema_fingerprint


class _Cur:
    def __init__(self, row):
        self.row = row

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, *a):
        pass

    def fetchone(self):
        return self.row


class _Conn:
    def __init__(self, fingerprint):
        self.row = None if fingerprint is None else (fingerprint,)

    def cursor(self):
        return _Cur(self.row)


def _file() -> bytes:
    df = pl.DataFrame({"play_id": [1, 2], "game_id": ["g", "g"], "season": [2026, 2026], "sack_player_id": ["a", None],
                       "qb_hit_1_player_id": ["a", None], "pass_defense_1_player_id": [None, "b"], "not_in_the_list": [1, 2]},
                      schema_overrides={"season": pl.Int32, "play_id": pl.Int32})
    buf = io.BytesIO()
    df.write_parquet(buf)
    return buf.getvalue()


def _loaded_with(ds: N.Dataset, content: bytes) -> str:
    return schema_fingerprint(N._read_frame(ds, content))


def test_the_credited_defenders_are_in_the_core_list():
    for c in ("sack_player_id", "half_sack_1_player_id", "half_sack_2_player_id", "qb_hit_1_player_id", "qb_hit_2_player_id",
              "pass_defense_1_player_id", "pass_defense_2_player_id", "interception_player_id", "receiver_player_id"):
        assert c in N.PBP_CORE_COLUMNS, c
    assert len(set(N.PBP_CORE_COLUMNS)) == len(N.PBP_CORE_COLUMNS)


def test_same_list_same_file_is_not_loaded_again():
    ds, content = N.DATASETS["pbp"], _file()
    assert N._columns_changed(_Conn(_loaded_with(ds, content)), ds, 2026, content) is False


def test_a_longer_list_loads_the_same_file_again():
    ds, content = N.DATASETS["pbp"], _file()
    before = dataclasses.replace(ds, columns=tuple(c for c in ds.columns if not c.startswith(("qb_hit_", "pass_defense_"))))
    assert N._columns_changed(_Conn(_loaded_with(before, content)), ds, 2026, content) is True


def test_nothing_on_record_or_no_subset_changes_nothing():
    ds, content = N.DATASETS["pbp"], _file()
    assert N._columns_changed(_Conn(None), ds, 2026, content) is False
    assert N._columns_changed(_Conn("anything"), N.DATASETS["ftn_charting"], 2026, content) is False
    assert N._columns_changed(_Conn("anything"), ds, 2026, b"not a parquet file") is False
