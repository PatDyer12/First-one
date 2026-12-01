# ECON 385 term project: first draft

**Has Money Started Buying More Wins? The Changing Payroll–Winning Link in MLB, 1988–2025**

Follows the design in the Stage 2 Data Verification submission (Lahman + Spotrac, 1988–2025, era comparisons).

## What to upload to Canvas

Everything is in `canvas-upload/`:

| File | Canvas item |
|---|---|
| `MLB_Payroll_Wins_First_Draft.pdf` | 1. Research paper (PDF) |
| `mlb_payroll_analysis.R` | 2. R script (cleans, merges, analyzes, makes every table and figure) |
| `lahman_Teams.csv`, `lahman_Salaries.csv`, `lahman_readme2025.txt` | 3. Original data: Lahman Database, 2025 release (unmodified) |
| `spotrac_payroll_2011_2018.csv`, `spotrac_payroll_2019_2025.csv` | 3. Original data: Spotrac payrolls (unmodified) |
| `census_cbsa_est2021_alldata.csv` | 3. Original data: Census metro populations (unmodified) |
| `market_size.csv` | 3. Franchise → metro crosswalk (plus StatCan populations for Toronto and Montréal) |
| `cots_payroll_check.csv` | 3. Cot's payrolls, used only for the verification checks |
| `Dyer_ECON385_First_Draft_Code_and_Data.zip` | Everything above (except the PDF) in one file, plus the `output/` folder |

`output/` is created by the R script. It holds the two cleaned analysis datasets (`mlb_team_seasons_1988_2025.csv`, `mlb_season_summary_1988_2025.csv`) and every table and figure in the paper.

## Reproducing the results

1. Put the R script and the data files in one folder.
2. In RStudio: Session > Set Working Directory > To Source File Location.
3. `install.packages(c("sandwich", "lmtest"))` (only needed for the clustered standard errors).
4. Run the whole script.

## Other folders (not for Canvas)

- `data_collection/collect_data.py`: downloads every original file and builds `market_size.csv` and `cots_payroll_check.csv`.
- `paper_source/`: the paper's HTML source. `build_paper.py` fills in the tables from the R output and renders the PDF.
