#!/usr/bin/env python3
"""Decision layer: combine the model, the systems and the situational angles into one final card per sport.

For every possible bet (game x market x side) it collects the signals that point at it:
  model    the prediction model's edge at the best FanDuel/DraftKings price (a BET needs 3%+)
  system   a long-run betting system (Blowout Over, Wind Under, Close Road Team, Buy-Low Underdog, Rested Home Team;
           college Steady Wind/Rain Under and Over-Streak Fade from cfb_lab.py)
  angle    a situational spot that held up on 15 seasons of closing lines (angles.py)
Then:
  - conflicts (signals on both sides of the same market) are passed, and listed
  - the stake comes from the strongest signal (Strong 1u, Moderate 0.5u, model BET = its Kelly size), plus 0.5u for
    each extra independent signal that agrees (stacking tested positive: angles win more when the model agrees), capped at 2u
  - a Weak or stack-only angle only plays when the model agrees
  - every play carries its backup: each signal's record and the game-specific reason
  - price: FanDuel unless DraftKings is strictly better; spreads/totals only at -115 or better

Writes betting/data/final_nfl.json / betting/data/cfb/final_cfb.json and prints the card.
Usage: python3 betting/final.py [nfl|cfb]   (run model.py/cfb_model.py --week first)
"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import angles as A  # noqa: E402

PREFERRED = "FanDuel"
MIN_ODDS = {"spread": -115, "total": -115, "ml": -200}
SYSTEM_GRADE = {"Blowout over": "Strong", "Wind under": "Weak", "Close road team": "Moderate",
                "Close road team ML": "Moderate", "Buy-low underdog": "Moderate", "Rested home team": "Weak",
                "Steady wind under": "Weak", "Steady rain under": "Moderate", "Over-streak fade": "Weak"}
BASE_UNITS = {"Strong": 1.0, "Moderate": 0.5, "Weak": 0.5, "Stack only": 0.5}
MAX_UNITS = 2.0
MODEL_ONLY_MAX = 1.0   # the model alone hasn't proven itself against closing lines: bigger stakes need stacking
MAX_ML_DOG = 400
# angles that are the same rule as a system (same filter, same bets): count once, as the system
TWINS = {"Rest edge": "Rested home team"}
# totals systems that flipped once the totals market started running low (overs 52-53% since 2024): retired
RETIRED = {"Over-streak fade": "97-88, +0.1% since 2024", "Primetime under": "76-75, -3.3% since 2024",
           "Division under (late season)": "57-63, -9.4% since 2024", "Wind under": "38-41, -8.2% since 2024 (NFL full game)"}
SHARP_MODEL_MIN_EV = -1.0   # model-only plays: the sharp market has to agree (EV at our price vs Pinnacle fair)
SHARP_SYSTEM_MIN_WIN = 48.5  # system plays: cut only when the sharp market leans the other way
SHARP_SYSTEM_MIN_EV = -2.0   # ...or when our price is 2%+ worse than the sharp price (about all a weak system's edge is worth)
SHARP_FULL_EV = 2.5          # a model-only play stays at 1u only with this much edge against the sharp market


def payout(o):
    return o / 100 if o > 0 else 100 / -o


def paths(sport):
    d = os.path.join(HERE, "data") if sport == "nfl" else os.path.join(HERE, "data", "cfb")
    return os.path.join(d, "card.json"), os.path.join(d, "book_odds.csv"), os.path.join(d, f"final_{sport}.json")


def fmt_line(market, side, line, home, away):
    if market == "total":
        return f"{side.title()} {line:g}"
    team = home if side == "home" else away
    if market == "ml":
        return f"{team} ML"
    return f"{team} {(-line if side == 'home' else line):+g}"


def best_offer(offers, market, side):
    """Best number among offers at a playable price (FanDuel on a tie); if none is playable, the best overall
    (so the card can list it as a price-watch lean)."""
    o = [x for x in offers if x["market"] == market and x["side"] == side]
    if not o:
        return None
    def key(x):
        num = 0 if market == "ml" else (-x["line"] if side in ("home", "over") else x["line"])
        return (num, payout(x["odds"]), x["book"] == PREFERRED)
    ok = [x for x in o if payout(x["odds"]) >= payout(MIN_ODDS[market])]
    return max(ok or o, key=key)


def build(sport):
    card_p, books_p, out_p = paths(sport)
    card = json.load(open(card_p))
    season, week = card["week"]["season"], card["week"]["week"]
    df, L, res = A.evaluate(sport)
    up = df[(df.season == season) & (df.week == week) & df.result.isna()]
    today = pd.Timestamp.now(tz="America/New_York").strftime("%Y-%m-%d")
    up = up[up.gameday.astype(str).str[:10] >= today]
    keys = {}
    for r in up.itertuples(index=False):
        k = (r.away, r.home) if sport == "nfl" else (r.away_id, r.home_id)
        keys[f"{r.away} @ {r.home}"] = {"key": k, "home": r.home, "away": r.away, "game_id": r.game_id, "date": r.gameday}
    books = pd.read_csv(books_p) if os.path.exists(books_p) else pd.DataFrame(columns=["away", "home", "book", "market", "side", "line", "odds"])
    offers = {}
    for b in books.itertuples(index=False):
        offers.setdefault((b.away, b.home), []).append({"book": b.book, "market": b.market, "side": b.side,
                                                         "line": float(b.line), "odds": float(b.odds)})

    sig = {}   # (game, market, side) -> list of signals
    model_side = {}
    for p in card["week"]["picks"]:
        if p["game"] not in keys:
            continue
        side = p["side"]
        model_side[(p["game"], p["market"])] = side
        sig.setdefault((p["game"], p["market"], side), []).append({
            "type": "model", "name": "Model", "grade": "BET" if p["tier"] == "BET" else p["tier"],
            "ev": p["ev%"], "win": p["win%"], "stake": p.get("stake%", 0) / 100,
            "text": None})
    for sy in card.get("systems", []):
        if sy["name"] in RETIRED:
            continue
        for g in sy["games"]:
            if g["game"] not in keys:
                continue
            m, side = (g.get("market"), g.get("side"))
            if m is None:  # skipped plays carry no side; recover it from the label
                continue
            sig.setdefault((g["game"], m, side), []).append({
                "type": "system", "name": sy["name"], "grade": SYSTEM_GRADE.get(sy["name"], "Moderate"),
                "record": sy["record"], "roi": sy["roi%"], "recent": sy["recent_record"], "recent_roi": sy["recent_roi%"],
                "why": sy["why"]})
    for a in A.live(sport, season, week, res=res):
        game = f"{a['away']} @ {a['home']}"
        if game not in keys:
            continue
        if a["angle"] in RETIRED:
            continue
        twin = TWINS.get(a["angle"])
        if twin and any(x["name"] == twin for x in sig.get((game, a["market"], a["bet_side"]), [])):
            continue  # same rule as a system already counted: stacking it would double the stake
        s = a["summary"]
        sig.setdefault((game, a["market"], a["bet_side"]), []).append({
            "type": "angle", "name": a["angle"], "grade": a["grade"], "stack_only": a["stack_only"],
            "record": s["record"], "roi": s["roi%"], "recent": s["recent_record"], "recent_roi": s["recent_roi%"],
            "up": s["up"], "why": a["why"], "detail": a["detail"], "with_model": a["with_model"]})

    qb_avoid = qb_flags(sport)
    plays, conflicts, leans = [], [], []
    for (game, market, side), sigs in sig.items():
        info = keys[game]
        edge_sigs = [x for x in sigs if x["type"] != "model"]
        model = next((x for x in sigs if x["type"] == "model"), None)
        agrees = model_side.get((game, market)) == side
        opp = {"home": "away", "away": "home", "over": "under", "under": "over"}[side]
        opp_sigs = [x for x in sig.get((game, market, opp), []) if x["type"] != "model"]
        model_bet = model is not None and model["grade"] == "BET"
        if not edge_sigs and not model_bet:
            continue
        if opp_sigs and edge_sigs:
            conflicts.append({"game": game, "market": market, "a": [x["name"] for x in edge_sigs], "b": [x["name"] for x in opp_sigs]})
            continue
        live = [x for x in edge_sigs if not x.get("stack_only") and x["grade"] != "Weak"]
        cond = [x for x in edge_sigs if x.get("stack_only") or x["grade"] == "Weak"]
        if cond and agrees:
            live += cond
        if not live and not model_bet:
            for x in cond:
                leans.append({"game": game, "market": market, "side": side, "why": f"{x['name']}: {x.get('detail', '')}",
                              "note": "plays only when the model agrees; it doesn't this week"})
            continue
        model_units = min(MODEL_ONLY_MAX, max(0.5, round(model["stake"] * 100 * 2) / 2)) if model_bet else 0
        units = max([BASE_UNITS.get(x["grade"], 0.5) for x in live] + ([model_units] if model_bet else []))
        n_signals = len(live) + (1 if model_bet else 0) + (1 if (agrees and not model_bet and model and model["ev"] > 0) else 0)
        units = min(MAX_UNITS, units + 0.5 * max(0, n_signals - 1))
        off = best_offer(offers.get(info["key"], []), market, side)
        if off is None or (market == "ml" and off["odds"] > MAX_ML_DOG):
            continue
        team = info["home"] if side == "home" else info["away"] if side == "away" else None
        if team and team in qb_avoid:
            leans.append({"game": game, "market": market, "side": side,
                          "why": " + ".join([x["name"] for x in live] + (["Model"] if model_bet else [])),
                          "note": f"skip: QB Watch flags {team} ({qb_avoid[team]})"})
            continue
        if payout(off["odds"]) < payout(MIN_ODDS[market]):
            leans.append({"game": game, "market": market, "side": side,
                          "why": " + ".join(x["name"] for x in live) or "Model",
                          "note": f"price too steep at {off['book']} {off['odds']:+.0f}; bet at {MIN_ODDS[market]:+d} or better"})
            continue
        backup = []
        for x in live:
            if x["type"] == "system":
                backup.append({"title": f"System · {x['name']} ({x['grade']})",
                               "text": f"{x['why']} Record {x['record']} since 2011 ({x['roi']:+}% ROI); "
                                       f"{x['recent']} in 2025-26 ({x['recent_roi']:+}%)."})
            else:
                wm = x["with_model"]
                backup.append({"title": f"Situational · {x['name']} ({x['grade']})",
                               "text": f"{x['detail']} {x['why']} Record {x['record']} vs the closing number since 2011 "
                                       f"({x['roi']:+}% ROI, profitable {x['up']} seasons; {x['recent']} in 2025-26)"
                                       + (f"; {wm[0]:+}% when our model agreed ({wm[1]} bets)." if wm[1] else ".")})
        if model is not None and model_bet:
            backup.append({"title": "Model · 3%+ edge",
                           "text": f"Our model makes this side a {model['win']:.0f}% winner "
                                   f"({model['ev']:+.1f}% expected value at the card price)."})
        elif model is not None and agrees:
            backup.append({"title": "Model leans the same way",
                           "text": f"On its own the model has this side at about {model['win']:.0f}%, not enough to bet by "
                                   f"itself, but it points the same direction (angles won more often when it did)."})
        plays.append({"game": game, "game_id": info["game_id"], "date": str(info["date"])[:10], "market": market, "side": side,
                      "bet": fmt_line(market, side, off["line"], info["home"], info["away"]),
                      "odds": int(off["odds"]), "book": off["book"], "line": off["line"], "units": units,
                      "tier": "Best Bet" if units >= 1 else "Play",
                      "signals": [x["name"] for x in live] + (["Model"] if model_bet else []),
                      "model_agrees": bool(agrees), "backup": backup})
    plays, cut = sharp_check(sport, plays)
    leans += cut
    # one bet per team per game: the spread by default, the moneyline only when no spread play exists
    spread_sides = {(p["game"], p["side"]) for p in plays if p["market"] == "spread"}
    plays = [p for p in plays if not (p["market"] == "ml" and (p["game"], p["side"]) in spread_sides)]
    plays.sort(key=lambda x: (-x["units"], x["date"], x["game"]))
    # the model's strongest opinions that aren't plays (for the card's Model Leans list)
    taken = {(p["game"], p["market"]) for p in plays}
    board = {b["game"]: b for b in card["week"]["board"]}
    model_leans = []
    for p in sorted(card["week"]["picks"], key=lambda x: -x["ev%"]):
        if p["game"] not in keys or (p["game"], p["market"]) in taken or p["market"] == "ml" or p["ev%"] < -0.5:
            continue
        b = board.get(p["game"], {})
        fair = b.get("fair_total") if p["market"] == "total" else b.get("fair_spread")
        mkt = b.get("market_total") if p["market"] == "total" else b.get("market_spread")
        model_leans.append({"game": p["game"], "bet": p["bet"], "odds": p["odds"], "win": p["win%"], "ev": p["ev%"],
                            "fair": fair, "market": mkt, "model_raw": b.get("model_total" if p["market"] == "total" else "model_spread"),
                            "target": p.get("target")})
        if len(model_leans) == 5:
            break
    log_plays(sport, plays)
    out = {"sport": sport, "season": season, "week": week, "plays": plays, "leans": leans, "conflicts": conflicts,
           "model_leans": model_leans,
           "angles": {k: {"grade": v["grade"], "summary": v["summary"], "market": v["market"], "why": v["why"],
                          "with_model": v["with_model"]} for k, v in res.items()}}
    with open(out_p, "w") as f:
        json.dump(out, f, indent=1, default=str)
    return out


def qb_flags(sport):
    """Teams we won't bet ON this week because of QB uncertainty (NFL: ESPN injury report / new starter)."""
    if sport != "nfl":
        return {}
    try:
        sys.path.insert(0, os.path.join(HERE, "share"))
        import weekly as W
        return {x["team"]: f"{x['qb']} {x['status'].lower()}" for x in W.nfl_qb_watch(W.Sport("nfl"))}
    except Exception as e:  # network trouble shouldn't kill the card
        print("QB watch unavailable:", e)
        return {}


