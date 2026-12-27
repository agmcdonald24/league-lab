"""Feature groups ``gx_*`` (plan UH-1): the game picture - both lines, both secondaries, both quarterbacks, recent form.

D5 / E4 tested the player's own offensive line alone (count out, snap share, career starts, draft capital) and dropped
it. Andrew (2026-12-27): the line means nothing without who it plays, a hurt cornerback changes the game plan, a
good defense changes the script; and history should be short. The table is ``ops.gx_player_week``, built in Python by
``league_lab.game_picture`` (as E4's ``player_prior`` is): one row per ``int_player_week_universe`` row, every column as
of the week. Definitions and evidence: ``docs/METRICS.md`` § "The game picture".

The groups (``league-lab experiment gx_all gx_health gx_own_line gx_opp_defense gx_trench_form gx_script``):

* ``gx_own_line``     his line by slot: starters out, tackle / guard / center, left tackle, the left and right sides,
                      newly out, the snap share missing, how many starting fives the last four games had;
* ``gx_opp_defense``  the defense he faces: starters out by unit (line, linebackers, corners, safeties), the top corner
                      and the top pass rusher out, the share of its pressures / coverage targets / tackles missing;
* ``gx_health``       both of those plus the other half of the game: his own defense's absences and the opposing
                      offense's (line, quarterback, target and carry share out) - who is likely to lead;
* ``gx_trench_form``  the last five games on each side of the ball (pressure, sacks, run success, stuffs, yards before
                      contact, EPA) and the two put against each other, with the health interactions;
* ``gx_script``       the team's own spread and win probability, its run rate when ahead and behind, the expected run
                      rate, and the two units that decide who leads (his defense, their offense);
* ``gx_pass_defense`` six inputs about the secondary he faces, chosen after the descriptive table (not a clean test);
* ``gx_all``          everything.
"""

from __future__ import annotations

from .. import game_picture as G

TABLE = G.TABLE


def build(conn) -> bool:
    """Build the tables when they are missing (``league-lab game-picture`` rebuilds them on new data)."""
    with conn.cursor() as cur:
        cur.execute("select to_regclass(%s)", (TABLE,))
        if cur.fetchone()[0] is not None:
            return False
    return G.build(conn)


# Chosen AFTER the descriptive table (docs/GAME_PICTURE.md) showed where the effect sits: the defense's secondary. Its
# walk-forward result is therefore not a clean test the way the six groups above are; it says how much of the table's
# effect the model can pick up from a small set, and is the candidate to re-test on a season the table never saw.
PASS_DEFENSE = ["gx_opp_d_out", "gx_opp_d_cb_out", "gx_opp_d_s_out", "gx_opp_d_cb1_out", "gx_opp_d_share_out", "gx_opp_d_cov_share_out"]

HEALTH = [*G.OWN_LINE, *G.OPP_DEFENSE, *G.OTHER_SIDE]
TRENCH = [*G.FORM, *G.MATCHUP]

GROUPS = {
    "gx_own_line": {
        "table": TABLE, "columns": G.OWN_LINE, "in_season": G.OWN_LINE, "build": build,
        "label": "His line, by slot",
        "note": "UH-1: line starters (top 5 by snaps, last 4 games) out this week - count, tackle / guard / center, left "
                "tackle, left and right side, newly out, snap share missing, starting fives used",
    },
    "gx_opp_defense": {
        "table": TABLE, "columns": G.OPP_DEFENSE, "in_season": G.OPP_DEFENSE, "build": build,
        "label": "The defense he faces: who is missing",
        "note": "UH-1: defensive starters (top 11 by snaps, last 4 games) out by unit, top corner out, top pass rusher out "
                "(last 8 games), share of pressures / coverage targets / tackles missing",
    },
    "gx_health": {
        "table": TABLE, "columns": HEALTH, "in_season": [c for c in HEALTH if c in G.IN_SEASON], "build": build,
        "label": "Who is missing, both teams, both sides of the ball",
        "note": "UH-1: his line + the defense he faces + his own defense's absences + the opposing offense's (line, "
                "quarterback change, target and carry share out)",
    },
    "gx_trench_form": {
        "table": TABLE, "columns": TRENCH, "in_season": [c for c in TRENCH if c in G.IN_SEASON], "build": build,
        "label": "The trenches lately, and against each other",
        "note": "UH-1: last 5 games - pressure, sack, RB success, stuff, yards per carry, yards before contact, EPA for his "
                "offense and allowed by the defense he faces; the two averaged; line absences x the defense's pass rush",
    },
    "gx_script": {
        "table": TABLE, "columns": G.SCRIPT, "build": build,
        "label": "Game script",
        "note": "UH-1: the team's own spread and win probability, its RB run rate ahead / behind by 9+ (last 16 games), the "
                "expected run rate, his defense's and the opposing offense's last 5 games",
    },
    "gx_pass_defense": {
        "table": TABLE, "columns": PASS_DEFENSE, "in_season": PASS_DEFENSE, "build": build,
        "label": "The secondary he faces: who is missing",
        "note": "UH-1, chosen after the descriptive table: defensive starters out, corners and safeties out, the top "
                "corner out, the starter snap share and the coverage-target share missing",
    },
    "gx_all": {
        "table": TABLE, "columns": G.ALL, "in_season": G.IN_SEASON, "build": build,
        "label": "The whole game picture",
        "note": "UH-1: every gx_ input - health of both lines, both secondaries and both quarterbacks, recent form on both "
                "sides, the matchup composites and the script",
    },
}
