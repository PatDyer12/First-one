"""
Fills paper_template.html with tables built from the R output files and
renders the PDF with headless Chromium (Playwright).

    python3 build_paper.py      (run the R script first)
"""
import csv
import os
import shutil
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
CANVAS = os.path.join(HERE, "..", "canvas-upload")
OUTPUT = os.path.join(CANVAS, "output")
PDF = os.path.join(CANVAS, "MLB_Payroll_Wins_First_Draft.pdf")
FIGURES = ("figure1_corr_by_season.png", "figure2_era_slopes.png",
           "figure3_inequality_balance.png")


def read(name):
    with open(os.path.join(OUTPUT, name)) as f:
        return list(csv.DictReader(f))


def num(x, digits):
    return f"{float(x):.{digits}f}".replace("-", "&minus;")


def stars(p):
    p = float(p)
    return "***" if p < 0.01 else "**" if p < 0.05 else "*" if p < 0.10 else ""


def pval(p):
    p = float(p)
    return "&lt; 0.001" if p < 0.001 else f"{p:.3f}"


def table(head, rows, cls=""):
    th = "".join(f"<th>{h}</th>" for h in head)
    body = "".join("<tr>" + "".join(f"<td{' class=lbl' if i == 0 else ''}>{c}</td>"
                                    for i, c in enumerate(r)) + "</tr>" for r in rows)
    return f"<table class='{cls}'><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table>"


def regression_table(coefs, fits, models, terms, extra_rows=(), digits=4):
    def cell(model, term):
        for r in coefs:
            if r["model"] == model and r["term"] == term:
                return num(r["estimate"], digits) + stars(r["p_value"]), f"({num(r['std_error'], digits)})"
        return "", ""
    head = "".join(f"<th>{label}</th>" for _, label in models)
    body = []
    for term, label in terms:
        cells = [cell(m, term) for m, _ in models]
        body.append(f"<tr><td class='lbl'>{label}</td>" + "".join(f"<td>{c[0]}</td>" for c in cells) + "</tr>")
        body.append("<tr class='se'><td></td>" + "".join(f"<td>{c[1]}</td>" for c in cells) + "</tr>")
    for i, (label, values) in enumerate(extra_rows):
        cls = " class='rule'" if i == 0 else ""
        body.append(f"<tr{cls}><td class='lbl'>{label}</td>" + "".join(f"<td>{v}</td>" for v in values) + "</tr>")
    fit = {r["model"]: r for r in fits}
    stats = [("Observations", "n", "{:.0f}"), ("R&sup2;", "r2", "{:.3f}"),
             ("Adjusted R&sup2;", "adj_r2", "{:.3f}"), ("F-statistic", "f_stat", "{:.1f}"),
             ("Residual std. error", "resid_se", "{:.4f}")]
    for i, (label, key, fmt) in enumerate(stats):
        cls = " class='rule'" if i == 0 and not extra_rows else ""
        body.append(f"<tr{cls}><td class='lbl'>{label}</td>" +
                    "".join(f"<td>{fmt.format(float(fit[m][key]))}</td>" for m, _ in models) + "</tr>")
    return (f"<table class='reg'><thead><tr><th></th>{head}</tr></thead>"
            f"<tbody>{''.join(body)}</tbody></table>")


def summary_table():
    rows = []
    for r in read("table1_summary_stats.csv"):
        d = 1 if "Payroll ($" in r[""] else 2 if "Metro" in r[""] else 3
        rows.append([r[""], f"{float(r['N']):.0f}"] + [f"{float(r[k]):.{d}f}" for k in ("Mean", "SD", "Min", "Max")])
    return table(["Variable", "N", "Mean", "Std. dev.", "Min", "Max"], rows, "sum")


def categorical_table():
    rows = []
    for r in read("table2_categorical.csv"):
        share = "" if r["share"] in ("", "NA") else f"{float(r['share']) * 100:.1f}%"
        rows.append([r["variable"], r["category"], r["count"], share])
    return table(["Variable", "Category", "Count", "Share"], rows, "cat")


def era_table():
    rows = []
    for r in read("table3_era_summary.csv"):
        rows.append([r["era"].replace("-", "&ndash;"), r["seasons"], r["obs"], f"{float(r['sd_rel_payroll']):.2f}",
                     f"{float(r['corr']):.2f}", f"{float(r['slope']):.3f}",
                     f"{float(r['slope']) * 162:.1f}",
                     f"{float(r['playoff_rate_top10']) * 100:.0f}%",
                     f"{float(r['playoff_rate_others']) * 100:.0f}%"])
    return table(["Era", "Seasons", "Obs.", "SD of rel. payroll", "Corr.(rel. payroll, win %)",
                  "Slope (win % per +1.0)", "Slope in wins", "Playoff rate: top-10 payroll",
                  "Playoff rate: others"], rows, "era")


def verify_table():
    rows = [[r["check"], r["n"], f"{float(r['correlation']):.3f}",
             f"{float(r['median_abs_pct_diff']):.1f}%"] for r in read("verification_checks.csv")]
    return table(["Comparison", "N", "Correlation", "Median absolute difference"], rows, "ver")