def sharp_check(sport, plays):
    """Check each play against the sharp market (market.py). Model-only plays need the sharp market to agree;
    system plays are cut when it leans the other way or our price is 2%+ worse than its fair price. Adds the check
    to each play's backup."""
    raw = os.path.join(HERE, "data", f"market_{sport}_raw.json")
    if not os.path.exists(raw) or (pd.Timestamp.now().timestamp() - os.path.getmtime(raw)) > 12 * 3600:
        for p in plays:   # no sharp prices to check against (no Odds API key): a model-only play stays at half size
            if p["signals"] == ["Model"] and p["units"] > 0.5:
                p["units"], p["tier"] = 0.5, "Play"
                p["backup"].append({"title": "Sharp check", "text": "Not available today (no Pinnacle prices), so the model "
                                    "alone plays at half size."})
        return plays, []
    import market as MK
    events = json.load(open(raw))
    L = MK.Landing(sport)
    name = MK.nfl_name() if sport == "nfl" else None
    keep, cut = [], []
    for p in plays:
        c = MK.play_check(sport, p, events, L, name)
        if c is None:
            keep.append(p)
            continue
        p["sharp"] = c
        model_only = p["signals"] == ["Model"]
        if (model_only and c["ev"] < SHARP_MODEL_MIN_EV) or (not model_only and (c["win"] < SHARP_SYSTEM_MIN_WIN or c["ev"] < SHARP_SYSTEM_MIN_EV)):
            cut.append({"game": p["game"], "market": p["market"], "side": p["side"], "why": " + ".join(p["signals"]),
                        "note": f"cut by the sharp check: {c['ref']} makes it {c['win']:g}% (fair {c['fair_odds']:+d}), "
                                f"{c['ev']:+.1f}% at {p['odds']:+d}"})
            continue
        p["backup"].append({"title": "Sharp check", "text": f"{c['ref']} prices this side at {c['win']:g}% (fair "
                            f"{c['fair_odds']:+d}); at {p['odds']:+d} that's {c['ev']:+.1f}% against the sharp market."})
        if model_only and c["ev"] < SHARP_FULL_EV and p["units"] > 0.5:  # model alone: full size only with a sharp edge
            p["units"], p["tier"] = 0.5, "Play"
        keep.append(p)
    return keep, cut


