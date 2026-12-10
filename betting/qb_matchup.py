#!/usr/bin/env python3
"""Formation / scheme matchup report for one game, built only from the snaps that matter.

Offense side: only plays run with a given QB under center (his whole career for passing tendencies, plus his
team's run game in the stretches he played). Defense side: the opponent's defense this season. Splits come from
nflverse play-by-play joined with FTN charting: shotgun / under center / pistol, play action, motion, screens,
RPO, blitz (5+ rushers) vs four-man rush, box count, pass depth, out-of-pocket throws, turnover-worthy throws.

Usage: python3 betting/qb_matchup.py DATA_DIR "T.DeVito" NE MIN "K.Cousins" 2026
  DATA_DIR holds play_by_play_<yr> and ftn_charting_<yr> parquet files (nflverse releases).
"""
import os
import sys

import numpy as np
import pandas as pd

COLS = ["game_id", "play_id", "season", "week", "posteam", "defteam", "passer_player_name", "rusher_player_name",
        "qb_dropback", "qb_scramble", "pass_attempt", "rush_attempt", "sack", "epa", "success", "yards_gained",
        "air_yards", "complete_pass", "interception", "shotgun", "no_huddle", "pass_location", "run_location",
        "down", "ydstogo", "yardline_100", "play_type", "two_point_attempt", "wp", "qtr", "score_differential"]


def load(data, years):
    parts = []
    for y in years:
        p = pd.read_parquet(os.path.join(data, f"pbp_{y}.parquet"), columns=COLS)
        f = os.path.join(data, f"ftn_charting_{y}.parquet")
        if os.path.exists(f):
            c = pd.read_parquet(f).rename(columns={"nflverse_game_id": "game_id", "nflverse_play_id": "play_id"})
            c = c.drop(columns=["season", "week"], errors="ignore")
            p = p.merge(c, on=["game_id", "play_id"], how="left")
        parts.append(p)
    p = pd.concat(parts, ignore_index=True)
    p = p[p["play_type"].isin(["pass", "run"]) & (p["two_point_attempt"] != 1) & p["epa"].notna()].copy()
    # garbage time out: win probability between 5% and 95%
    p = p[p["wp"].between(0.05, 0.95)]
    p["blitz"] = np.where(p["n_pass_rushers"].notna(), p["n_pass_rushers"] >= 5, np.nan)
    p["formation"] = p["qb_location"].map({"S": "Shotgun", "U": "Under center", "P": "Pistol"})
    p["depth"] = pd.cut(p["air_yards"], [-99, 0, 9, 19, 99], labels=["Behind LOS", "Short (1-9)", "Mid (10-19)", "Deep (20+)"])
    p["box"] = pd.cut(p["n_defense_box"], [0, 6, 7, 20], labels=["6 or fewer", "7", "8+"])
    return p


def table(x, by, min_n=8):
    g = x.groupby(by, observed=True)
    t = pd.DataFrame({"plays": g.size(), "EPA/play": g["epa"].mean().round(3), "success%": (100 * g["success"].mean()).round(1),
                      "yds/play": g["yards_gained"].mean().round(1)})
    if "sack" in x:
        t["sack%"] = (100 * g["sack"].mean()).round(1)
    return t[t["plays"] >= min_n]


def qb_plays(p, qb, team=None):
    m = (p["qb_dropback"] == 1) & ((p["passer_player_name"] == qb) | (p["rusher_player_name"] == qb))
    if team:
        m &= p["posteam"] == team
    return p[m]


def with_qb(p, qb, team):
    """Every offensive play of `team` from the first snap `qb` took in each game."""
    x = p[p["posteam"] == team]
    first = x[(x["passer_player_name"] == qb) | (x["rusher_player_name"] == qb)].groupby("game_id")["play_id"].min()
    x = x[x["game_id"].isin(first.index)]
    return x[x["play_id"] >= x["game_id"].map(first)]