def slopes_table():
    s = read("era_slopes.csv")
    get = lambda model, era: next(r for r in s if r["model"] == model and r["era"] == era)
    rows = []
    for era in ("1988-94", "1995-2002", "2003-11", "2012-21", "2022-25"):
        a, c, l = get("(3)", era), get("(3) clustered", era), get("(5) LPM", era)
        rows.append([era.replace("-", "&ndash;"),
                     f"{num(a['slope'], 4)} ({num(a['se'], 4)})",
                     f"{num(a['wins'], 1)} [{num(a['wins_ci_low'], 1)}, {num(a['wins_ci_high'], 1)}]",
                     f"{num(c['se'], 4)}",
                     f"{num(float(l['slope']) * 100, 1)} ({num(float(l['se']) * 100, 1)})"])
    return table(["Era", "Model 3 slope (SE)", "Wins per +1.0 [95% CI]",
                  "Clustered SE", "Model 5: playoff prob., pp (SE)"], rows, "slopes")


def tests_table():
    h0 = ["&delta;<sub>1995&ndash;2002</sub> = &delta;<sub>2003&ndash;11</sub> = &delta;<sub>2012&ndash;21</sub> = &delta;<sub>2022&ndash;25</sub> = 0",
          "&delta;<sub>1995&ndash;2002</sub> = &delta;<sub>2003&ndash;11</sub> = &delta;<sub>2012&ndash;21</sub> = &delta;<sub>2022&ndash;25</sub>",
          "&delta;<sub>2022&ndash;25</sub> = &delta;<sub>2012&ndash;21</sub>",
          "&beta;<sub>3</sub> = 0 (Model 4)"]
    rows = []
    for r, h in zip(read("hypothesis_tests.csv"), h0):
        kind = "F" if "(F)" in r["test"] else "t"
        rows.append([r["test"].replace(" (F)", "").replace(" (t)", "").replace("-", "&ndash;"), h,
                     f"{kind} = {float(r['statistic']):.2f}", r["df"], pval(r["p_value"])])
    return table(["Question", "Null hypothesis", "Statistic", "df", "p-value"], rows, "tests")


def robust_table():
    rows = []
    for r in read("robustness_checks.csv"):
        eq = "&mdash;" if r["equal_slopes_p"] in ("", "NA") else pval(r["equal_slopes_p"])
        rows.append([r["check"], num(r["trend_coef"], 4) + stars(r["trend_p"]),
                     num(r["trend_se"], 4), pval(r["trend_p"]), eq, r["n"]])
    return table(["Specification", "Payroll &times; trend coef.", "Std. error", "p-value",
                  "Equal era slopes: p-value", "N"], rows, "rob")


def main():
    coefs = read("regression_coefficients.csv")
    fits = read("regression_fit.csv")
    main_table = regression_table(
        coefs, fits,
        [("(1)", "(1)"), ("(2)", "(2)"), ("(3)", "(3)"), ("(4)", "(4)")],
        [("rel_payroll", "Relative payroll"),
         ("rel_payroll:era1995-2002", "Rel. payroll &times; 1995&ndash;2002"),
         ("rel_payroll:era2003-11", "Rel. payroll &times; 2003&ndash;11"),
         ("rel_payroll:era2012-21", "Rel. payroll &times; 2012&ndash;21"),
         ("rel_payroll:era2022-25", "Rel. payroll &times; 2022&ndash;25"),
         ("rel_payroll:trend10", "Rel. payroll &times; trend (decades)"),
         ("era1995-2002", "Era: 1995&ndash;2002"),
         ("era2003-11", "Era: 2003&ndash;11"),
         ("era2012-21", "Era: 2012&ndash;21"),
         ("era2022-25", "Era: 2022&ndash;25"),
         ("trend10", "Trend (decades since 1988)"),
         ("prior_win_pct", "Last season&rsquo;s winning %"),
         ("metro_pop_m", "Metro population (millions)"),
         ("shared_market", "Shared market"),
         ("(Intercept)", "Constant")])
    second_table = regression_table(
        coefs, fits,
        [("(6) Concentration", "(6) Win %, 1988&ndash;2016"),
         ("S1", "(S1) Season slope"), ("S2", "(S2) Noll&ndash;Scully")],
        [("rel_payroll", "Relative payroll"),
         ("top_player_share", "Top player&rsquo;s share of payroll"),
         ("prior_win_pct", "Last season&rsquo;s winning %"),
         ("metro_pop_m", "Metro population (millions)"),
         ("shared_market", "Shared market"),
         ("trend10", "Trend (decades since 1988)"),
         ("payroll_cv", "Payroll coefficient of variation"),
         ("(Intercept)", "Constant")],
        extra_rows=[("Unit of observation", ["Team-season", "Season", "Season"])])

    html = open(os.path.join(HERE, "paper_template.html")).read()
    tables = {"{{T_SUMMARY}}": summary_table(), "{{T_CATEG}}": categorical_table(),
              "{{T_ERA}}": era_table(), "{{T_VERIFY}}": verify_table(),
              "{{T_MAIN}}": main_table, "{{T_SLOPES}}": slopes_table(),
              "{{T_TESTS}}": tests_table(), "{{T_ROBUST}}": robust_table(),
              "{{T_SECOND}}": second_table}
    for key, value in tables.items():
        assert key in html, key
        html = html.replace(key, value)
    for fig in FIGURES:
        shutil.copy(os.path.join(OUTPUT, fig), os.path.join(HERE, fig))
    out_html = os.path.join(HERE, "paper.html")
    open(out_html, "w").write(html)
    subprocess.run(["node", os.path.join(HERE, "render_pdf.js"), out_html, PDF], check=True)
    print("wrote", PDF)


if __name__ == "__main__":
    main()
