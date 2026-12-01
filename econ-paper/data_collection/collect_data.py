"""
Builds the three CSV files in ../data from their original public sources.

This script is NOT needed to reproduce the regressions (the R script only reads
the finished CSVs). It documents exactly where every number came from.

    python3 collect_data.py            # downloads into ./raw, writes ../canvas-upload/*.csv

Sources
  1. Payroll:   Cot's Baseball Contracts (Baseball Prospectus), team pages,
                "Opening Day 26-man" payroll column.
                https://legacy.baseballprospectus.com/compensation/cots/
  2. Standings: MLB Stats API (official MLB data), regular-season standings and
                postseason schedule.  https://statsapi.mlb.com/api/v1/
  3. Markets:   U.S. Census Bureau, Vintage 2023 metro-area population estimates
                (April 1, 2020 estimates base), plus Statistics Canada 2021
                Census for Toronto.
"""
import csv
import html
import json
import os
import re
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "raw")
OUT = os.path.join(HERE, "..", "canvas-upload")
FIRST, LAST = 2005, 2025  # 2005 is only used to build last season's win %

COTS = "https://legacy.baseballprospectus.com/compensation/cots/"
STATSAPI = "https://statsapi.mlb.com/api/v1/"
CENSUS = ("https://www2.census.gov/programs-surveys/popest/datasets/"
          "2020-2023/metro/totals/cbsa-est2023-alldata.csv")

# Cot's page path -> (MLB Stats API team id, abbreviation)
TEAMS = {
    "nl-west/arizona-diamondbacks": (109, "ARI"),
    "al-west/athletics": (133, "ATH"),
    "national-league/atlanta-braves": (144, "ATL"),
    "al-east/baltimore-orioles": (110, "BAL"),
    "al-east/boston-red-sox": (111, "BOS"),
    "national-league-central/chicago-cubs": (112, "CHC"),
    "american-league/chicago-white-sox": (145, "CWS"),
    "national-league-central/cincinnati-reds": (113, "CIN"),
    "american-league/cleveland-guardians": (114, "CLE"),
    "nl-west/colorado-rockies": (115, "COL"),
    "american-league/detroit-tigers": (116, "DET"),
    "al-west/houston-astros": (117, "HOU"),
    "american-league/kansas-city-royals": (118, "KC"),
    "al-west/los-angeles-angels": (108, "LAA"),
    "nl-west/los-angeles-dodgers": (119, "LAD"),
    "national-league/miami-marlins": (146, "MIA"),
    "national-league-central/milwaukee-brewers": (158, "MIL"),
    "american-league/minnesota-twins": (142, "MIN"),
    "national-league/new-york-mets": (121, "NYM"),
    "al-east/new-york-yankees": (147, "NYY"),
    "national-league/philadelphia-phillies": (143, "PHI"),
    "national-league-central/pittsburgh-pirates": (134, "PIT"),
    "nl-west/san-diego-padres": (135, "SD"),
    "nl-west/san-francisco-giants": (137, "SF"),
    "al-west/seattle-mariners": (136, "SEA"),
    "national-league-central/st-louis-cardinals": (138, "STL"),
    "al-east/tampa-bay-rays": (139, "TB"),
    "al-west/texas-rangers": (140, "TEX"),
    "al-east/toronto-blue-jays": (141, "TOR"),
    "national-league/washington-nationals": (120, "WSH"),
}

