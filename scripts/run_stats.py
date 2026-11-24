"""
Statistics on the final full-study samples. Reports numbers only, without interpretation.

Inputs (from scripts/summarize_results.py --pilot full):
    full/per_file.csv        one row per file: group, loc, bandit_counted, codeql_counted,
                             both_counted (cross-tool duplicates merged)
    full/findings_long.csv   one row per finding: counted, duplicate, cwes_analysis
    full/aidev_files/sample_index.csv   agent per AIDev file

Usage (from the project root):
    py -3.12 -I -B scripts/run_stats.py --full full
Writes full/STATS.md, full/stats_file_level.csv and full/stats_results.json (the same results, unrounded,
for the paper figures and tables).

Conventions:
    Group coding: agentic = 1, autocomplete = 0. Odds ratios are odds(agentic) / odds(autocomplete).
    alpha = 0.05, two-sided tests, 95% confidence intervals.
"""
import argparse
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats
from scipy.stats.contingency import odds_ratio
from statsmodels.stats.multitest import multipletests

ALPHA = 0.05
SEED = 42
N_BOOT = 10_000
N_PERM = 10_000
GROUP_LABEL = {"aidev": "Agentic (AIDev)", "fu": "Autocomplete (Fu)"}

# CWE families, defined by theme before looking at the group split. The top 5 by number of files
# (both groups together) are reported separately and the rest are pooled as "Other".
FAMILIES = {
    "Command and code injection": {"CWE-78", "CWE-89", "CWE-94"},
    "Weak randomness": {"CWE-330"},
    "Sensitive information exposure": {"CWE-209", "CWE-215", "CWE-312", "CWE-315", "CWE-359", "CWE-489", "CWE-497", "CWE-532"},
    "Uncontrolled resource consumption": {"CWE-400"},
    "Improper exception handling": {"CWE-703"},
    "Untrusted download or deserialization": {"CWE-494", "CWE-502"},
    "Hard-coded credentials": {"CWE-259"},
    "Input validation and path handling": {"CWE-20", "CWE-22"},
    "Insecure temporary files": {"CWE-377"},
    "Binding to all interfaces": {"CWE-605"},
}
TOP_K = 5


def fmt_p(p):
    if p is None or (isinstance(p, float) and math.isnan(p)):
        return "n/a"
    return "<0.0001" if p < 0.0001 else f"{p:.4f}"


def fmt_ci(lo, hi, digits=2):
    if lo is None or hi is None:
        return "n/a"
    f = lambda v: "∞" if np.isinf(v) else f"{v:.{digits}f}"
    return f"[{f(lo)}, {f(hi)}]"


def md(df):
    cols = [str(c) for c in df.columns]
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    for row in df.itertuples(index=False):
        lines.append("| " + " | ".join("" if (isinstance(v, float) and math.isnan(v)) else str(v) for v in row) + " |")
    return "\n".join(lines)


def two_by_two(d, outcome):
    """Rows: agentic, autocomplete. Columns: with outcome, without."""
    a = d[d["agentic"] == 1][outcome]
    f = d[d["agentic"] == 0][outcome]
    return np.array([[int(a.sum()), int((~a).sum())], [int(f.sum()), int((~f).sum())]])


def sample_or(t):
    """Sample odds ratio with Woolf (log) 95% CI; Haldane-Anscombe +0.5 if any cell is zero."""
    t = t.astype(float)
    corrected = (t == 0).any()
    if corrected:
        t = t + 0.5
    (a, b), (c, d) = t
    or_ = (a * d) / (b * c)
    se = math.sqrt(1 / a + 1 / b + 1 / c + 1 / d)
    z = stats.norm.ppf(0.975)
    return or_, math.exp(math.log(or_) - z * se), math.exp(math.log(or_) + z * se), corrected


