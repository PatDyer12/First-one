# Econometrics term project: first draft

**Does Money Buy Wins? Team Payroll, Market Size, and the MLB Salary Cap Debate, 2006–2025**

## What to upload to Canvas

Everything is in `canvas-upload/`:

| File | Canvas item |
|---|---|
| `MLB_Payroll_Wins_First_Draft.pdf` | 1. Research paper (PDF) |
| `mlb_payroll_analysis.R` | 2. R script |
| `mlb_payroll_2005_2025.csv` | 3. Dataset: opening-day payrolls (Cot's Baseball Contracts) |
| `mlb_standings_2005_2025.csv` | 3. Dataset: standings and playoff teams (MLB Stats API) |
| `mlb_team_markets.csv` | 3. Dataset: metro-area populations (Census Bureau / Statistics Canada) |

The `output/` folder is created by the R script (tables as CSV, figures as PNG). It doesn't need to be uploaded.

## Reproducing the results

1. Put the R script and the three CSVs in one folder.
2. In RStudio: Session > Set Working Directory > To Source File Location.
3. `install.packages(c("sandwich", "lmtest"))` (only needed for the clustered standard errors).
4. Run the whole script. Every number in the paper comes from its output.

## Other folders (not for Canvas)

- `data_collection/collect_data.py`: downloads the raw source data and builds the three CSVs, showing exactly where every number came from. Raw downloads are cached in `data_collection/raw/` (not committed).
- `paper_source/`: the paper's HTML source. `build_paper.py` fills in the tables from the R output and renders the PDF.
