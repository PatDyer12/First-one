"""
Fills paper_template.html with tables built from the R output files and
renders the PDF with headless Chromium (Playwright).

    python3 build_paper.py
"""
import csv
import os
import shutil
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
CANVAS = os.path.join(HERE, "..", "canvas-upload")
OUTPUT = os.path.join(CANVAS, "output")
PDF = os.path.join(CANVAS, "MLB_Payroll_Wins_First_Draft.pdf")


def read(name):
    with open(os.path.join(OUTPUT, name)) as f:
        return list(csv.DictReader(f))


def stars(p):
    p = float(p)
    return "***" if p < 0.01 else "**" if p < 0.05 else "*" if p < 0.10 else ""


def coef_cells(rows, model, term, digits=4):
    for r in rows:
        if r["model"] == model and r["term"] == term:
            est = f"{float(r['estimate']):.{digits}f}{stars(r['p_value'])}".replace("-", "&minus;")
            se = f"({float(r['std_error']):.{digits}f})"
            return est, se
    return "", ""


def regression_table(coefs, fits, models, terms, extra_rows=(), digits=4):
    head = "".join(f"<th>{label}</th>" for _, label in models)
    body = []
    for term, label in terms:
        cells = [coef_cells(coefs, m, term, digits) for m, _ in models]
        body.append(f"<tr><td class='lbl'>{label}</td>" +
                    "".join(f"<td>{c[0]}</td>" for c in cells) + "</tr>")
        body.append("<tr class='se'><td></td>" +
                    "".join(f"<td>{c[1]}</td>" for c in cells) + "</tr>")
    for label, values in extra_rows:
        body.append(f"<tr class='rule'><td class='lbl'>{label}</td>" +
                    "".join(f"<td>{v}</td>" for v in values) + "</tr>")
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
    rows = read("table1_summary_stats.csv")
    fmt = {"Opening-day payroll ($ millions)": "{:.1f}", "Wins (per 162 games)": "{:.1f}",
           "Market population per team (millions)": "{:.2f}"}
    out = ["<table class='sum'><thead><tr><th>Variable</th><th>N</th><th>Mean</th>"
           "<th>Std. dev.</th><th>Min</th><th>Max</th></tr></thead><tbody>"]
    for r in rows:
        name = r[""]
        f = fmt.get(name, "{:.3f}")
        out.append(f"<tr><td class='lbl'>{name}</td><td>{float(r['N']):.0f}</td>" +
                   "".join(f"<td>{f.format(float(r[k]))}</td>" for k in ("Mean", "SD", "Min", "Max")) +
                   "</tr>")
    out.append("</tbody></table>")
    return "".join(out)


def robustness_table():
    rob = read("robustness_checks.csv")
    coefs = read("regression_coefficients.csv")
    rfit = {r["model"]: r for r in read("robustness_fit.csv")}
    base = {r["model"]: r for r in read("regression_fit.csv")}

    def pick(check, term):
        for r in rob:
            if r["check"] == check and r["term"] == term:
                return r
    def row(label, r, n, r2, note):
        return (f"<tr><td class='lbl'>{label}</td><td>{float(r['estimate']):.4f}{stars(r['p_value'])}</td>"
                f"<td>{float(r['std_error']):.4f}</td><td>{float(r['p_value']):.3f}</td>"
                f"<td>{n}</td><td>{r2}</td><td class='note'>{note}</td></tr>")
    m3 = next(c for c in coefs if c["model"] == "(3)" and c["term"] == "rel_payroll")
    metro = pick("(c) Model 3 with total metro pop.", "I(metro_population/1e+06)")
    inter = pick("(a) Model 4, team-clustered SE", "rel_payroll:recent")
    rows = [
        row("Baseline: Model 3, conventional SEs", m3, 600, f"{float(base['(3)']['r2']):.3f}",
            "Main specification (Table 3, column 3)"),
        row("(a) Model 3, SEs clustered by team", pick("(a) Model 3, team-clustered SE", "rel_payroll"),
            600, f"{float(base['(3)']['r2']):.3f}",
            "Payroll &times; recent in Model 4 with clustered SEs: "
            f"{float(inter['estimate']):.4f} (SE {float(inter['std_error']):.4f}, p = {float(inter['p_value']):.2f})"),
        row("(b) Model 3, dropping 2020 and 2021", pick("(b) Model 3 without 2020-2021", "rel_payroll"),
            int(float(rfit["(b)"]["n"])), f"{float(rfit['(b)']['r2']):.3f}",
            "Removes the 60-game season and the season whose lag is from it"),
        row("(c) Model 3, total metro population", pick("(c) Model 3 with total metro pop.", "rel_payroll"),
            int(float(rfit["(c)"]["n"])), f"{float(rfit['(c)']['r2']):.3f}",
            f"Metro population coefficient: {float(metro['estimate']):.5f} "
            f"(SE {float(metro['std_error']):.5f}, p = {float(metro['p_value']):.2f})"),
        row("(d) Model 3 with season dummies", pick("(d) Model 3 with season dummies", "rel_payroll"),
            int(float(rfit["(d)"]["n"])), f"{float(rfit['(d)']['r2']):.3f}",
            "19 season dummies added (not reported)"),
    ]
    return ("<table class='rob'><thead><tr><th>Specification</th><th>Relative payroll coef.</th>"
            "<th>Std. error</th><th>p-value</th><th>N</th><th>R&sup2;</th><th>Notes</th></tr></thead>"
            f"<tbody>{''.join(rows)}</tbody></table>")


def main():
    coefs = read("regression_coefficients.csv")
    fits = read("regression_fit.csv")
    main_table = regression_table(
        coefs, fits,
        [("(1)", "(1)"), ("(2)", "(2)"), ("(3)", "(3)"), ("(4)", "(4)")],
        [("rel_payroll", "Relative payroll"),
         ("market_pop", "Market population per team (millions)"),
         ("lag_win_pct", "Last season&rsquo;s winning %"),
         ("recent", "Recent era (2016&ndash;2025)"),
         ("rel_payroll:recent", "Relative payroll &times; Recent era"),
         ("(Intercept)", "Constant")])
    market_table = regression_table(
        coefs, fits,
        [("Market only", "(A) Win %"), ("Payroll on market", "(B) Relative payroll"),
         ("(5) LPM", "(C) Made playoffs")],
        [("rel_payroll", "Relative payroll"),
         ("market_pop", "Market population per team (millions)"),
         ("lag_win_pct", "Last season&rsquo;s winning %"),
         ("(Intercept)", "Constant")],
        extra_rows=[("Season dummies", ["No", "No", "Yes"])])

    html = open(os.path.join(HERE, "paper_template.html")).read()
    for key, value in {"{{T_SUMMARY}}": summary_table(), "{{T_MAIN}}": main_table,
                       "{{T_MARKET}}": market_table, "{{T_ROBUST}}": robustness_table()}.items():
        assert key in html, key
        html = html.replace(key, value)
    for fig in ("figure1_payroll_trends.png", "figure2_scatter.png", "figure3_corr_by_season.png"):
        shutil.copy(os.path.join(OUTPUT, fig), os.path.join(HERE, fig))
    out_html = os.path.join(HERE, "paper.html")
    open(out_html, "w").write(html)
    subprocess.run(["node", os.path.join(HERE, "render_pdf.js"), out_html, PDF], check=True)
    print("wrote", PDF)


if __name__ == "__main__":
    main()
