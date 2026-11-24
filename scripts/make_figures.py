"""
Figures and tables for the paper (IEEEtran, two columns). Every number is read from a saved output:

    full/aidev_stage_counts.json      AIDev filtering stages (extract_aidev_files.py)
    pilot/fu_repo_python_inventory.csv + full/fu_exclusions.csv   Fu filtering stages (sample_fu_files.py);
                                      the 22 approved exclusions and the 4 put back are read from sample_fu_files.py
    full/per_file.csv, full/aidev_files/sample_index.csv, full/fu_files/sample_index.csv   sample description
    full/stats_results.json           RQ1, RQ2 and sensitivity results (run_stats.py)
    full/validation_results.json      validation results (validation_agreement.py)

Usage (from the project root):
    py -3.12 -I -B scripts/make_figures.py --full full --out paper_figures
Writes paper_figures/figs/*.pdf (+ .png previews) and paper_figures/tables/*.tex.
Style: single-column width (3.5 in), 8 pt Times-like serif, grayscale, no titles inside plots.
Tables are \\footnotesize (8 pt in a 10 pt IEEEtran document); the script prints an estimated width for each.
"""
import argparse
import importlib.util
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.font_manager import FontProperties  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402
from matplotlib.textpath import TextToPath  # noqa: E402

WIDTH_IN = 3.5
COLUMN_PT = 252.0                      # \columnwidth in IEEEtran conference format
DARK, LIGHT = "0.25", "0.78"           # agentic, autocomplete
MINUS = "−"

plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["Times New Roman", "STIXGeneral", "DejaVu Serif"],
    "mathtext.fontset": "stix",
    "font.size": 8, "axes.labelsize": 8, "xtick.labelsize": 8, "ytick.labelsize": 8, "legend.fontsize": 8,
    "axes.linewidth": 0.5, "xtick.major.width": 0.5, "ytick.major.width": 0.5,
    "xtick.major.size": 2.5, "ytick.major.size": 2.5, "hatch.linewidth": 0.5,
    "pdf.fonttype": 42, "ps.fonttype": 42,          # embed TrueType fonts (IEEE PDF eXpress)
    "savefig.dpi": 300,
})

AGENT_NAME = {"Claude_Code": "Claude Code", "OpenAI_Codex": "OpenAI Codex", "Copilot": "Copilot", "Cursor": "Cursor",
              "Devin": "Devin", "Google_Jules": "Google Jules"}
TOOL_NAME = {"Copilot": "Copilot", "Codewhisperer": "CodeWhisperer"}
# Short display labels for the CWE families (figure and table use the same ones); definitions are unchanged in run_stats.py
FAMILY_LABEL = {"Weak randomness": "Weak randomness", "Command and code injection": "Code/command injection",
                "Uncontrolled resource consumption": "Resource consumption", "Improper exception handling": "Exception handling",
                "Sensitive information exposure": "Info. exposure", "Other": "Other"}


def n(x):
    return f"{x:,}"


def save(fig, figs: Path, name: str):
    """Save at exactly WIDTH_IN wide (no tight bbox, which would widen the figure). Stop if any text is clipped."""
    if abs(fig.get_figwidth() - WIDTH_IN) > 1e-9:
        raise SystemExit(f"{name}: figure is {fig.get_figwidth()} in wide, not {WIDTH_IN}")
    fig.canvas.draw()
    r = fig.canvas.get_renderer()
    W, H = fig.bbox.width, fig.bbox.height
    for t in fig.findobj(matplotlib.text.Text):
        if not t.get_visible() or not t.get_text():
            continue
        e = t.get_window_extent(r)
        if e.x0 < -0.5 or e.y0 < -0.5 or e.x1 > W + 0.5 or e.y1 > H + 0.5:
            raise SystemExit(f"{name}: text {t.get_text()!r} runs outside the figure")
    fig.savefig(figs / f"{name}.pdf")
    fig.savefig(figs / f"{name}.png", dpi=300)
    plt.close(fig)


