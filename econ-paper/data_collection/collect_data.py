"""
Downloads every original data file used in the project into ../canvas-upload
and writes the two small hand-built files (market_size.csv, cots_payroll_check.csv).

This is a convenience script that documents where each file came from. The R
script does all cleaning, merging, and analysis starting from these files.

    python3 collect_data.py

Files written to ../canvas-upload
  lahman_Teams.csv, lahman_Salaries.csv, lahman_readme2025.txt
      SABR Lahman Baseball Database, 1871-2025 release (December 10, 2025),
      unmodified, via the mirror https://github.com/cbwinslow/lahman-database-csv
  spotrac_payroll_2011_2018.csv, spotrac_payroll_2019_2025.csv
      Spotrac end-of-season team payrolls, as compiled in
      https://github.com/jasonbhorne/mlb-payroll (pipeline/ folder), unmodified
  census_cbsa_est2021_alldata.csv
      U.S. Census Bureau, Vintage 2021 metro/micro population estimates
      (2020 delineations). ESTIMATESBASE2020 = April 1, 2020 population.
  market_size.csv
      Hand-built crosswalk: franchise + location -> Census CBSA code, or the
      Statistics Canada 2021 Census population for Toronto and Montreal.
  cots_payroll_check.csv
      Opening-day and year-end payrolls from Cot's Baseball Contracts team
      pages (2000-2025), used only to cross-check the Lahman and Spotrac data.
"""
import csv
import html
import os
import re
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "raw")
OUT = os.path.join(HERE, "..", "canvas-upload")

LAHMAN = "https://raw.githubusercontent.com/cbwinslow/lahman-database-csv/main/data/"
SPOTRAC = "https://raw.githubusercontent.com/jasonbhorne/mlb-payroll/main/pipeline/"
CENSUS = ("https://www2.census.gov/programs-surveys/popest/datasets/"
          "2020-2021/metro/totals/cbsa-est2021-alldata.csv")
COTS = "https://legacy.baseballprospectus.com/compensation/cots/"

DOWNLOADS = {
    "lahman_Teams.csv": LAHMAN + "Teams.csv",
    "lahman_Salaries.csv": LAHMAN + "Salaries.csv",
    "lahman_readme2025.txt": LAHMAN + "readme2025.txt",
    "spotrac_payroll_2011_2018.csv": SPOTRAC + "payroll_2011_2018.csv",
    "spotrac_payroll_2019_2025.csv": SPOTRAC + "payroll_2019_2025.csv",
    "census_cbsa_est2021_alldata.csv": CENSUS,
}

# Statistics Canada, 2021 Census, population of census metropolitan areas
# (The Daily, Feb. 9, 2022, table t002a).
TORONTO_CMA_2021 = 6202225
MONTREAL_CMA_2021 = 4291732

# Lahman franchID, location, first season, last season, metro area,
# CBSA code (2020 delineation) or Canadian population, MLB teams in metro
MARKETS = [
    ("ANA", "Anaheim", 1987, 2025, "Los Angeles-Long Beach-Anaheim, CA", "31080", None, 2),
    ("ARI", "Phoenix", 1998, 2025, "Phoenix-Mesa-Chandler, AZ", "38060", None, 1),
    ("ATL", "Atlanta", 1987, 2025, "Atlanta-Sandy Springs-Alpharetta, GA", "12060", None, 1),
    ("BAL", "Baltimore", 1987, 2025, "Baltimore-Columbia-Towson, MD", "12580", None, 1),
    ("BOS", "Boston", 1987, 2025, "Boston-Cambridge-Newton, MA-NH", "14460", None, 1),
    ("CHC", "Chicago", 1987, 2025, "Chicago-Naperville-Elgin, IL-IN-WI", "16980", None, 2),
    ("CHW", "Chicago", 1987, 2025, "Chicago-Naperville-Elgin, IL-IN-WI", "16980", None, 2),
    ("CIN", "Cincinnati", 1987, 2025, "Cincinnati, OH-KY-IN", "17140", None, 1),
    ("CLE", "Cleveland", 1987, 2025, "Cleveland-Elyria, OH", "17460", None, 1),
    ("COL", "Denver", 1993, 2025, "Denver-Aurora-Lakewood, CO", "19740", None, 1),
    ("DET", "Detroit", 1987, 2025, "Detroit-Warren-Dearborn, MI", "19820", None, 1),
    ("FLA", "Miami", 1993, 2025, "Miami-Fort Lauderdale-Pompano Beach, FL", "33100", None, 1),
    ("HOU", "Houston", 1987, 2025, "Houston-The Woodlands-Sugar Land, TX", "26420", None, 1),
    ("KCR", "Kansas City", 1987, 2025, "Kansas City, MO-KS", "28140", None, 1),
    ("LAD", "Los Angeles", 1987, 2025, "Los Angeles-Long Beach-Anaheim, CA", "31080", None, 2),
    ("MIL", "Milwaukee", 1987, 2025, "Milwaukee-Waukesha, WI", "33340", None, 1),
    ("MIN", "Minneapolis", 1987, 2025, "Minneapolis-St. Paul-Bloomington, MN-WI", "33460", None, 1),
    ("NYM", "New York", 1987, 2025, "New York-Newark-Jersey City, NY-NJ-PA", "35620", None, 2),
    ("NYY", "New York", 1987, 2025, "New York-Newark-Jersey City, NY-NJ-PA", "35620", None, 2),
    ("OAK", "Oakland", 1987, 2024, "San Francisco-Oakland-Berkeley, CA", "41860", None, 2),
    ("OAK", "Sacramento", 2025, 2025, "Sacramento-Roseville-Folsom, CA", "40900", None, 1),
    ("PHI", "Philadelphia", 1987, 2025, "Philadelphia-Camden-Wilmington, PA-NJ-DE-MD", "37980", None, 1),
    ("PIT", "Pittsburgh", 1987, 2025, "Pittsburgh, PA", "38300", None, 1),
    ("SDP", "San Diego", 1987, 2025, "San Diego-Chula Vista-Carlsbad, CA", "41740", None, 1),
    ("SEA", "Seattle", 1987, 2025, "Seattle-Tacoma-Bellevue, WA", "42660", None, 1),
    ("SFG", "San Francisco", 1987, 2024, "San Francisco-Oakland-Berkeley, CA", "41860", None, 2),
    ("SFG", "San Francisco", 2025, 2025, "San Francisco-Oakland-Berkeley, CA", "41860", None, 1),
    ("STL", "St. Louis", 1987, 2025, "St. Louis, MO-IL", "41180", None, 1),
    ("TBD", "Tampa Bay", 1998, 2025, "Tampa-St. Petersburg-Clearwater, FL", "45300", None, 1),
    ("TEX", "Arlington", 1987, 2025, "Dallas-Fort Worth-Arlington, TX", "19100", None, 1),
    ("TOR", "Toronto", 1987, 2025, "Toronto CMA, ON", "", TORONTO_CMA_2021, 1),
    ("WSN", "Montreal", 1987, 2004, "Montreal CMA, QC", "", MONTREAL_CMA_2021, 1),
    ("WSN", "Washington", 2005, 2025, "Washington-Arlington-Alexandria, DC-VA-MD-WV", "47900", None, 1),
]