def main_test(d, outcome):
    t = two_by_two(d, outcome)
    chi2, p_chi, dof, expected = stats.chi2_contingency(t, correction=False)
    if (expected < 5).any():
        test, stat = "Fisher's exact", None
        _, p = stats.fisher_exact(t)
    else:
        test, stat, p = "Pearson chi-square (no continuity correction)", chi2, p_chi
    or_, lo, hi, corrected = sample_or(t)
    return {"table": t, "test": test, "stat": stat, "p": p, "min_expected": expected.min(),
            "or": or_, "lo": lo, "hi": hi, "haldane": corrected}


def logistic(d, outcome):
    y = d[outcome].astype(int)
    X = sm.add_constant(pd.DataFrame({"agentic": d["agentic"], "log_lines": np.log(d["loc"])}))
    try:
        res = sm.Logit(y, X).fit(disp=0, maxiter=200)
        ci = res.conf_int(alpha=ALPHA)
        return {"aor": math.exp(res.params["agentic"]), "lo": math.exp(ci.loc["agentic", 0]), "hi": math.exp(ci.loc["agentic", 1]),
                "p": res.pvalues["agentic"], "z": res.tvalues["agentic"],
                "b_loglines": res.params["log_lines"], "p_loglines": res.pvalues["log_lines"],
                "converged": res.mle_retvals.get("converged", True), "n": int(res.nobs), "note": ""}
    except Exception as e:      # e.g. perfect separation
        return {"aor": float("nan"), "lo": None, "hi": None, "p": float("nan"), "z": float("nan"), "b_loglines": float("nan"),
                "p_loglines": float("nan"), "converged": False, "n": len(d), "note": f"not estimable: {type(e).__name__}"}


