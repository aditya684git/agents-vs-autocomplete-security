"""
Step 6: turn Bandit JSON and CodeQL SARIF into the pilot's counts. No statistical tests.

Counting rule:
  Bandit: every rule except B101, which is reported separately.
  CodeQL: only warning and error results tagged "security". SARIF results here carry no
          level field, so severity and tags come from the rule's metadata.

Usage (from the project root):
    py -3.12 -I -B scripts/summarize_results.py --pilot pilot
Writes pilot/findings_long.csv, pilot/per_file.csv and pilot/report_tables.md.
"""
import argparse
import json
import re
import sys
from pathlib import Path

import pandas as pd

GROUPS = {"aidev": "Agentic (AIDev)", "fu": "Autocomplete (Fu)"}
# Bandit rule and CodeQL rule that report the same underlying issue -> CWE used for the merged finding
SAME_ISSUE = {("B201", "py/flask-debug"): "CWE-489"}


def read_bandit(path, group):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    rows = []
    for r in data["results"]:
        cwe = (r.get("issue_cwe") or {}).get("id")
        rows.append({
            "group": group, "tool": "Bandit", "file": Path(r["filename"]).name, "line": r["line_number"],
            "rule": r["test_id"], "rule_name": r["test_name"], "severity": r["issue_severity"],
            "confidence": r["issue_confidence"], "cwes": f"CWE-{cwe}" if cwe else "",
            "security_tag": True, "counted": r["test_id"] != "B101",
        })
    return rows, data


def read_sarif(path, group):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    run = data["runs"][0]
    rules = {r["id"]: r for r in run["tool"]["driver"]["rules"]}
    rows = []
    for res in run["results"]:
        rule = rules[res["rule"]["id"]]
        props = rule.get("properties", {})
        sev = props.get("problem.severity", "")
        tags = props.get("tags", [])
        cwes = sorted({f"CWE-{int(m.group(1))}" for t in tags if (m := re.fullmatch(r"external/cwe/cwe-(\d+)", t))},
                      key=lambda c: int(c[4:]))
        loc = res["locations"][0]["physicalLocation"]
        rows.append({
            "group": group, "tool": "CodeQL", "file": Path(loc["artifactLocation"]["uri"]).name,
            "line": loc.get("region", {}).get("startLine"), "rule": rule["id"],
            "rule_name": rule.get("shortDescription", {}).get("text", ""), "severity": sev, "confidence": "",
            "cwes": ";".join(cwes), "security_tag": "security" in tags,
            "counted": sev in ("warning", "error") and "security" in tags,
        })
    return rows, data


def md(df):
    cols = [str(c) for c in df.columns]
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    for row in df.itertuples(index=False):
        lines.append("| " + " | ".join("" if pd.isna(v) else str(v) for v in row) + " |")
    return "\n".join(lines)


