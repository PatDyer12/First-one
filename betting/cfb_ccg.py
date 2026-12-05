#!/usr/bin/env python3
"""Conference championship game trends (FBS, 2010-2025): spreads, totals and moneylines against the closing line.

Championship games come from the cfbfastR schedule notes ("... Championship"); lines and scores from our games
table. Every idea is written with its reason first, then graded at -110 (spreads/totals). Moneylines: no historical
prices in the free data, so straight-up results are compared with the win chance the closing spread implies.
Usage: python3 betting/cfb_ccg.py
"""
import io
import os

import numpy as np
import pandas as pd
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data", "cfb")
SCHED = "https://raw.githubusercontent.com/sportsdataverse/cfbfastR-data/main/schedules/csv/cfb_schedules_{}.csv"
WIN = 100 / 110


def espn_ccg(seasons, g):
    """Older seasons: ESPN scoreboard notes ("SEC Championship") for each December week."""
    out = []
    g = g.copy()
    g["d"] = pd.to_datetime(g["start_date"], utc=True)
    for y in seasons:
        weeks = sorted(g[(g["season"] == y) & (g["d"].dt.month == 12) & (g["season_type"] == "regular")]["week"].unique())
        for wk in weeks:
            try:
                sb = requests.get("https://site.api.espn.com/apis/site/v2/sports/football/college-football/scoreboard",
                                  params={"groups": 80, "week": int(wk), "seasontype": 2, "dates": y, "limit": 300}, timeout=60).json()
            except Exception:
                continue
            for e in sb.get("events", []):
                notes = " ".join(n.get("headline", "") for c in e.get("competitions", []) for n in c.get("notes", []))
                if "Championship" in notes:
                    out.append({"game_id": int(e["id"]), "notes": notes})
    return pd.DataFrame(out, columns=["game_id", "notes"])


def ccg_ids():
    out = [espn_ccg(range(2010, 2022), pd.read_csv(os.path.join(DATA, "games.csv"), low_memory=False))]
    for y in range(2022, 2027):
        r = requests.get(SCHED.format(y), timeout=60)
        if r.status_code != 200:
            continue
        s = pd.read_csv(io.BytesIO(r.content), low_memory=False, usecols=["game_id", "notes", "home_division", "away_division"])
        n = s["notes"].astype(str)
        m = n.str.contains("Championship") & ~n.str.contains("Division|FCS|NCAA|Playoff|National") & \
            (s["home_division"] == "fbs") & (s["away_division"] == "fbs")
        out.append(s[m][["game_id", "notes"]])
    return pd.concat(out).drop_duplicates("game_id")


def grade(u, seasons):
    u = pd.Series(u, dtype=float).dropna()
    if u.empty:
        return {}
    w, l, p = int((u > 0).sum()), int((u < 0).sum()), int((u == 0).sum())
    t = u.mean() / (u.std(ddof=1) / np.sqrt(len(u))) if len(u) > 2 else 0
    rec = u[seasons.loc[u.index] >= 2019]
    return {"n": len(u), "rec": f"{w}-{l}" + (f"-{p}" if p else ""), "win%": round(100 * w / max(w + l, 1), 1),
            "roi%": round(100 * u.mean(), 1), "t": round(t, 2),
            "since2019": f"{int((rec > 0).sum())}-{int((rec < 0).sum())}"}