# ---------------------------------------------------------------- data
def load_fu_module():
    spec = importlib.util.spec_from_file_location("sample_fu_files", Path(__file__).resolve().parent / "sample_fu_files.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def pipeline_counts(full: Path):
    a = json.loads((full / "aidev_stage_counts.json").read_text(encoding="utf-8"))
    st = {s["step"]: s["files"] for s in a["stages"]}
    rv = a["content_review"]
    reviewed = rv["walked_to_position"] - rv["left_pool_before_position"]
    if reviewed - rv["excluded"] != rv["kept"] or rv["kept"] != a["sample_files"]:
        raise SystemExit("AIDev content-review counts don't add up")
    aidev = [  # (label, files after the step)
        ("New .py files in agent PRs", st["new .py files in AIDev PRs (status added, no deletions, patch present)"]),
        ("Folder, filename, length filters", st["at least 10 lines"]),
        ("Open-source license", st["PR and repository found, open-source license"]),
        ("Merge-commit skip", st["merge-commit skip"]),
        ("One file per PR", st["one file per PR (candidates)"]),
        ("Cut-off diffs, vendored paths", st["vendored paths"]),
        ("Parse rule (Python 3.12)", st["parse rule (Python 3.12)"]),
        ("Alembic migrations", st["Alembic migrations"]),
        ("Authorship check", st["authorship check (pool)"]),
    ]
    if st["pure new file"] != st["one file per PR (candidates)"]:
        raise SystemExit("Pure-new-file step removed files; add it to the figure")
    review_box = ("Content review, seed-42 order", f"first {rv['kept']} kept ({rv['excluded']} excluded)")
    aidev_sample = (a["sample_files"], a["sample_lines"])

    fu = load_fu_module()
    inv = pd.read_csv("pilot/fu_repo_python_inventory.csv")
    ex = pd.read_csv(full / "fu_exclusions.csv")
    removed = ex["removed_at"].value_counts()
    steps = [("1 filename filter", "2 under 10 lines"), ("3 approved 22",), ("4 Alembic migration",), ("4b does not parse",),
             ("5 authorship check",), ("6 content review",)]
    labels = ["Filename and length filters", f"{len(fu.APPROVED_22)} approved exclusions", "Alembic check",
              "Parse rule (Python 3.12)", "Authorship check", f"Content review ({len(fu.AUTHOR_PUT_BACK)} put back)"]
    left = len(inv)
    fu_rows = [("Repository-label .py files", left, None)]
    for lab, keys in zip(labels, steps):
        r = int(sum(removed.get(k, 0) for k in keys))
        left -= r
        fu_rows.append((lab, left, r))
    unknown = set(removed.index) - {k for ks in steps for k in ks}
    if unknown:
        raise SystemExit(f"Unknown Fu exclusion steps: {unknown}")
    pool = pd.read_csv(full / "fu_pool.csv")
    idx = pd.read_csv(full / "fu_files" / "sample_index.csv")
    if left != len(pool) or left != len(idx):
        raise SystemExit("Fu stage counts don't match fu_pool.csv / sample_index.csv")
    fu_sample = (len(idx), int(idx["loc"].sum()))
    return aidev, review_box, aidev_sample, fu_rows, fu_sample


# ---------------------------------------------------------------- figures
def fig_pipeline(full: Path, figs: Path):
    aidev, review_box, aidev_sample, fu_rows, fu_sample = pipeline_counts(full)
    # AIDev boxes: (row, label, count line)
    A = [(0, aidev[0][0], f"n = {n(aidev[0][1])}")]
    for i in range(1, len(aidev)):
        A.append((i, aidev[i][0], f"{n(aidev[i][1])} ({MINUS}{n(aidev[i - 1][1] - aidev[i][1])})"))
    A.append((len(aidev), review_box[0], review_box[1]))
    last = len(aidev) + 1
    A.append((last, "Sample", f"{aidev_sample[0]} files, {n(aidev_sample[1])} lines"))
    # Fu boxes on rows that line up with the matching AIDev step where there is one
    fu_row_of = {"Repository-label .py files": 0, "Filename and length filters": 1, "Parse rule (Python 3.12)": 6,
                 "Authorship check": 8}
    F, free = [], iter([3, 4])
    for lab, left, r in fu_rows:
        row = fu_row_of.get(lab, len(aidev) if lab.startswith("Content review") else None)
        row = next(free) if row is None else row
        F.append((row, lab, f"n = {n(left)}" if r is None else f"{n(left)} ({MINUS}{r})"))
    F.append((last, "Sample (all files)", f"{fu_sample[0]} files, {n(fu_sample[1])} lines"))
    if sorted(r for r, *_ in F) != [r for r, *_ in sorted(F)] or len({r for r, *_ in F}) != len(F):
        raise SystemExit("Fu rows overlap")

    pitch, bh, bw, gap = 0.34, 0.27, 1.62, 0.12
    rows = last + 1
    H = rows * pitch + 0.22
    fig = plt.figure(figsize=(WIDTH_IN, H))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, WIDTH_IN)
    ax.set_ylim(0, H)
    ax.axis("off")
    xs = [(WIDTH_IN - 2 * bw - gap) / 2, (WIDTH_IN + gap) / 2]
    for x, head in zip(xs, ["Agentic (AIDev)", "Autocomplete (Fu et al.)"]):
        ax.text(x + bw / 2, H - 0.1, head, ha="center", va="center", fontweight="bold")

    def y_of(row):
        return H - 0.22 - row * pitch - bh

    for x, boxes in zip(xs, [A, F]):
        prev = None
        for row, label, count in boxes:
            y = y_of(row)
            final = label.startswith("Sample")
            ax.add_patch(FancyBboxPatch((x, y), bw, bh, boxstyle="square,pad=0", lw=0.5, ec="black",
                                        fc=LIGHT if final else "white"))
            ax.text(x + bw / 2, y + bh * 0.70, label, ha="center", va="center")
            ax.text(x + bw / 2, y + bh * 0.28, count, ha="center", va="center")
            if prev is not None:
                ax.annotate("", xy=(x + bw / 2, y + bh), xytext=(x + bw / 2, y_of(prev)),
                            arrowprops=dict(arrowstyle="-|>", lw=0.5, color="black", mutation_scale=6, shrinkA=0, shrinkB=0))
            prev = row
    save(fig, figs, "fig_pipeline")
    return {"aidev": A, "fu": F}