def rank_biserial(x, y):
    u = stats.mannwhitneyu(x, y, alternative="two-sided", method="asymptotic").statistic
    return 2 * u / (len(x) * len(y)) - 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--full", default="full")
    args = ap.parse_args()
    p = Path(args.full)

    per = pd.read_csv(p / "per_file.csv")
    find = pd.read_csv(p / "findings_long.csv", keep_default_na=False)
    agents = pd.read_csv(p / "aidev_files" / "sample_index.csv")[["file", "agent"]]

    d = per.copy()
    d["agentic"] = (d["group"] == "aidev").astype(int)
    d["any_finding"] = d["both_counted"] > 0
    d["any_bandit"] = d["bandit_counted"] > 0
    d["any_codeql"] = d["codeql_counted"] > 0
    d["rate_per_kloc"] = d["both_counted"] / d["loc"] * 1000
    d = d.merge(agents, on="file", how="left")
    d["agent"] = d["agent"].where(d["group"] == "aidev", "(autocomplete)")

    # CWE families per file (counted findings, duplicates merged, CWE for analysis)
    counted = find[(find["counted"].astype(str) == "True") & (find["duplicate"].astype(str) != "True")].copy()
    cwe_to_family = {c: fam for fam, cs in FAMILIES.items() for c in cs}
    fam_of = []
    for _, r in counted.iterrows():
        cwes = [c for c in str(r["cwes_analysis"]).split(";") if c]
        fams = {cwe_to_family.get(c, "Unmapped") for c in cwes} or {"Unmapped"}
        if len(fams) != 1:
            raise SystemExit(f"Finding spans several families: {r['file']} {r['rule']} {cwes}")
        fam_of.append(fams.pop())
    counted["family"] = fam_of
    if (counted["family"] == "Unmapped").any():
        raise SystemExit(f"Unmapped CWEs: {sorted(set(counted.loc[counted['family'] == 'Unmapped', 'cwes_analysis']))}")
    files_by_family = counted.groupby("family").apply(lambda x: set(zip(x["group"], x["file"])), include_groups=False)
    ranked = sorted(files_by_family.index, key=lambda fam: (-len(files_by_family[fam]), fam))
    top = ranked[:TOP_K]
    other_fams = ranked[TOP_K:]
    keys = list(zip(d["group"], d["file"]))
    for fam in top:
        d[f"fam::{fam}"] = [k in files_by_family[fam] for k in keys]
    other_files = set().union(*[files_by_family[f] for f in other_fams]) if other_fams else set()
    d["fam::Other"] = [k in other_files for k in keys]
    # Outcomes for the extra sensitivity analyses (counted findings, duplicates merged)
    def per_file_count(rows):
        c = rows.groupby(["group", "file"]).size()
        return [int(c.get(k, 0)) for k in zip(d["group"], d["file"])]
    if per_file_count(counted) != d["both_counted"].tolist():
        raise SystemExit("findings_long.csv and per_file.csv disagree on counted findings")
    no_b311 = counted[~((counted["tool"] == "Bandit") & (counted["rule"] == "B311"))]
    d["n_no_b311"] = per_file_count(no_b311)
    d["any_no_b311"] = d["n_no_b311"] > 0
    # Merged pairs keep the Bandit finding; check it is MEDIUM/HIGH so the merged CodeQL finding isn't lost here
    dups = find[(find["counted"].astype(str) == "True") & (find["duplicate"].astype(str) == "True")]
    for _, r in dups.iterrows():
        partner = counted[(counted["tool"] == "Bandit") & (counted["group"] == r["group"]) & (counted["file"] == r["file"]) & (counted["line"] == r["line"])]
        if not partner["severity"].isin(["MEDIUM", "HIGH"]).any():
            raise SystemExit(f"Merged pair with a LOW Bandit finding: {r['file']}:{r['line']}")
    med_high = counted[((counted["tool"] == "Bandit") & counted["severity"].isin(["MEDIUM", "HIGH"])) | (counted["tool"] == "CodeQL")]
    d["n_medhigh"] = per_file_count(med_high)
    d["any_medhigh"] = d["n_medhigh"] > 0
    d.to_csv(p / "stats_file_level.csv", index=False)

    n_a, n_f = int((d["agentic"] == 1).sum()), int((d["agentic"] == 0).sum())
    out = ["# Full Study: Statistics",
           f"Generated by `scripts/run_stats.py` from `{p}/per_file.csv` and `{p}/findings_long.csv`. **Numbers only, without interpretation.**",
           f"- **Files:** agentic n = {n_a}, autocomplete n = {n_f}. One row per file is in `{p}/stats_file_level.csv`.",
           "- **Outcome:** counted findings under the counting rules in the README, with cross-tool duplicates merged.",
           "- **Odds ratios (OR):** odds(agentic) / odds(autocomplete).",
           f"- **Tests:** alpha = {ALPHA}, two-sided, 95% confidence intervals. Software: Python {sys.version.split()[0]}, scipy {__import__('scipy').__version__}, statsmodels {sm.__version__ if hasattr(sm, '__version__') else __import__('statsmodels').__version__}."]

    # ---------------- RQ1 main ----------------
    m = main_test(d, "any_finding")
    t = m["table"]
    out += ["## RQ1: Share of files with at least one counted finding",
            md(pd.DataFrame([
                {"Group": GROUP_LABEL["aidev"], "Files with ≥1": t[0, 0], "Files with 0": t[0, 1], "Share with ≥1": f"{t[0, 0] / t[0].sum():.1%}"},
                {"Group": GROUP_LABEL["fu"], "Files with ≥1": t[1, 0], "Files with 0": t[1, 1], "Share with ≥1": f"{t[1, 0] / t[1].sum():.1%}"}])),
            md(pd.DataFrame([{"Test": m["test"], "Statistic": "n/a" if m["stat"] is None else f"χ²(1) = {m['stat']:.3f}",
                              "p": fmt_p(m["p"]), "p < 0.05": "yes" if m["p"] < ALPHA else "no",
                              "Smallest expected count": f"{m['min_expected']:.1f}",
                              "OR": f"{m['or']:.3f}", "95% CI (Woolf)": fmt_ci(m["lo"], m["hi"], 3)}])),
            "The chi-square test has **no continuity correction** (Yates correction not applied). The same applies to every chi-square test in this file."]

    # ---------------- RQ1 size-adjusted ----------------
    lg = logistic(d, "any_finding")
    out += ["## RQ1: Size-adjusted logistic regression",
            "Model: has_finding ~ group + log(lines), where lines = physical lines in the file. Maximum likelihood, Wald CIs.",
            md(pd.DataFrame([{"n": lg["n"], "Adjusted OR (group)": f"{lg['aor']:.3f}", "95% CI": fmt_ci(lg["lo"], lg["hi"], 3),
                              "p (group)": fmt_p(lg["p"]), "p < 0.05": "yes" if lg["p"] < ALPHA else "no",
                              "Coefficient log(lines)": f"{lg['b_loglines']:.3f}", "p (log lines)": fmt_p(lg["p_loglines"]),
                              "Converged": lg["converged"]}]))]

    # ---------------- RQ1 secondary ----------------
    xa = d.loc[d["agentic"] == 1, "rate_per_kloc"].to_numpy()
    xf = d.loc[d["agentic"] == 0, "rate_per_kloc"].to_numpy()
    mw = stats.mannwhitneyu(xa, xf, alternative="two-sided", method="asymptotic")
    rb = rank_biserial(xa, xf)
    rng = np.random.default_rng(SEED)
    boots = np.array([rank_biserial(rng.choice(xa, len(xa)), rng.choice(xf, len(xf))) for _ in range(N_BOOT)])
    blo, bhi = np.percentile(boots, [2.5, 97.5])
    q = lambda x: f"{np.median(x):.2f} [{np.percentile(x, 25):.2f}, {np.percentile(x, 75):.2f}]"
    out += ["## RQ1 (secondary): Findings per 1,000 lines, per file",
            md(pd.DataFrame([
                {"Group": GROUP_LABEL["aidev"], "n": len(xa), "Median [IQR]": q(xa), "Mean": f"{xa.mean():.2f}", "Share of zeros": f"{(xa == 0).mean():.1%}"},
                {"Group": GROUP_LABEL["fu"], "n": len(xf), "Median [IQR]": q(xf), "Mean": f"{xf.mean():.2f}", "Share of zeros": f"{(xf == 0).mean():.1%}"}])),
            md(pd.DataFrame([{"Test": "Mann-Whitney U (two-sided, normal approximation with tie and continuity correction)",
                              "U (agentic)": f"{mw.statistic:.1f}", "p": fmt_p(mw.pvalue), "p < 0.05": "yes" if mw.pvalue < ALPHA else "no",
                              "Rank-biserial r": f"{rb:.3f}", f"95% CI (percentile bootstrap, {N_BOOT:,} resamples, seed {SEED})": fmt_ci(blo, bhi, 3)}])),
            "Rank-biserial r = 2U/(n₁n₂) − 1, with U computed for the agentic group. Its range is −1 to 1, and it is positive when agentic files tend to have higher rates."]

    # ---------------- RQ2 ----------------
    fam_cols = [f"fam::{f}" for f in top] + ["fam::Other"]
    rows, pvals, rq2_raw = [], [], []
    for col in fam_cols:
        tt = two_by_two(d, col)
        _, pf = stats.fisher_exact(tt)
        res = odds_ratio(tt, kind="conditional")
        ci = res.confidence_interval(confidence_level=0.95)
        name = col.split("::", 1)[1]
        cwes = ", ".join(sorted(set().union(*[FAMILIES[f] for f in (other_fams if name == "Other" else [name])]) or {"-"},
                                key=lambda c: int(c[4:]) if c.startswith("CWE-") else 0))
        rq2_raw.append({"family": name, "cwes": cwes.split(", "), "agentic_files": int(tt[0, 0]), "agentic_n": int(tt[0].sum()),
                         "autocomplete_files": int(tt[1, 0]), "autocomplete_n": int(tt[1].sum()), "fisher_p": float(pf),
                         "or": float(res.statistic), "or_lo": float(ci.low), "or_hi": float(ci.high)})
        rows.append({"CWE family": name, "CWEs": cwes,
                     "Agentic files": f"{tt[0, 0]}/{tt[0].sum()} ({tt[0, 0] / tt[0].sum():.1%})",
                     "Autocomplete files": f"{tt[1, 0]}/{tt[1].sum()} ({tt[1, 0] / tt[1].sum():.1%})",
                     "Fisher p": pf, "OR (conditional MLE)": f"{res.statistic:.3f}", "95% CI (exact)": fmt_ci(ci.low, ci.high, 3)})
        pvals.append(pf)
    holm = multipletests(pvals, alpha=ALPHA, method="holm")[1]
    for r, raw, pr, ph in zip(rows, rq2_raw, pvals, holm):
        raw["holm_p"] = float(ph)
        r["Fisher p"] = fmt_p(pr)
        r["p < 0.05"] = "yes" if pr < ALPHA else "no"
        r["Holm-adjusted p"] = fmt_p(ph)

    # Overall Monte Carlo test. A file can sit in several families, so the families × groups
    # table isn't a contingency table of exclusive categories. Group labels are permuted
    # across files instead, using a sum of per-family chi-square statistics.
    M = d[fam_cols].to_numpy().astype(float)
    g = d["agentic"].to_numpy()

    def stat_of(labels):
        s = 0.0
        for j in range(M.shape[1]):
            col = M[:, j]
            a1, a0 = col[labels == 1].sum(), (labels == 1).sum() - col[labels == 1].sum()
            f1, f0 = col[labels == 0].sum(), (labels == 0).sum() - col[labels == 0].sum()
            tab = np.array([[a1, a0], [f1, f0]])
            if tab.sum(axis=0).min() == 0:
                continue
            s += stats.chi2_contingency(tab, correction=False)[0]
        return s
    obs = stat_of(g)
    rng = np.random.default_rng(SEED)
    ge = sum(stat_of(rng.permutation(g)) >= obs - 1e-12 for _ in range(N_PERM))
    p_perm = (ge + 1) / (N_PERM + 1)
    out += ["## RQ2: CWE families (unit = file)",
            f"Each cell is the number of files with at least one counted finding in the family. Families are defined in the script by CWE theme; the top {TOP_K} by number of files (both groups together) are shown and the rest are pooled as Other. "
            "The three merged Flask `debug=True` findings are under CWE-489, in Sensitive information exposure. A file can appear in several families.",
            md(pd.DataFrame(rows)[["CWE family", "CWEs", "Agentic files", "Autocomplete files", "Fisher p", "p < 0.05", "Holm-adjusted p", "OR (conditional MLE)", "95% CI (exact)"]]),
            f"Holm adjustment across the {len(rows)} family tests. Fisher's exact is two-sided.",
            md(pd.DataFrame([{"Overall test": f"Monte Carlo permutation of group labels ({N_PERM:,} permutations, seed {SEED}); statistic = sum of per-family Pearson χ²",
                              "Observed statistic": f"{obs:.3f}", "Simulated p": fmt_p(p_perm), "p < 0.05": "yes" if p_perm < ALPHA else "no"}]))]

    # ---------------- Sensitivity ----------------
    def drop_top2(dd):
        keep = []
        for grp, part in dd.groupby("group"):
            top2 = part.sort_values(["both_counted", "loc", "file"], ascending=[False, False, True]).head(2)
            keep.append(part.drop(top2.index))
        return pd.concat(keep), dd.loc[dd.index.difference(pd.concat(keep).index), ["group", "file", "both_counted"]]
    d_drop, dropped = drop_top2(d)
    sens, sens_raw = [], []
    for label, data, outcome in [("Main (both tools, duplicates merged)", d, "any_finding"),
                                 ("Bandit only", d, "any_bandit"),
                                 ("CodeQL only (security-tagged)", d, "any_codeql"),
                                 ("Excluding Bandit B311 (weak randomness)", d, "any_no_b311"),
                                 ("Bandit MEDIUM/HIGH only, plus all security-tagged CodeQL", d, "any_medhigh"),
                                 ("Both tools, each group's 2 highest-finding files removed", d_drop, "any_finding")]:
        mt, lr = main_test(data, outcome), logistic(data, outcome)
        tt = mt["table"]
        sens_raw.append({"analysis": label, "outcome": outcome, "table": tt.tolist(), "test": mt["test"],
                         "stat": None if mt["stat"] is None else float(mt["stat"]), "p": float(mt["p"]),
                         "or": float(mt["or"]), "or_lo": float(mt["lo"]), "or_hi": float(mt["hi"]), "haldane": bool(mt["haldane"]),
                         "aor": float(lr["aor"]), "aor_lo": None if lr["lo"] is None else float(lr["lo"]),
                         "aor_hi": None if lr["hi"] is None else float(lr["hi"]), "aor_p": float(lr["p"]), "aor_note": lr["note"]})
        sens.append({"Analysis": label, "n (agentic / autocomplete)": f"{tt[0].sum()} / {tt[1].sum()}",
                     "Share with ≥1 (agentic / autocomplete)": f"{tt[0, 0] / tt[0].sum():.1%} / {tt[1, 0] / tt[1].sum():.1%}",
                     "Test": "Fisher" if mt["test"].startswith("Fisher") else "χ² (no continuity correction)",
                     "p": fmt_p(mt["p"]), "p < 0.05": "yes" if mt["p"] < ALPHA else "no",
                     "OR [95% CI]": f"{mt['or']:.3f} {fmt_ci(mt['lo'], mt['hi'], 3)}" + (" (+0.5 corrected)" if mt["haldane"] else ""),
                     "Adjusted OR [95% CI]": "n/a" if math.isnan(lr["aor"]) else f"{lr['aor']:.3f} {fmt_ci(lr['lo'], lr['hi'], 3)}",
                     "p (adjusted)": fmt_p(lr["p"]) + (f" ({lr['note']})" if lr["note"] else "")})
    out += ["## Sensitivity analyses", md(pd.DataFrame(sens)),
            "Files removed in the last row (most counted findings per group; ties broken by more lines, then file name): "
            + "; ".join(f"{GROUP_LABEL[r.group]}: `{r.file}` ({r.both_counted})" for r in dropped.itertuples())]

    ya = d_drop.loc[d_drop["agentic"] == 1, "rate_per_kloc"].to_numpy()
    yf = d_drop.loc[d_drop["agentic"] == 0, "rate_per_kloc"].to_numpy()
    mw2 = stats.mannwhitneyu(ya, yf, alternative="two-sided", method="asymptotic")
    rb2 = rank_biserial(ya, yf)
    rng = np.random.default_rng(SEED)
    boots2 = np.array([rank_biserial(rng.choice(ya, len(ya)), rng.choice(yf, len(yf))) for _ in range(N_BOOT)])
    lo2, hi2 = np.percentile(boots2, [2.5, 97.5])
    out += ["Findings per 1,000 lines, per file, with each group's 2 highest-finding files removed:",
            md(pd.DataFrame([
                {"Group": GROUP_LABEL["aidev"], "n": len(ya), "Median [IQR]": q(ya), "Mean": f"{ya.mean():.2f}", "Share of zeros": f"{(ya == 0).mean():.1%}"},
                {"Group": GROUP_LABEL["fu"], "n": len(yf), "Median [IQR]": q(yf), "Mean": f"{yf.mean():.2f}", "Share of zeros": f"{(yf == 0).mean():.1%}"}])),
            md(pd.DataFrame([{"Test": "Mann-Whitney U (two-sided, normal approximation with tie and continuity correction)",
                              "U (agentic)": f"{mw2.statistic:.1f}", "p": fmt_p(mw2.pvalue), "p < 0.05": "yes" if mw2.pvalue < ALPHA else "no",
                              "Rank-biserial r": f"{rb2:.3f}", f"95% CI (percentile bootstrap, {N_BOOT:,} resamples, seed {SEED})": fmt_ci(lo2, hi2, 3)}]))]

    # ---------------- By agent ----------------
    rows = []
    for agent, part in sorted(d.groupby("agent"), key=lambda kv: (kv[0] == "(autocomplete)", -len(kv[1]))):
        rates = part["rate_per_kloc"]
        rows.append({"Agent": agent if agent != "(autocomplete)" else "Autocomplete group (all)", "Files": len(part), "Lines": int(part["loc"].sum()),
                     "Files with ≥1": f"{int(part['any_finding'].sum())} ({part['any_finding'].mean():.1%})",
                     "Findings": int(part["both_counted"].sum()),
                     "Findings per 1,000 lines (pooled)": f"{part['both_counted'].sum() / part['loc'].sum() * 1000:.2f}",
                     "Median per-file rate": f"{rates.median():.2f}", "Share of zeros": f"{(rates == 0).mean():.1%}"})
    out += ["## By agent (descriptive only, no tests)", md(pd.DataFrame(rows))]

    out += ["## Methods notes",
            "- **Main test.** Pearson chi-square **without continuity correction** (no Yates correction), unless any expected count is below 5; then Fisher's exact, two-sided.",
            "- **Odds-ratio intervals.** The OR is the sample odds ratio with a Woolf (log) 95% CI. If any cell is zero, 0.5 is added to every cell (Haldane–Anscombe) and the table says so. The RQ2 family ORs are conditional maximum-likelihood estimates with exact CIs, consistent with Fisher's test.",
            "- **Logistic regression.** Fitted with statsmodels `Logit` using maximum likelihood, with Wald CIs on the log-odds scale, exponentiated. lines = physical lines in the file, all > 0.",
            "- **Mann-Whitney U.** Uses the normal approximation with corrections for ties and continuity. The rank-biserial CI is a percentile bootstrap that resamples files within each group.",
            "- **No other corrections.** Apart from the Holm column in RQ2, no multiple-comparison correction is applied."]

    # Machine-readable copy of the results above (unrounded), for the paper figures and tables
    import json

    def rate_summary(x):
        return {"n": len(x), "median": float(np.median(x)), "q1": float(np.percentile(x, 25)), "q3": float(np.percentile(x, 75)),
                "mean": float(x.mean()), "share_zero": float((x == 0).mean())}

    results = {
        "alpha": ALPHA, "seed": SEED, "n_boot": N_BOOT, "n_perm": N_PERM,
        "n": {"agentic": n_a, "autocomplete": n_f},
        "rq1_main": {"table": t.tolist(), "test": m["test"], "stat": None if m["stat"] is None else float(m["stat"]), "df": 1,
                      "p": float(m["p"]), "min_expected": float(m["min_expected"]),
                      "or": float(m["or"]), "or_lo": float(m["lo"]), "or_hi": float(m["hi"]), "haldane": bool(m["haldane"])},
        "rq1_logistic": {k: (float(v) if isinstance(v, (float, np.floating)) else v) for k, v in lg.items()},
        "rq1_mannwhitney": {"U": float(mw.statistic), "p": float(mw.pvalue), "r": float(rb), "r_lo": float(blo), "r_hi": float(bhi),
                             "agentic": rate_summary(xa), "autocomplete": rate_summary(xf)},
        "rq2_families": rq2_raw,
        "rq2_permutation": {"stat": float(obs), "p": float(p_perm)},
        "sensitivity": sens_raw,
        "sensitivity_top2_removed_files": [{"group": r.group, "file": r.file, "findings": int(r.both_counted)} for r in dropped.itertuples()],
        "sensitivity_top2_mannwhitney": {"U": float(mw2.statistic), "p": float(mw2.pvalue), "r": float(rb2), "r_lo": float(lo2), "r_hi": float(hi2),
                                         "agentic": rate_summary(ya), "autocomplete": rate_summary(yf)},
    }
    results["rq1_logistic"]["converged"] = bool(lg["converged"])
    (p / "stats_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")

    text = "\n\n".join(out) + "\n"
    (p / "STATS.md").write_text(text, encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