def main():
    g = pd.read_csv(os.path.join(DATA, "games.csv"), low_memory=False)
    ids = ccg_ids()
    x = g.merge(ids, on="game_id")
    x = x[x["home_points"].notna()].copy()
    x["margin"] = x["home_points"] - x["away_points"]          # home margin
    x["tot"] = x["home_points"] + x["away_points"]
    L = x[x["spread_line"].notna()].copy()
    # favorite's view (spread_line = home margin expected)
    L["fav_home"] = L["spread_line"] > 0
    L["spread"] = L["spread_line"].abs()
    L["fav_margin"] = np.where(L["fav_home"], L["margin"], -L["margin"])
    c = L["fav_margin"] - L["spread"]
    L["fav_u"] = np.where(c > 0, WIN, np.where(c < 0, -1.0, 0.0))
    L["dog_u"] = np.where(c < 0, WIN, np.where(c > 0, -1.0, 0.0))
    T = x[x["total_line"].notna()].copy()
    ct = T["tot"] - T["total_line"]
    T["over_u"] = np.where(ct > 0, WIN, np.where(ct < 0, -1.0, 0.0))
    T["under_u"] = np.where(ct < 0, WIN, np.where(ct > 0, -1.0, 0.0))

    # rematch: the two teams met earlier that season
    reg = g[g["home_points"].notna()]
    rm = []
    for r in L.itertuples():
        prev = reg[(reg["season"] == r.season) & (reg["game_id"] != r.game_id) &
                   (((reg["home_team"] == r.home_team) & (reg["away_team"] == r.away_team)) |
                    ((reg["home_team"] == r.away_team) & (reg["away_team"] == r.home_team)))]
        if prev.empty:
            rm.append(None)
            continue
        p = prev.iloc[-1]
        fav = r.home_team if r.fav_home else r.away_team
        won = (p["home_team"] == fav) == (p["home_points"] > p["away_points"])
        rm.append("fav won" if won else "fav lost")
    L["rematch"] = rm
    s = L["season"]
    rows = [
        ("Favorite ATS (all)", "Better team on a neutral field; public money piles on the name brand.", L["fav_u"]),
        ("Underdog ATS (all)", "Title-game lines get inflated by public favorites.", L["dog_u"]),
        ("Favorite of 10+ ATS", "Big title-game favorites: does the class gap show up?", L[L["spread"] >= 10]["fav_u"]),
        ("Dog of 10+ ATS", "Motivated big dogs with nothing to lose.", L[L["spread"] >= 10]["dog_u"]),
        ("Favorite of 3 or less ATS", "Coin-flip title games.", L[L["spread"] <= 3]["fav_u"]),
        ("Neutral-site favorite ATS", "Power-conference style title games (dome/NFL stadiums).", L[L["neutral_site"] == True]["fav_u"]),  # noqa: E712
        ("Home-site favorite ATS (G5 hosts)", "G5 title games are played at the better team's stadium.", L[L["neutral_site"] != True]["fav_u"]),  # noqa: E712
        ("Rematch: favorite won the first meeting", "Revenge spot for the dog.", L[L["rematch"] == "fav won"]["fav_u"]),
        ("Rematch: favorite lost the first meeting", "Favorite gets revenge.", L[L["rematch"] == "fav lost"]["fav_u"]),
        ("Over (all)", "Two good offenses, fast neutral fields.", T["over_u"]),
        ("Under (all)", "High stakes, conservative play-calling, defenses that know each other.", T["under_u"]),
        ("Under, total 55+", "Big totals in big games get bet up.", T[T["total_line"] >= 55]["under_u"]),
        ("Over, total under 48", "Low totals in title games.", T[T["total_line"] < 48]["over_u"]),
        ("Under, neutral site", "Indoor neutral sites still play tight.", T[T["neutral_site"] == True]["under_u"]),  # noqa: E712
    ]
    res = []
    for name, why, u in rows:
        res.append({"trend": name, "why": why, **grade(u, s if "ATS" in name or "Rematch" in name else T["season"])})
    out = pd.DataFrame(res)
    pd.set_option("display.width", 220)
    print(f"{len(x)} FBS conference championship games 2010-2025 ({len(L)} with a closing spread, {len(T)} with a total)\n")
    print(out[["trend", "n", "rec", "win%", "roi%", "t", "since2019"]].to_string(index=False))
    # moneyline: straight-up vs implied
    L["fav_won"] = L["fav_margin"] > 0
    print("\nStraight up by spread (favorites):")
    for lo, hi in ((0, 3.5), (3.5, 7.5), (7.5, 14.5), (14.5, 60)):
        b = L[(L["spread"] > lo) & (L["spread"] <= hi) if lo else (L["spread"] <= hi)]
        allg = g[g["spread_line"].notna() & g["home_points"].notna()]
        sp, mg = allg["spread_line"].abs(), np.where(allg["spread_line"] > 0, 1, -1) * (allg["home_points"] - allg["away_points"])
        ref = (mg[(sp > lo) & (sp <= hi) if lo else (sp <= hi)] > 0).mean()
        print(f"  fav {lo:>4}-{hi:<4}: {int(b['fav_won'].sum())}-{int((~b['fav_won']).sum())} "
              f"({100 * b['fav_won'].mean():.0f}%) vs all CFB games at that spread {100 * ref:.0f}%")
    print("\nAverage total line vs result:", round(T["total_line"].mean(), 1), "vs", round(T["tot"].mean(), 1))
    print("Avg favorite margin vs spread:", round(L["fav_margin"].mean(), 1), "vs", round(L["spread"].mean(), 1))
    out.to_json(os.path.join(DATA, "ccg_trends.json"), orient="records", indent=1)


if __name__ == "__main__":
    main()
