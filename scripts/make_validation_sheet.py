"""
Draw counted findings for manual validation and write a labelling sheet. Labels are left empty.

Sample: 25 counted findings per group (duplicates merged, as in the analysis), seed 42.
Within each group the findings are shuffled with the seed and taken in order, skipping any finding
whose file already has 3 in the sheet, until 25 are drawn.

Blinding: the 50 drawn rows are then shuffled with a separate seed (--blind-seed, default 7), numbered
V01-V50, and the group column is removed. The file column shows only the file's original base name
(from path_in_repo / original_path in each sample_index.csv), without the agent/tool name, PR id or case
prefix, and with numbered-copy suffixes removed ("game 5.py" -> "game.py"). The id-to-group mapping and the full sample file name go to full/validation_key.csv.

Usage (from the project root):
    py -3.12 -I -B scripts/make_validation_sheet.py --full full --per-group 25 --max-per-file 3 --blind-seed 7
Writes full/validation_sheet.csv and full/validation_key.csv (UTF-8 with BOM, so Excel shows the code correctly).
"""
import argparse
import json
from collections import defaultdict
from pathlib import Path

import pandas as pd

GROUP_LABEL = {"aidev": "agentic", "fu": "autocomplete"}
GROUP_KEY = {v: k for k, v in GROUP_LABEL.items()}


def base_names(p: Path):
    """(group, sample file name) -> the file's base name in its original repository or dataset path."""
    a = pd.read_csv(p / "aidev_files" / "sample_index.csv", keep_default_na=False)
    u = pd.read_csv(p / "fu_files" / "sample_index.csv", keep_default_na=False)
    m = {("aidev", r.file): Path(r.path_in_repo).name for r in a.itertuples()}
    m.update({("fu", r.file): Path(r.original_path).name for r in u.itertuples()})
    return m


def messages(p: Path):
    """(group, file, line, rule) -> list of messages, in the order the tools reported them."""
    msg = defaultdict(list)
    for g in GROUP_LABEL:
        for r in json.loads((p / f"bandit_{g}.json").read_text(encoding="utf-8"))["results"]:
            msg[(g, Path(r["filename"]).name, int(r["line_number"]), r["test_id"])].append(r["issue_text"])
        run = json.loads((p / f"codeql_{g}.sarif").read_text(encoding="utf-8"))["runs"][0]
        for r in run["results"]:
            loc = r["locations"][0]["physicalLocation"]
            msg[(g, Path(loc["artifactLocation"]["uri"]).name, int(loc["region"]["startLine"]), r["rule"]["id"])].append(r["message"]["text"])
    return msg


def snippet(path: Path, line: int, before: int = 5, after: int = 5) -> str:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    lo, hi = max(1, line - before), min(len(lines), line + after)
    return "\n".join(f"{n:>5}{' >>' if n == line else '   '} {lines[n - 1]}" for n in range(lo, hi + 1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--full", default="full")
    ap.add_argument("--per-group", type=int, default=25)
    ap.add_argument("--max-per-file", type=int, default=3)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--blind-seed", type=int, default=7)
    args = ap.parse_args()
    p = Path(args.full)
    existing = p / "validation_sheet.csv"
    if existing.exists():
        old = pd.read_csv(existing, keep_default_na=False, encoding="utf-8-sig")
        if (old["true_positive (Y/N)"].astype(str) != "").any():
            raise SystemExit(f"{existing} already has labels; move it aside before regenerating")

    f = pd.read_csv(p / "findings_long.csv", keep_default_na=False)
    f["line"] = f["line"].astype(int)
    msg = messages(p)
    # Attach each finding's message, consuming the list in tool order (findings_long keeps that order)
    used = defaultdict(int)
    texts = []
    for _, r in f.iterrows():
        key = (r["group"], r["file"], r["line"], r["rule"])
        texts.append(msg[key][used[key]] if used[key] < len(msg[key]) else "")
        used[key] += 1
    f["message"] = texts
    pool = f[(f["counted"].astype(str) == "True") & (f["duplicate"].astype(str) != "True")]

    rows = []
    for g in GROUP_LABEL:
        part = pool[pool["group"] == g].sample(frac=1, random_state=args.seed)
        per_file = defaultdict(int)
        taken = 0
        for _, r in part.iterrows():
            if taken >= args.per_group:
                break
            if per_file[r["file"]] >= args.max_per_file:
                continue
            per_file[r["file"]] += 1
            taken += 1
            rows.append({"group": GROUP_LABEL[g], "file": r["file"], "line": r["line"], "tool": r["tool"], "rule": r["rule"],
                         "CWE": r["cwes_analysis"], "message": r["message"],
                         "code": snippet(p / f"{g}_files" / r["file"], r["line"])})
        if taken < args.per_group:
            raise SystemExit(f"Only {taken} findings available for {g} under the per-file cap")
        print(f"{g}: {taken} findings from {len(per_file)} files (pool {len(part)} findings in {part['file'].nunique()} files)")

    # Blind the sheet: shuffle the drawn rows with a separate seed, renumber, and move the group to a key file
    out = pd.DataFrame(rows).sample(frac=1, random_state=args.blind_seed).reset_index(drop=True)
    out.insert(0, "id", [f"V{i:02d}" for i in range(1, len(out) + 1)])
    # The sample file names carry the agent/tool, PR id or case prefix; show only the original base name
    base = base_names(p)
    out["base"] = [base[(GROUP_KEY[g], f)] for g, f in zip(out["group"], out["file"])]
    out[["id", "group", "file"]].to_csv(p / "validation_key.csv", index=False, encoding="utf-8-sig")
    print(out.groupby(["group", "tool"]).size().to_string())
    # Drop numbered-copy suffixes ("game 5.py" -> "game.py"); only Fu's dataset has them, so they would hint at the group
    out["file"] = out.pop("base").str.replace(r" \d+(?=\.py$)", "", regex=True)
    out = out.drop(columns="group")
    out["true_positive (Y/N)"] = ""
    out["note"] = ""
    out.to_csv(p / "validation_sheet.csv", index=False, encoding="utf-8-sig")
    print(f"Wrote {len(out)} rows to {p / 'validation_sheet.csv'} and the key to {p / 'validation_key.csv'}")
    print("missing messages:", (out["message"] == "").sum())


if __name__ == "__main__":
    main()