# Team -> metro area. (abbrev, first season, last season, metro name,
# CBSA code or None, MLB teams sharing that metro in those seasons)
MARKETS = [
    ("ARI", FIRST, LAST, "Phoenix-Mesa-Chandler, AZ", "38060", 1),
    ("ATH", FIRST, 2024, "San Francisco-Oakland-Fremont, CA", "41860", 2),
    ("ATH", 2025, LAST, "Sacramento-Roseville-Folsom, CA", "40900", 1),
    ("ATL", FIRST, LAST, "Atlanta-Sandy Springs-Roswell, GA", "12060", 1),
    ("BAL", FIRST, LAST, "Baltimore-Columbia-Towson, MD", "12580", 1),
    ("BOS", FIRST, LAST, "Boston-Cambridge-Newton, MA-NH", "14460", 1),
    ("CHC", FIRST, LAST, "Chicago-Naperville-Elgin, IL-IN", "16980", 2),
    ("CWS", FIRST, LAST, "Chicago-Naperville-Elgin, IL-IN", "16980", 2),
    ("CIN", FIRST, LAST, "Cincinnati, OH-KY-IN", "17140", 1),
    ("CLE", FIRST, LAST, "Cleveland, OH", "17410", 1),
    ("COL", FIRST, LAST, "Denver-Aurora-Centennial, CO", "19740", 1),
    ("DET", FIRST, LAST, "Detroit-Warren-Dearborn, MI", "19820", 1),
    ("HOU", FIRST, LAST, "Houston-Pasadena-The Woodlands, TX", "26420", 1),
    ("KC", FIRST, LAST, "Kansas City, MO-KS", "28140", 1),
    ("LAA", FIRST, LAST, "Los Angeles-Long Beach-Anaheim, CA", "31080", 2),
    ("LAD", FIRST, LAST, "Los Angeles-Long Beach-Anaheim, CA", "31080", 2),
    ("MIA", FIRST, LAST, "Miami-Fort Lauderdale-West Palm Beach, FL", "33100", 1),
    ("MIL", FIRST, LAST, "Milwaukee-Waukesha, WI", "33340", 1),
    ("MIN", FIRST, LAST, "Minneapolis-St. Paul-Bloomington, MN-WI", "33460", 1),
    ("NYM", FIRST, LAST, "New York-Newark-Jersey City, NY-NJ", "35620", 2),
    ("NYY", FIRST, LAST, "New York-Newark-Jersey City, NY-NJ", "35620", 2),
    ("PHI", FIRST, LAST, "Philadelphia-Camden-Wilmington, PA-NJ-DE-MD", "37980", 1),
    ("PIT", FIRST, LAST, "Pittsburgh, PA", "38300", 1),
    ("SD", FIRST, LAST, "San Diego-Chula Vista-Carlsbad, CA", "41740", 1),
    ("SF", FIRST, 2024, "San Francisco-Oakland-Fremont, CA", "41860", 2),
    ("SF", 2025, LAST, "San Francisco-Oakland-Fremont, CA", "41860", 1),
    ("SEA", FIRST, LAST, "Seattle-Tacoma-Bellevue, WA", "42660", 1),
    ("STL", FIRST, LAST, "St. Louis, MO-IL", "41180", 1),
    ("TB", FIRST, LAST, "Tampa-St. Petersburg-Clearwater, FL", "45300", 1),
    ("TEX", FIRST, LAST, "Dallas-Fort Worth-Arlington, TX", "19100", 1),
    ("TOR", FIRST, LAST, "Toronto CMA, ON (Canada)", None, 1),
    ("WSH", FIRST, LAST, "Washington-Arlington-Alexandria, DC-VA-MD-WV", "47900", 1),
]
TORONTO_CMA_2021 = 6202225  # Statistics Canada, 2021 Census of Population


def fetch(url, path):
    """Download url to path once; later runs reuse the cached copy."""
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=60) as r, open(path, "wb") as f:
            f.write(r.read())
        time.sleep(0.5)
    return path


def money(cell):
    m = re.search(r"\$\s*([\d,]+)", cell)
    return int(m.group(1).replace(",", "")) if m else None


def rank(cell):
    m = re.search(r"\(\s*(\d+)\s*\)", cell)
    return int(m.group(1)) if m else None