def concentration(per_file: pd.Series) -> dict:
    """per_file holds one count per file, including zeros."""
    total = int(per_file.sum())
    s = per_file.sort_values(ascending=False)
    hit = s[s > 0]
    cum = hit.cumsum() / total if total else hit

    def needed(share):
        return int((cum >= share).values.argmax() + 1) if total else 0

    return {"Findings": total, "Files with ≥1": len(hit), "Median per file (all files)": s.median(),
            "Median among files with ≥1": hit.median() if len(hit) else 0, "Max in one file": int(s.iloc[0]),
            "Top file's share": f"{s.iloc[0] / total:.0%}" if total else "n/a",
            "Files for ≥50%": needed(0.5), "Files for ≥80%": needed(0.8),
            "File with the most": s.index[0] if total else "none"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pilot", default="pilot")
    args = ap.parse_args()
    p = Path(args.pilot)

    rows, bandit_meta, sarif_meta = [], {}, {}
    indexes = {}
    for g in GROUPS:
        r, bandit_meta[g] = read_bandit(p / f"bandit_{g}.json", g)
        rows += r
        r, sarif_meta[g] = read_sarif(p / f"codeql_{g}.sarif", g)
        rows += r
        indexes[g] = pd.read_csv(p / f"{g}_files" / "sample_index.csv")
    f = pd.DataFrame(rows)
    for g, idx in indexes.items():
        stray = set(f.loc[f["group"] == g, "file"]) - set(idx["file"])
        if stray:
            raise SystemExit(f"Findings outside the {g} sample: {stray}")
    # Cross-tool duplicates: same file, same line, same underlying issue = one finding.
    # "Same issue" means the CWEs overlap, or the rule pair is listed in SAME_ISSUE. The Bandit finding
    # is kept; for a listed pair its CWE for analysis becomes the one given in SAME_ISSUE.
    f["cwes"] = f["cwes"].fillna("")
    f["cwes_analysis"] = f["cwes"]
    bandit_at = {}
    for i, r in f[(f["tool"] == "Bandit") & f["counted"]].iterrows():
        bandit_at.setdefault((r["group"], r["file"], r["line"]), []).append(i)
    f["duplicate"] = False
    f["same_line_other_issue"] = False
    merged = []
    for i, r in f[(f["tool"] == "CodeQL") & f["counted"]].iterrows():
        matched = False
        for j in bandit_at.get((r["group"], r["file"], r["line"]), []):
            b = f.loc[j]
            pair = (b["rule"], r["rule"])
            shared = set(c for c in r["cwes"].split(";") if c) & set(c for c in b["cwes"].split(";") if c)
            if pair in SAME_ISSUE or shared:
                f.at[i, "duplicate"] = True
                if pair in SAME_ISSUE:
                    f.at[j, "cwes_analysis"] = SAME_ISSUE[pair]
                merged.append({"Group": r["group"], "File": r["file"], "Line": r["line"], "Bandit rule": b["rule"], "Bandit CWE": b["cwes"],
                               "CodeQL rule": r["rule"], "CodeQL CWE": r["cwes"], "CWE used for analysis": f.at[j, "cwes_analysis"]})
                matched = True
                break
        if not matched and (r["group"], r["file"], r["line"]) in bandit_at:
            f.at[i, "same_line_other_issue"] = True
    f.to_csv(p / "findings_long.csv", index=False)

    counted = f[f["counted"]]
    dedup = counted[~counted["duplicate"]]
    out = []

    t = []
    for g, label in GROUPS.items():
        idx = indexes[g]
        t.append({
            "Group": label, "Files": len(idx), "Lines (physical)": idx["loc"].sum(), "Median lines per file": idx["loc"].median(),
            "Bandit LOC": bandit_meta[g]["metrics"]["_totals"]["loc"], "Bandit parse errors": len(bandit_meta[g]["errors"]),
            "Bandit nosec": bandit_meta[g]["metrics"]["_totals"]["nosec"],
            "CodeQL files scanned": len(sarif_meta[g]["runs"][0].get("artifacts", [])),
        })
    out += ["### Files and lines", md(pd.DataFrame(t))]

    t = []
    for g, label in GROUPS.items():
        kloc = indexes[g]["loc"].sum() / 1000
        n = len(indexes[g])
        c = counted[counted["group"] == g]
        dd = dedup[dedup["group"] == g]
        for tool, part in [("Bandit", c[c["tool"] == "Bandit"]), ("CodeQL (security-tagged)", c[c["tool"] == "CodeQL"]),
                           ("Both, before removing duplicates", c), ("Both, duplicates removed", dd)]:
            hit = part["file"].nunique()
            t.append({"Group": label, "Tool": tool, "Findings counted": len(part), "Files with ≥1 finding": f"{hit}/{n} ({hit / n:.1%})",
                      "Findings per 1,000 lines": f"{len(part) / kloc:.2f}"})
    out += ["### Counting-rule results", md(pd.DataFrame(t))]

    t = []
    for g, label in GROUPS.items():
        c = counted[counted["group"] == g]
        t.append({"Group": label, "Counted findings, both tools (before)": len(c),
                  "Merged as duplicates": int(c["duplicate"].sum()),
                  "After merging": int(len(c) - c["duplicate"].sum()),
                  "Same file and line, different issue (kept)": int(c["same_line_other_issue"].sum())})
    out += ["### Cross-tool duplicates", md(pd.DataFrame(t))]
    if merged:
        out += ["Merged pairs (same file, same line, same underlying issue):", md(pd.DataFrame(merged))]

    t = []
    for g, label in GROUPS.items():
        x = f[f["group"] == g]
        cq = x[x["tool"] == "CodeQL"]
        we = cq["severity"].isin(["warning", "error"])
        t.append({"Group": label,
                  "Bandit B101": ((x["tool"] == "Bandit") & (x["rule"] == "B101")).sum(),
                  "Files with B101": x[(x["tool"] == "Bandit") & (x["rule"] == "B101")]["file"].nunique(),
                  "CodeQL warning+error, all": we.sum(),
                  "Of which tagged security (counted)": (we & cq["security_tag"]).sum(),
                  "Of which untagged (not counted)": (we & ~cq["security_tag"]).sum(),
                  "CodeQL recommendation (not counted)": (cq["severity"] == "recommendation").sum(),
                  "Recommendation tagged security": ((cq["severity"] == "recommendation") & cq["security_tag"]).sum()})
    out += ["### Reported separately or not counted", md(pd.DataFrame(t))]

    piv = f.assign(cnt=1).pivot_table(index=["tool", "rule", "severity", "cwes", "security_tag", "counted"], columns="group",
                                      values="cnt", aggfunc="sum", fill_value=0).reset_index()
    for g in GROUPS:
        if g not in piv:
            piv[g] = 0
    piv["_o"] = piv["aidev"] + piv["fu"]
    piv = piv.sort_values(["tool", "counted", "_o"], ascending=[True, False, False])
    piv["Security tag"] = [("n/a" if tool == "Bandit" else ("yes" if tag else "no")) for tool, tag in zip(piv["tool"], piv["security_tag"])]
    piv = piv.rename(columns={"tool": "Tool", "rule": "Rule", "severity": "Severity", "cwes": "CWE", "counted": "Counted",
                              "aidev": "Agentic", "fu": "Autocomplete"})
    piv["Counted"] = piv["Counted"].map({True: "yes", False: "no"})
    out += ["### Findings by rule (includes uncounted rows)", md(piv[["Tool", "Rule", "Severity", "CWE", "Security tag", "Counted", "Agentic", "Autocomplete"]])]

    e = dedup.assign(cwe=dedup["cwes_analysis"].where(dedup["cwes_analysis"] != "", "(no CWE)").str.split(";")).explode("cwe")
    if len(e):
        piv = e.assign(cnt=1).pivot_table(index="cwe", columns=["group", "tool"], values="cnt", aggfunc="sum", fill_value=0)
        t = pd.DataFrame({"CWE": piv.index})
        for g, short in [("aidev", "Agentic"), ("fu", "Autocomplete")]:
            for tool in ("Bandit", "CodeQL"):
                t[f"{short} {tool}"] = piv[(g, tool)].values if (g, tool) in piv.columns else 0
        t["_o"] = t["CWE"].str.extract(r"(\d+)").astype(float).fillna(1e9).iloc[:, 0]
        t = t.sort_values("_o").drop(columns="_o")
        out += ["### Counted findings by CWE (duplicates merged; merged findings under the CWE in SAME_ISSUE; a finding with several CWEs appears under each)", md(t)]

    per = []
    for g, idx in indexes.items():
        for _, r in idx.iterrows():
            x = f[(f["group"] == g) & (f["file"] == r["file"])]
            cq = x[x["tool"] == "CodeQL"]
            per.append({"group": g, "file": r["file"], "loc": r["loc"],
                        "bandit_counted": ((x["tool"] == "Bandit") & x["counted"]).sum(),
                        "bandit_b101": ((x["tool"] == "Bandit") & (x["rule"] == "B101")).sum(),
                        "codeql_counted": cq["counted"].sum(),
                        "codeql_untagged_warning_error": (cq["severity"].isin(["warning", "error"]) & ~cq["security_tag"]).sum(),
                        "codeql_recommendation": (cq["severity"] == "recommendation").sum()})
    per = pd.DataFrame(per)
    dup_per_file = counted[counted["duplicate"]].groupby(["group", "file"]).size()
    per["duplicates"] = [int(dup_per_file.get((g, fl), 0)) for g, fl in zip(per["group"], per["file"])]
    per["both_before_dedup"] = per["bandit_counted"] + per["codeql_counted"]
    per["both_counted"] = per["both_before_dedup"] - per["duplicates"]
    per["codeql_all_warning_error"] = per["codeql_counted"] + per["codeql_untagged_warning_error"]
    per.to_csv(p / "per_file.csv", index=False)

    t = []
    for g, label in GROUPS.items():
        x = per[per["group"] == g].set_index("file")
        for name, col in [("Bandit", "bandit_counted"), ("CodeQL (security-tagged)", "codeql_counted"), ("Both, duplicates removed", "both_counted"),
                          ("CodeQL all warning+error (not the counting rule)", "codeql_all_warning_error")]:
            t.append({"Group": label, "Measure": name, **concentration(x[col])})
    out += ["### How concentrated findings are", md(pd.DataFrame(t))]

    # Results by agent (AIDev) and by tool (Fu). Same counting rule.
    for g, col, title in [("aidev", "agent", "### Results by agent (agentic group)"), ("fu", "tool", "### Results by tool (autocomplete group)")]:
        if col not in indexes[g]:
            continue
        x = per[per["group"] == g].merge(indexes[g][["file", col]], on="file")
        t = []
        for name, part in sorted(x.groupby(col), key=lambda kv: -len(kv[1])):
            kloc = part["loc"].sum() / 1000
            t.append({col.capitalize(): name, "Files": len(part), "Lines": part["loc"].sum(),
                      "Bandit": part["bandit_counted"].sum(), "CodeQL (security-tagged)": part["codeql_counted"].sum(),
                      "Both (duplicates removed)": part["both_counted"].sum(),
                      "Files with ≥1": f"{(part['both_counted'] > 0).sum()}/{len(part)}",
                      "Per 1,000 lines": f"{part['both_counted'].sum() / kloc:.2f}",
                      "B101 (separate)": part["bandit_b101"].sum(),
                      "CodeQL untagged warning+error": part["codeql_untagged_warning_error"].sum()})
        out += [title, md(pd.DataFrame(t))]

    authors = p / "aidev_commit_authors.csv"
    if authors.exists():
        a = pd.read_csv(authors)
        m = per[per["group"] == "aidev"].merge(a, on="file")
        print(f"AIDev commit messages starting with Merge: {m['first_line_of_message'].fillna('').str.startswith('Merge').sum()}", file=sys.stderr)

    text = "\n\n".join(out) + "\n"
    (p / "report_tables.md").write_text(text, encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")   # the Windows console default can't print the >= sign
    print(text)


if __name__ == "__main__":
    main()