def log_plays(sport, plays):
    """Record the final card in the tracker (graded later against results and closing lines)."""
    import track
    track.LOG = os.path.join(HERE, "bet_log.csv" if sport == "nfl" else "cfb_bet_log.csv")
    rows = [{"game_id": p["game_id"], "game": p["game"], "market": p["market"], "side": p["side"], "book": p["book"],
             "bet": p["bet"], "line": None if p["market"] == "ml" else p["line"], "odds": p["odds"], "win%": 0.0,
             "ev%": 0.0, "stake%": p["units"], "tier": "FINAL", "system": " + ".join(p["signals"])} for p in plays]
    track.save(track.log_picks(rows))


def show(out):
    print(f"\n===== {out['sport'].upper()} final card, week {out['week']}: {len(out['plays'])} plays, "
          f"{sum(p['units'] for p in out['plays']):g}u =====")
    for p in out["plays"]:
        print(f"{p['tier']:8s} {p['units']:.1f}u  {p['bet']:28s} {p['odds']:+5d} {p['book']:10s} {p['game']:40s} "
              f"[{' + '.join(p['signals'])}]{'  (model agrees)' if p['model_agrees'] and 'Model' not in p['signals'] else ''}")
    for c in out["conflicts"]:
        print(f"PASS (conflict) {c['game']} {c['market']}: {', '.join(c['a'])} vs {', '.join(c['b'])}")
    for m in out["model_leans"]:
        print(f"model lean {m['game']}: {m['bet']} {m['odds']:+d} fair {m['fair']} vs {m['market']} (ev {m['ev']:+.1f}%)")
    for l in out["leans"]:
        print(f"lean {l['game']} {l['market']} {l['side']}: {l['why']} — {l['note']}")


if __name__ == "__main__":
    for sp in (sys.argv[1:] or ["nfl", "cfb"]):
        show(build(sp))