def payrolls():
    rows = []
    for page, (team_id, abbrev) in TEAMS.items():
        path = fetch(COTS + page + "/", os.path.join(RAW, "cots", page.split("/")[1] + ".html"))
        s = open(path, encoding="utf-8", errors="ignore").read()
        hit = re.search(r"PAYROLLS", s)
        table = s[s.rfind("<table", 0, hit.start()):s.find("</table>", hit.start())]
        seen = set()
        for tr in re.findall(r"<tr.*?</tr>", table, flags=re.S):
            cells = [html.unescape(re.sub(r"<[^>]+>", "", c)).strip()
                     for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, flags=re.S)]
            if not cells or not re.fullmatch(r"\d{4}", cells[0]):
                continue
            season = int(cells[0])
            if not FIRST <= season <= LAST or season in seen:  # Cot's lists MIL 2020 twice
                continue
            seen.add(season)
            rows.append({"season": season, "team_id": team_id, "team": abbrev,
                         "opening_day_payroll": money(cells[1]),
                         "opening_day_payroll_rank": rank(cells[1])})
    rows.sort(key=lambda r: (r["season"], r["team"]))
    return rows


def standings():
    rows = []
    for season in range(FIRST, LAST + 1):
        teams = json.load(open(fetch(f"{STATSAPI}teams?sportId=1&season={season}",
                                     os.path.join(RAW, "statsapi", f"teams_{season}.json"))))
        names = {t["id"]: t["name"] for t in teams["teams"]}
        league = {t["id"]: t["league"]["name"].split()[0][0] + "L" for t in teams["teams"]}
        st = json.load(open(fetch(
            f"{STATSAPI}standings?leagueId=103,104&season={season}&standingsTypes=regularSeason",
            os.path.join(RAW, "statsapi", f"standings_{season}.json"))))
        post = json.load(open(fetch(
            f"{STATSAPI}schedule?sportId=1&season={season}&gameType=F,D,L,W",
            os.path.join(RAW, "statsapi", f"postseason_{season}.json"))))
        playoff_ids, ws_wins = set(), {}
        for day in post["dates"]:
            for g in day["games"]:
                for side in ("home", "away"):
                    tid = g["teams"][side]["team"]["id"]
                    playoff_ids.add(tid)
                    if g["gameType"] == "W" and g["teams"][side].get("isWinner"):
                        ws_wins[tid] = ws_wins.get(tid, 0) + 1
        ws_winner = max(ws_wins, key=ws_wins.get) if ws_wins else None
        for div in st["records"]:
            for tr in div["teamRecords"]:
                tid = tr["team"]["id"]
                rows.append({"season": season, "team_id": tid, "team_name": names[tid],
                             "league": league[tid], "wins": tr["wins"], "losses": tr["losses"],
                             "games": tr["wins"] + tr["losses"],
                             "division_rank": int(tr["divisionRank"]),
                             "runs_scored": tr["runsScored"], "runs_allowed": tr["runsAllowed"],
                             "made_playoffs": int(tid in playoff_ids),
                             "won_world_series": int(tid == ws_winner)})
    rows.sort(key=lambda r: (r["season"], r["team_id"]))
    return rows


def markets():
    path = fetch(CENSUS, os.path.join(RAW, "census", "cbsa-est2023-alldata.csv"))
    pop = {r["CBSA"]: int(r["ESTIMATESBASE2020"])
           for r in csv.DictReader(open(path, encoding="latin-1"))
           if r["LSAD"] == "Metropolitan Statistical Area"}
    rows = []
    for abbrev, first, last, name, cbsa, n in MARKETS:
        rows.append({"team": abbrev, "first_season": first, "last_season": last,
                     "metro_area": name,
                     "metro_population": pop[cbsa] if cbsa else TORONTO_CMA_2021,
                     "mlb_teams_in_metro": n,
                     "population_source": "Statistics Canada 2021 Census" if cbsa is None
                     else "U.S. Census Bureau, Vintage 2023, April 1 2020 base"})
    return rows


def write(name, rows):
    with open(os.path.join(OUT, name), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"{name}: {len(rows)} rows")


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    write("mlb_payroll_2005_2025.csv", payrolls())
    write("mlb_standings_2005_2025.csv", standings())
    write("mlb_team_markets.csv", markets())