def fig_cwe_families(st: dict, figs: Path):
    fams = st["rq2_families"]
    alpha = st["alpha"]
    labels = [FAMILY_LABEL[f["family"]] + (" *" if f["holm_p"] < alpha else "") for f in fams]
    ya = np.arange(len(fams))[::-1].astype(float)
    h = 0.36
    fig, ax = plt.subplots(figsize=(WIDTH_IN, 2.35))
    shown = []
    for k, (key, colour, hatch, lab) in enumerate([("agentic", DARK, None, "Agentic"), ("autocomplete", LIGHT, "////", "Autocomplete")]):
        vals = [100 * f[f"{key}_files"] / f[f"{key}_n"] for f in fams]
        y = ya + (h / 2 if k == 0 else -h / 2)
        ax.barh(y, vals, height=h, color=colour, edgecolor="black", linewidth=0.4, hatch=hatch, label=lab)
        for yy, v, f in zip(y, vals, fams):
            txt = f"{f[f'{key}_files']}/{f[f'{key}_n']}"
            ax.text(v + 0.4, yy, txt, va="center", ha="left")
            shown.append((f["family"], key, txt, v))
    ax.set_yticks(ya, labels)
    ax.set_xlabel("Files with ≥1 finding in the family (%)")
    ax.set_xlim(0, 30)
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.legend(frameon=False, loc="lower right", handlelength=1.2, handleheight=0.9)
    # Left margin from the widest family label (plus tick padding and a small gap), so nothing is clipped
    fig.canvas.draw()
    label_w = max(t.get_window_extent().width for t in ax.get_yticklabels()) / fig.dpi
    fig.subplots_adjust(left=(label_w + 0.09) / WIDTH_IN, right=0.965, bottom=0.165, top=0.99)
    save(fig, figs, "fig_cwe_families")
    return shown, labels