# Cot's team page -> Lahman franchID
COTS_PAGES = {
    "nl-west/arizona-diamondbacks": "ARI", "al-west/athletics": "OAK",
    "national-league/atlanta-braves": "ATL", "al-east/baltimore-orioles": "BAL",
    "al-east/boston-red-sox": "BOS", "national-league-central/chicago-cubs": "CHC",
    "american-league/chicago-white-sox": "CHW", "national-league-central/cincinnati-reds": "CIN",
    "american-league/cleveland-guardians": "CLE", "nl-west/colorado-rockies": "COL",
    "american-league/detroit-tigers": "DET", "al-west/houston-astros": "HOU",
    "american-league/kansas-city-royals": "KCR", "al-west/los-angeles-angels": "ANA",
    "nl-west/los-angeles-dodgers": "LAD", "national-league/miami-marlins": "FLA",
    "national-league-central/milwaukee-brewers": "MIL", "american-league/minnesota-twins": "MIN",
    "national-league/new-york-mets": "NYM", "al-east/new-york-yankees": "NYY",
    "national-league/philadelphia-phillies": "PHI", "national-league-central/pittsburgh-pirates": "PIT",
    "nl-west/san-diego-padres": "SDP", "nl-west/san-francisco-giants": "SFG",
    "al-west/seattle-mariners": "SEA", "national-league-central/st-louis-cardinals": "STL",
    "al-east/tampa-bay-rays": "TBD", "al-west/texas-rangers": "TEX",
    "al-east/toronto-blue-jays": "TOR", "national-league/washington-nationals": "WSN",
}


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
    return int(m.group(1).replace(",", "")) if m else ""


def cots_payrolls():
    rows = []
    for page, franch in COTS_PAGES.items():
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
            if not 2000 <= season <= 2025 or season in seen:  # Cot's lists MIL 2020 twice
                continue
            seen.add(season)
            rows.append({"season": season, "franchID": franch,
                         "cots_opening_day_payroll": money(cells[1]),
                         "cots_year_end_payroll": money(cells[2])})
    rows.sort(key=lambda r: (r["season"], r["franchID"]))
    return rows


def write(name, rows):
    with open(os.path.join(OUT, name), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"{name}: {len(rows)} rows")


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    for name, url in DOWNLOADS.items():
        dest = os.path.join(OUT, name)
        if not os.path.exists(dest):
            fetch(url, dest)
        print(f"{name}: {os.path.getsize(dest):,} bytes")
    write("market_size.csv", [
        {"franchID": f, "location": loc, "first_season": a, "last_season": b,
         "metro_area": area, "cbsa_code": code,
         "canada_cma_pop_2021": pop if pop else "", "mlb_teams_in_metro": n,
         "population_source": ("Statistics Canada, 2021 Census (CMA)" if pop
                               else "U.S. Census Bureau, Vintage 2021, April 1 2020 base")}
        for f, loc, a, b, area, code, pop, n in MARKETS])
    write("cots_payroll_check.csv", cots_payrolls())