def report(data, qb, team, opp, opp_qb, season):
    p = load(data, range(season - 3, season + 1))
    cur = p[p["season"] == season]
    out = {}
    dv = qb_plays(p, qb)
    out[f"{qb} career dropbacks"] = table(dv, "season")
    out[f"{qb}: formation"] = table(dv, "formation")
    out[f"{qb}: play action"] = table(dv, "is_play_action")
    out[f"{qb}: vs blitz (5+ rushers)"] = table(dv, "blitz")
    out[f"{qb}: pass depth"] = table(dv[dv["pass_attempt"] == 1], "depth")
    out[f"{qb}: out of pocket"] = table(dv, "is_qb_out_of_pocket")
    out[f"{qb}: by down"] = table(dv, "down")
    teamq = with_qb(cur, qb, team)
    out[f"{team} run game with {qb}"] = table(teamq[teamq["play_type"] == "run"], "formation")
    out[f"{team} run game with {qb}, by box"] = table(teamq[teamq["play_type"] == "run"], "box")
    d = cur[cur["defteam"] == opp]
    out[f"{opp} defense: dropbacks by formation"] = table(d[d["qb_dropback"] == 1], "formation")
    out[f"{opp} defense: play action"] = table(d[d["qb_dropback"] == 1], "is_play_action")
    out[f"{opp} defense: when it blitzes"] = table(d[d["qb_dropback"] == 1], "blitz")
    out[f"{opp} defense: pass depth"] = table(d[d["pass_attempt"] == 1], "depth")
    out[f"{opp} defense: runs by formation"] = table(d[d["play_type"] == "run"], "formation")
    out[f"{opp} defense: runs by box"] = table(d[d["play_type"] == "run"], "box")
    oq = with_qb(cur, opp_qb, opp)
    out[f"{opp} offense with {opp_qb}: dropbacks by formation"] = table(oq[oq["qb_dropback"] == 1], "formation")
    out[f"{opp} offense with {opp_qb}: play action"] = table(oq[oq["qb_dropback"] == 1], "is_play_action")
    out[f"{opp} offense with {opp_qb}: vs blitz"] = table(oq[oq["qb_dropback"] == 1], "blitz")
    out[f"{opp} offense with {opp_qb}: runs"] = table(oq[oq["play_type"] == "run"], "formation")
    nd = cur[cur["defteam"] == team]
    out[f"{team} defense: dropbacks by formation"] = table(nd[nd["qb_dropback"] == 1], "formation")
    out[f"{team} defense: play action"] = table(nd[nd["qb_dropback"] == 1], "is_play_action")
    out[f"{team} defense: when it blitzes"] = table(nd[nd["qb_dropback"] == 1], "blitz")
    out[f"{team} defense: runs"] = table(nd[nd["play_type"] == "run"], "formation")
    # league baselines and usage rates
    lg = cur[cur["qb_dropback"] == 1]
    base = {"league dropback EPA": round(lg["epa"].mean(), 3), "league run EPA": round(cur[cur["play_type"] == "run"]["epa"].mean(), 3),
            "league blitz rate%": round(100 * lg["blitz"].mean(), 1),
            f"{opp} blitz rate%": round(100 * d[d["qb_dropback"] == 1]["blitz"].mean(), 1),
            f"{team} blitz rate%": round(100 * nd[nd["qb_dropback"] == 1]["blitz"].mean(), 1),
            f"{qb} play-action rate%": round(100 * dv["is_play_action"].mean(), 1),
            f"{qb} sack%": round(100 * dv["sack"].mean(), 1), "league sack%": round(100 * lg["sack"].mean(), 1),
            f"{qb} turnover-worthy%": round(100 * dv["is_interception_worthy"].mean(), 1),
            "league turnover-worthy%": round(100 * lg["is_interception_worthy"].mean(), 1),
            f"{qb} avg air yards": round(dv["air_yards"].mean(), 1), "league avg air yards": round(lg["air_yards"].mean(), 1)}
    return out, base


if __name__ == "__main__":
    data, qb, team, opp, opp_qb, season = sys.argv[1:7]
    out, base = report(data, qb, team, opp, opp_qb, int(season))
    pd.set_option("display.width", 200)
    for k, v in base.items():
        print(f"{k}: {v}")
    for k, t in out.items():
        print(f"\n== {k}\n{t.to_string() if len(t) else '(too few plays)'}")