def fig_sensitivity(st: dict, figs: Path):
    sens = {s["analysis"]: s for s in st["sensitivity"]}
    main = sens["Main (both tools, duplicates merged)"]
    lg = st["rq1_logistic"]
    rows = [("Main", main["or"], main["or_lo"], main["or_hi"]),
            ("Size-adjusted (logistic)", lg["aor"], lg["lo"], lg["hi"]),
            ("Bandit only", *(sens["Bandit only"][k] for k in ("or", "or_lo", "or_hi"))),
            ("CodeQL only", *(sens["CodeQL only (security-tagged)"][k] for k in ("or", "or_lo", "or_hi"))),
            ("Excluding B311", *(sens["Excluding Bandit B311 (weak randomness)"][k] for k in ("or", "or_lo", "or_hi"))),
            ("Bandit MEDIUM/HIGH\n+ CodeQL",
             *(sens["Bandit MEDIUM/HIGH only, plus all security-tagged CodeQL"][k] for k in ("or", "or_lo", "or_hi"))),
            ("Top-2 files removed",
             *(sens["Both tools, each group's 2 highest-finding files removed"][k] for k in ("or", "or_lo", "or_hi")))]
    for lab, s in [("CodeQL only", sens["CodeQL only (security-tagged)"])]:
        if s["haldane"]:
            raise SystemExit(f"{lab}: Haldane-corrected OR; label it in the figure")
    y = np.arange(len(rows))[::-1]
    fig, ax = plt.subplots(figsize=(WIDTH_IN, 2.0))
    ax.axvline(1, color="0.45", lw=0.5, ls=(0, (3, 2)), zorder=0)
    shown = []
    for yy, (lab, o, lo, hi) in zip(y, rows):
        ax.plot([lo, hi], [yy, yy], color="black", lw=0.7, solid_capstyle="butt")
        ax.plot([o], [yy], marker="s", ms=3.2, color="black" if lab != "Size-adjusted (logistic)" else "white",
                mec="black", mew=0.7, ls="none")
        txt = f"{o:.2f} [{lo:.2f}, {hi:.2f}]"
        ax.text(1.02, yy, txt, transform=ax.get_yaxis_transform(), va="center", ha="left")
        shown.append((lab, txt))
    ax.set_xscale("log")
    ax.set_xlim(0.01, 2)
    ax.set_xticks([0.01, 0.1, 0.5, 1, 2], ["0.01", "0.1", "0.5", "1", "2"])
    ax.minorticks_off()
    ax.set_yticks(y, [r[0] for r in rows])
    ax.set_ylim(-0.6, len(rows) - 0.4)
    ax.tick_params(axis="y", length=0)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.set_xlabel("Odds ratio, agentic vs autocomplete (log scale)")
    ax.text(1.02, len(rows) - 0.35, "OR [95% CI]", transform=ax.get_yaxis_transform(), va="bottom", ha="left")
    fig.subplots_adjust(left=0.33, right=0.735, bottom=0.2, top=0.9)
    save(fig, figs, "fig_sensitivity")
    return shown


# ---------------------------------------------------------------- tables
def tp(p):
    return "$<$0.0001" if p < 0.0001 else f"{p:.4f}"


def tn(x, d=2):
    s = f"{x:.{d}f}"
    return f"$-${s[1:]}" if s.startswith("-") else s


