"""
Compare the author's validation labels with Claude's and compute false-positive rates. Writes full/VALIDATION.md
and full/validation_results.json (the same results, unrounded, for the paper tables).

Inputs (all in --full):
  validation_sheet.csv   the author's labels ("true_positive (Y/N)", confidence, note); final labels
  validation_claude.csv  Claude's labels (true_positive, confidence, reason)
  validation_key.csv     id -> group and full sample file name

Agreement: Cohen's kappa on Y/N, with a percentile bootstrap 95% CI (10,000 resamples of the 50 rows, seed 42).
False-positive rate = share of sampled findings labelled N by the author, with a Wilson 95% CI.

Usage (from the project root):
    py -3.12 -I -B scripts/validation_agreement.py --full full
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm

SEED = 42
N_BOOT = 10_000


def kappa(a: np.ndarray, b: np.ndarray):
    po = (a == b).mean()
    pe = sum((a == v).mean() * (b == v).mean() for v in ("Y", "N"))
    return po, pe, (po - pe) / (1 - pe) if pe < 1 else float("nan")


def wilson(k: int, n: int, alpha: float = 0.05):
    if n == 0:
        return float("nan"), float("nan")
    z = norm.ppf(1 - alpha / 2)
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, centre - half), min(1.0, centre + half)


def pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def cell(text: str) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--full", default="full")
    args = ap.parse_args()
    p = Path(args.full)

    s = pd.read_csv(p / "validation_sheet.csv", keep_default_na=False, encoding="utf-8-sig")
    c = pd.read_csv(p / "validation_claude.csv", keep_default_na=False, encoding="utf-8-sig")
    k = pd.read_csv(p / "validation_key.csv", keep_default_na=False, encoding="utf-8-sig")
    if not (list(s["id"]) == list(c["id"]) == list(k["id"])):
        raise SystemExit("ids differ between sheet, Claude's labels and key")
    d = s.rename(columns={"true_positive (Y/N)": "author", "confidence": "author_conf", "note": "author_note"})
    d["claude"] = c["true_positive"].values
    d["claude_conf"] = c["confidence"].values
    d["claude_reason"] = c["reason"].values
    d["group"] = k["group"].values
    d["full_file"] = k["file"].values
    for col in ("author", "claude"):
        bad = set(d[col]) - {"Y", "N"}
        if bad:
            raise SystemExit(f"unexpected {col} labels: {bad}")

    a, b = d["author"].to_numpy(), d["claude"].to_numpy()
    po, pe, kap = kappa(a, b)
    rng = np.random.default_rng(SEED)
    boots = []
    for _ in range(N_BOOT):
        i = rng.integers(0, len(d), len(d))
        boots.append(kappa(a[i], b[i])[2])
    boots = np.array(boots)
    boots = boots[~np.isnan(boots)]
    lo, hi = np.percentile(boots, [2.5, 97.5])

    L = []
    L.append("# Validation of counted findings\n")
    L.append("**What this is:** a check of 50 counted findings (25 per group, seed 42, at most 3 per file), "
             "labelled blind as true or false positives by the author and separately by Claude. The author's label is final. "
             "The sample and blinding are described in `scripts/make_validation_sheet.py`; this file is written by "
             "`scripts/validation_agreement.py`.\n")
    L.append("**Inputs:** `full/validation_sheet.csv` (author's labels), `full/validation_claude.csv` (Claude's labels, "
             "produced on 2026-11-09 by a Claude Code session with no prior context, acting as a second rater;its provenance "
             "and exact prompt are in `README.md`, section Validation), `full/validation_key.csv` (group).\n")

    L.append("## 1. Agreement\n")
    ct = pd.crosstab(d["author"], d["claude"]).reindex(index=["Y", "N"], columns=["Y", "N"], fill_value=0)
    L.append("| Author \\ Claude | Y | N | Total |")
    L.append("|---|---:|---:|---:|")
    for r in ("Y", "N"):
        L.append(f"| {r} | {ct.loc[r, 'Y']} | {ct.loc[r, 'N']} | {ct.loc[r].sum()} |")
    L.append(f"| Total | {ct['Y'].sum()} | {ct['N'].sum()} | {len(d)} |\n")
    L.append("| Measure | Value |")
    L.append("|---|---:|")
    L.append(f"| Observed agreement | {int((a == b).sum())}/{len(d)} ({pct(po)}) |")
    L.append(f"| Expected agreement by chance | {pct(pe)} |")
    L.append(f"| **Cohen's kappa** | **{kap:.3f}** [{lo:.3f}, {hi:.3f}] |")
    L.append("")
    L.append(f"The CI is a percentile bootstrap over the 50 rows ({N_BOOT:,} resamples, seed {SEED}).\n")

    L.append("## 2. Disagreements\n")
    dis = d[d["author"] != d["claude"]]
    if dis.empty:
        L.append("None.\n")
    else:
        L.append("| ID | Group | File | Line | Rule | Author (final) | Author's note | Claude | Claude's reason |")
        L.append("|---|---|---|---:|---|---|---|---|---|")
        for r in dis.itertuples():
            L.append(f"| {r.id} | {r.group} | `{r.full_file}` | {r.line} | {r.rule} | "
                     f"{r.author} ({r.author_conf}) | {cell(r.author_note)} | {r.claude} ({r.claude_conf}) | {cell(r.claude_reason)} |")
        L.append("")

    d["fp"] = d["author"] == "N"

    def fp_row(label, part):
        n, f = len(part), int(part["fp"].sum())
        wl, wh = wilson(f, n)
        return f"| {label} | {n} | {f} | {pct(f / n)} | [{pct(wl)}, {pct(wh)}] |"

    L.append("## 3. False-positive rate (author's labels)\n")
    L.append("False positive = labelled N. CI is Wilson 95%.\n")
    L.append("### By group\n")
    L.append("| Group | Findings | False positives | FP rate | 95% CI |")
    L.append("|---|---:|---:|---:|---|")
    for g in ("agentic", "autocomplete"):
        L.append(fp_row(g.capitalize(), d[d["group"] == g]))
    L.append(fp_row("**All**", d))
    L.append("")

    L.append("### By rule\n")
    L.append("| Rule | Tool | Findings | False positives | FP rate | Agentic (FP/n) | Autocomplete (FP/n) |")
    L.append("|---|---|---:|---:|---:|---:|---:|")
    by = d.groupby(["rule", "tool"])
    order = by.size().reset_index(name="n").sort_values(["n", "rule"], ascending=[False, True])
    for r in order.itertuples():
        part = d[(d["rule"] == r.rule) & (d["tool"] == r.tool)]
        f = int(part["fp"].sum())
        per_g = []
        for g in ("agentic", "autocomplete"):
            gp = part[part["group"] == g]
            per_g.append(f"{int(gp['fp'].sum())}/{len(gp)}" if len(gp) else "–")
        L.append(f"| `{r.rule}` | {r.tool} | {r.n} | {f} | {pct(f / r.n)} | {per_g[0]} | {per_g[1]} |")
    L.append("")
    L.append("Most rules have 1–3 sampled findings, so their rates rest on very few cases.\n")

    L.append("## 4. True positives (author's labels)\n")
    L.append("| ID | Group | File | Line | Rule | Confidence | Author's note |")
    L.append("|---|---|---|---:|---|---|---|")
    for r in d[d["author"] == "Y"].itertuples():
        L.append(f"| {r.id} | {r.group} | `{r.full_file}` | {r.line} | {r.rule} | {r.author_conf} | {cell(r.author_note)} |")
    L.append("")

    L.append("## 5. Notes\n")
    L.append("- **Sample:** findings were drawn with at most 3 per file, so files with many findings are under-represented "
             "relative to the full set of counted findings. The rates above are for the 50 sampled findings and are not weighted.")
    L.append(f"- **Confidence:** the author marked {int((d['author_conf'] == 'low').sum())} of 50 labels as low confidence, "
             f"Claude {int((d['claude_conf'] == 'low').sum())}.")
    L.append("- **Blinding:** both raters labelled the blinded sheet (rows shuffled with seed 7, no group column, file "
             "names reduced to their original base names). The second-rater session reported that it listed the folder's "
             "contents once but did not open `full/validation_key.csv` or the other files its prompt names. The author "
             "labelled afterwards without opening `full/validation_claude.csv` or the key until finished. The group "
             "was joined from the key only for this report.")

    out = p / "VALIDATION.md"
    out.write_text("\n".join(L) + "\n", encoding="utf-8")

    # Machine-readable copy (unrounded), for the paper tables
    import json

    def fp_entry(part):
        n, f = len(part), int(part["fp"].sum())
        wl, wh = wilson(f, n)
        return {"n": n, "fp": f, "rate": f / n, "wilson_lo": wl, "wilson_hi": wh}

    res = {"kappa": float(kap), "kappa_lo": float(lo), "kappa_hi": float(hi), "observed_agreement": float(po),
           "expected_agreement": float(pe), "agree": int((a == b).sum()), "n": len(d), "n_boot": N_BOOT, "seed": SEED,
           "disagreements": list(dis["id"]),
           "fp_by_group": {g: fp_entry(d[d["group"] == g]) for g in ("agentic", "autocomplete")},
           "fp_all": fp_entry(d),
           "fp_by_rule": [{"rule": r.rule, "tool": r.tool, **fp_entry(d[(d["rule"] == r.rule) & (d["tool"] == r.tool)]),
                           **{f"{g}_{k}": v for g in ("agentic", "autocomplete")
                              for k, v in (("n", int(((d["rule"] == r.rule) & (d["tool"] == r.tool) & (d["group"] == g)).sum())),
                                           ("fp", int(((d["rule"] == r.rule) & (d["tool"] == r.tool) & (d["group"] == g) & d["fp"]).sum())))}}
                          for r in order.itertuples()]}
    (p / "validation_results.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(f"kappa {kap:.3f} [{lo:.3f}, {hi:.3f}], agreement {int((a == b).sum())}/{len(d)}, disagreements {list(dis['id'])}")
    print(d.groupby("group")["fp"].agg(["sum", "size"]).to_string())
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