def ci(lo, hi, d=2):
    return f"[{tn(lo, d)}, {tn(hi, d)}]"


RAGGED = ">{\\raggedright\\arraybackslash}p"     # ragged-right p{} column; needs \usepackage{array}


def table(label, caption, colspec, header, body, notes=None, colsep=4):
    L = ["\\begin{table}[t]", "\\centering", f"\\caption{{{caption}}}", f"\\label{{{label}}}", "\\footnotesize",
         f"\\setlength{{\\tabcolsep}}{{{colsep}pt}}", f"\\begin{{tabular}}{{{colspec}}}", "\\hline", " & ".join(header) + " \\\\", "\\hline"]
    for row in body:
        L.append("\\hline" if row == "hline" else (row if isinstance(row, str) else " & ".join(row) + " \\\\"))
    L += ["\\hline", "\\end{tabular}"]
    if notes:
        L += ["\\\\[2pt]", f"\\parbox{{\\columnwidth}}{{\\scriptsize {notes}}}"]
    L.append("\\end{table}")
    return "\n".join(L) + "\n"


_ttp = TextToPath()
_fp = FontProperties(family="Times New Roman", size=8)


def plain(cell: str) -> str:
    for a, b in [("\\multicolumn{3}{l}{", ""), ("\\textit{", ""), ("\\textbf{", ""), ("$<$", "<"), ("$\\geq$", "≥"),
                 ("$\\chi^2$", "χ2"), ("$\\kappa$", "κ"), ("\\%", "%"), ("--", "–"), ("$", ""), ("{", ""),
                 ("}", ""), ("\\", "")]:
        cell = cell.replace(a, b)
    return cell


def est_width(header, body, colsep=4.0, fixed=None):
    """Rough tabular width in pt (8 pt Times); multicolumn rows are ignored. fixed = {column: width in pt} for p{} columns."""
    rows = [header] + [r for r in body if not isinstance(r, str)]
    ncol = len(header)
    w = [0.0] * ncol
    for r in rows:
        for j, c in enumerate(r):
            w[j] = max(w[j], _ttp.get_text_width_height_descent(plain(c), _fp, ismath=False)[0])
    for j, v in (fixed or {}).items():
        w[j] = v
    return sum(w) + 2 * colsep * ncol


def tables(full: Path, st: dict, val: dict, tabs: Path):
    out, widths = {}, {}
    # --- sample
    per = pd.read_csv(full / "per_file.csv")
    ag_idx = pd.read_csv(full / "aidev_files" / "sample_index.csv")
    fu_idx = pd.read_csv(full / "fu_files" / "sample_index.csv")
    g = {k: per[per["group"] == k]["loc"] for k in ("aidev", "fu")}
    if len(g["aidev"]) != len(ag_idx) or len(g["fu"]) != len(fu_idx):
        raise SystemExit("per_file.csv and sample_index.csv disagree")
    med = lambda s: f"{s.median():.1f}"
    body = [("Files", str(len(g["aidev"])), str(len(g["fu"]))),
            ("Lines", n(int(g["aidev"].sum())), n(int(g["fu"].sum()))),
            ("Median lines per file", med(g["aidev"]), med(g["fu"])),
            "hline", "\\multicolumn{3}{l}{\\textit{Files by tool}} \\\\"]
    by_count = lambda s: s.value_counts().sort_index().sort_values(ascending=False, kind="stable")   # ties by name
    ag = by_count(ag_idx["agent"])
    fu = by_count(fu_idx["tool"])
    tools = list(ag.index) + [t for t in fu.index if t not in ag.index]
    for t in tools:
        body.append((AGENT_NAME.get(t, TOOL_NAME.get(t, t)), str(ag.get(t, "--")), str(fu.get(t, "--"))))
    header = ("", "Agentic", "Autocomplete")
    out["tab_sample"] = table("tab:sample", "Sample size, lines of code and tools in each group.", "lrr", header, body)
    widths["tab_sample"] = est_width(header, body)

    # --- RQ1
    m, lg, mw = st["rq1_main"], st["rq1_logistic"], st["rq1_mannwhitney"]
    if not m["test"].startswith("Pearson"):
        raise SystemExit("Main test is not chi-square; update tab_rq1")
    header = ("Analysis", "Statistic", "$p$", "Effect", "95\\% CI")
    body = [("Files with $\\geq$1 finding", f"$\\chi^2(1) = {m['stat']:.2f}$", tp(m["p"]), f"OR = {m['or']:.2f}", ci(m["or_lo"], m["or_hi"])),
            ("Size-adjusted (logistic)", f"$z = {lg['z']:.2f}$", tp(lg["p"]), f"aOR = {lg['aor']:.2f}", ci(lg["lo"], lg["hi"])),
            ("Findings per KLOC", f"$U = {mw['U']:.0f}$", tp(mw["p"]), f"$r = {mw['r']:.2f}$", ci(mw["r_lo"], mw["r_hi"]))]
    notes = ("OR: odds ratio, agentic vs autocomplete (Woolf CI); $\\chi^2$ without continuity correction. "
             "aOR: OR adjusted for log(lines) (Wald $z$ and CI). $U$: Mann--Whitney; $r$: rank-biserial correlation "
             f"(bootstrap CI, {st['n_boot']:,} resamples). $n = {st['n']['agentic']}$ files per group.")
    out["tab_rq1"] = table("tab:rq1", "RQ1: Tests comparing agentic and autocomplete files.",
                            RAGGED + "{1.8cm}llll", header, body, notes, colsep=3)
    widths["tab_rq1"] = est_width(header, body, colsep=3, fixed={0: 1.8 / 2.54 * 72.27})

    # --- RQ2
    header = ("CWE family", "Ag.", "Au.", "Fisher $p$", "Holm $p$", "OR [95\\% CI]")
    body = []
    for f in st["rq2_families"]:
        body.append((FAMILY_LABEL[f["family"]], str(f["agentic_files"]), str(f["autocomplete_files"]), tp(f["fisher_p"]), tp(f["holm_p"]),
                     f"{f['or']:.2f} {ci(f['or_lo'], f['or_hi'])}"))
    notes = (f"Ag./Au.: agentic/autocomplete files (of {st['n']['agentic']}) with $\\geq$1 finding in the family. "
             f"Two-sided Fisher's exact test; Holm adjustment over {len(body)} families; conditional MLE OR with exact CI. "
             f"Overall permutation test: $p$ {tp(st['rq2_permutation']['p']).replace('$<$', '$<$ ')}.")
    # Families with identical counts in both groups: say so, after checking they hold different files
    lvl = pd.read_csv(full / "stats_file_level.csv")
    fams = st["rq2_families"]
    for i in range(len(fams)):
        for j in range(i + 1, len(fams)):
            a, b = fams[i], fams[j]
            if (a["agentic_files"], a["autocomplete_files"]) == (b["agentic_files"], b["autocomplete_files"]):
                fa = set(zip(lvl.loc[lvl[f"fam::{a['family']}"], "group"], lvl.loc[lvl[f"fam::{a['family']}"], "file"]))
                fb = set(zip(lvl.loc[lvl[f"fam::{b['family']}"], "group"], lvl.loc[lvl[f"fam::{b['family']}"], "file"]))
                if fa == fb:
                    raise SystemExit(f"{a['family']} and {b['family']} hold the same files; the note would be wrong")
                notes += (f" {FAMILY_LABEL[a['family']]} and {FAMILY_LABEL[b['family']]} have identical counts by coincidence; "
                          "they contain different files.")
    out["tab_rq2"] = table("tab:rq2", "RQ2: Files with at least one finding in each CWE family (out of 118 per group).",
                            RAGGED + "{2.3cm}rrllr", header, body, notes, colsep=3)
    widths["tab_rq2"] = est_width(header, body, colsep=3, fixed={0: 2.3 / 2.54 * 72.27})

    # --- validation
    pct = lambda x: f"{100 * x:.1f}\\%"
    pci = lambda e: f"[{100 * e['wilson_lo']:.1f}, {100 * e['wilson_hi']:.1f}]"
    header = ("Subset", "FP / $n$", "FP rate", "95\\% CI")
    body = []
    for key, lab in [("agentic", "Agentic"), ("autocomplete", "Autocomplete")]:
        e = val["fp_by_group"][key]
        body.append((lab, f"{e['fp']}/{e['n']}", pct(e["rate"]), pci(e)))
    e = val["fp_all"]
    body.append(("All", f"{e['fp']}/{e['n']}", pct(e["rate"]), pci(e)))
    body.append("hline")
    rules = {r["rule"]: r for r in val["fp_by_rule"]}
    for rule in ("B311", "B110", "B603"):
        e = rules[rule]
        body.append((f"{rule} (Bandit)", f"{e['fp']}/{e['n']}", pct(e["rate"]), "--"))
    body.append("hline")
    body.append(("Cohen's $\\kappa$", f"{val['agree']}/{val['n']} agree", f"{val['kappa']:.2f}", ci(val["kappa_lo"], val["kappa_hi"])))
    notes = ("FP: false positive (labelled N by the primary rater, whose labels are final). Wilson CIs. "
             f"$\\kappa$: agreement with a second rater, bootstrap CI ({val['n_boot']:,} resamples).")
    out["tab_validation"] = table("tab:validation", "Manual validation of 50 findings: false-positive rates and agreement between raters.",
                                  "lrrl", header, body, notes)
    widths["tab_validation"] = est_width(header, body)

    for name, text in out.items():
        (tabs / f"{name}.tex").write_text(text, encoding="utf-8")
    return out, widths


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--full", default="full")
    ap.add_argument("--out", default="paper_figures")
    args = ap.parse_args()
    full, out = Path(args.full), Path(args.out)
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    figs, tabs = out / "figs", out / "tables"
    figs.mkdir(parents=True, exist_ok=True)
    tabs.mkdir(parents=True, exist_ok=True)
    st = json.loads((full / "stats_results.json").read_text(encoding="utf-8"))
    val = json.loads((full / "validation_results.json").read_text(encoding="utf-8"))

    pipe = fig_pipeline(full, figs)
    cwe, cwe_labels = fig_cwe_families(st, figs)
    sens = fig_sensitivity(st, figs)
    _, widths = tables(full, st, val, tabs)

    shown = {"fig_pipeline": {"aidev": [[lab, c] for _, lab, c in pipe["aidev"]], "fu": [[lab, c] for _, lab, c in pipe["fu"]]},
             "fig_cwe_families": [[f, k, t] for f, k, t, _ in cwe], "fig_cwe_families_labels": cwe_labels,
             "family_display_labels": FAMILY_LABEL, "fig_sensitivity": [[lab.replace("\n", " "), t] for lab, t in sens]}
    (figs / "shown_values.json").write_text(json.dumps(shown, indent=2, ensure_ascii=False), encoding="utf-8")
    print("fig_pipeline AIDev:", [(lab, c) for _, lab, c in pipe["aidev"]])
    print("fig_pipeline Fu:   ", [(lab, c) for _, lab, c in pipe["fu"]])
    print("fig_cwe_families:  ", [(f, k, t) for f, k, t, _ in cwe])
    print("fig_sensitivity:   ", sens)
    for k, w in widths.items():
        print(f"{k}: estimated width {w:.0f} pt of {COLUMN_PT:.0f} pt column" + ("  ** TOO WIDE **" if w > COLUMN_PT else ""))


if __name__ == "__main__":
    main()
