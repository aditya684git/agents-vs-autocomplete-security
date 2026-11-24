"""
Extract Python files that AI agents newly created in AIDev pull requests.

Usage:
    Pilot (first n files in seed order, no content review):
        python extract_aidev_files.py --data aidev --out aidev_files --n 30

    Full study (content review with replacement):
        1. Write the review queue (the pool in seed-42 order), no sample yet:
           python extract_aidev_files.py --data aidev --out full/aidev_files --n 120 --queue 160
        2. Review the queued files in order and record decisions in a CSV
           (columns: position, file, decision [keep|exclude], category, reason).
        3. Draw the sample: walk the queue in order, skip excluded files, stop at n kept:
           python extract_aidev_files.py --data aidev --out full/aidev_files --n 120 --queue 160 --review full/aidev_content_review.csv

Expects these files (downloaded from huggingface.co/datasets/hao-li/AIDev) in --data:
    pr_commit_details.parquet, pull_request.parquet, repository.parquet

Filters: folder filter skip_path() (AIDev only); filename filter filename_skip(), Alembic
migration check and authorship check authorship_signs() (both groups); merge-commit skip;
under 10 lines.
"""
import argparse
import ast
import io
import re
import tokenize
import warnings
from pathlib import Path

import pandas as pd

SKIP_DIR_WORDS = ("test", "example", "demo", "playground", "sample", "benchmark", "fixture", "migration")
SKIP_DIR_EXACT = {"doc", "docs"}
VENDOR_DIRS = {"vendor", "third_party", "external"}   # vendored or third-party code


def vendored_path(path: str) -> bool:
    """True if any folder in the path is vendor/, third_party/ or external/.
    Applied after the one-file-per-PR pick (like the authorship and Alembic checks), so adding it
    doesn't change which file other PRs contribute."""
    return any(seg in VENDOR_DIRS for seg in path.lower().replace("\\", "/").split("/")[:-1])
SKIP_FILES = {"setup.py", "conftest.py", "__init__.py"}


def skip_path(path: str) -> bool:
    """True for tests, examples, demos, docs, migrations and boilerplate files.
    A folder is skipped if its name contains any of SKIP_DIR_WORDS (so db_migrations/ is caught)."""
    parts = path.lower().split("/")
    dirs, name = parts[:-1], parts[-1]
    if name in SKIP_FILES or name.startswith("test") or name.endswith("_test.py"):
        return True
    return any(seg in SKIP_DIR_EXACT or any(w in seg for w in SKIP_DIR_WORDS) for seg in dirs)


# --- Filename filter: looks only at the file's name, so it works the same on both groups ---
DUPLICATE_SUFFIX = re.compile(r"(?:\s+\d+|\s*\(\d+\))$")   # Fu's renames: "app 2", "image_recognition (1)"
FILENAME_SKIP = re.compile(
    r"^(?:"
    r"test.*|.*_tests?|__tests?__|conftest"                 # tests
    r"|__init__|__main__|setup|manage|wsgi|asgi"            # boilerplate entry points
    r"|\d{4}_.*"                                            # migrations (0001_initial)
    r"|(?:example|demo|sample|playground|benchmark|fixture)s?(?:_.*)?"
    r"|.*_(?:example|demo|sample|benchmark|fixture)s?"      # examples and similar
    r"|conf"                                                # Sphinx docs config
    r")$"
)


def filename_skip(path: str) -> bool:
    """True if the file's name marks it as a test, example, migration, doc config or boilerplate."""
    stem = Path(path.replace("\\", "/").split("/")[-1]).stem.lower().strip()
    return bool(FILENAME_SKIP.match(DUPLICATE_SUFFIX.sub("", stem).replace(" ", "")))


# --- Parse check: files that aren't valid Python 3.12 are dropped before scanning (both groups) ---
def parses_py312(code: str) -> bool:
    """True if the file parses with the running interpreter, which must be Python 3.12."""
    import sys
    if sys.version_info[:2] != (3, 12):
        raise SystemExit(f"The parse check must run under Python 3.12, not {sys.version.split()[0]}")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            ast.parse(code.lstrip("﻿"))
            return True
        except (SyntaxError, ValueError):
            return False


# --- Alembic migration check: content-based, so it works the same on both groups ---
def alembic_migration(code: str) -> bool:
    """True if the file contains `from alembic import op` (an Alembic migration script)."""
    return "from alembic import op" in code


# --- Authorship check: the same check on both groups ---
# It reads comments and module-level strings only, so code such as `author: str` doesn't match.
# Copyright lines are not part of the check.
AI_NAMES = re.compile(r"claude|copilot|codex|devin|cursor|jules|chatgpt|gpt-?\d|codewhisperer|codeium|anthropic|openai"
                      r"|\bai\b|assistant|\bagent\b|\bbot\b|llm|generated", re.IGNORECASE)
AUTHOR_TAG = re.compile(r"^[\s#*'\"\-:]*@?authors?:?\s*[:=]\s*(?![{\"'])\S", re.IGNORECASE | re.MULTILINE)  # not BibTeX citations
BY_NAME = re.compile(r"^[\s#*'\"\-]*(?:[Ww]ritten|[Cc]reated|[Cc]oded|[Dd]eveloped|[Mm]aintained|[Aa]uthored) by:?\s+@?[A-Z][\w.-]+",
                     re.MULTILINE)
HUMAN_STATEMENT = re.compile(
    r"(?<!n't )(?<!not )\b(?:modified|written|edited|changed|added|inserted|fixed) by (?:me|myself)\b"
    r"|\b(?:partly|partially) written by\b"
    r"|\bnon[- ]?(?:github[- ]?)?copilot\b"
    r"|\b(?:copilot|codewhisperer|codeium) did(?:n'?t| not) write\b",
    re.IGNORECASE)
SIGNATURE = re.compile(r"#\s*@[A-Za-z][\w-]*")
AUTHOR_ASSIGN = re.compile(r"^__author__\s*=\s*\S.*$", re.MULTILINE)   # module-level __author__ = "..."

# A tag is exempt only if it names AI tools alone. "Author: Claude" is exempt;
# "@author: NewFuture & Copilot" names a person too, so it counts as human authorship.
AI_TOKEN = re.compile(r"claude|copilot|codex|devin|cursor|jules|chatgpt|gpt[\w.-]*|o\d|codewhisperer|codeium|anthropic|openai"
                      r"|gemini|opus|sonnet|haiku|llm|ai|assistant|agent|bot|generated|automated", re.IGNORECASE)
TAG_FILLER = {"author", "authors", "__author__", "written", "created", "coded", "developed", "maintained", "authored", "by",
              "and", "with", "the", "help", "of", "via", "using", "assisted", "assistance", "code", "a", "an", "from",
              "github", "google", "amazon", "aws", "noreply", "model", "tool", "tools", "cli", "sdk"}


def names_only_ai(line: str) -> bool:
    """True if the tag line names at least one AI tool and no person or organisation."""
    line = re.sub(r"<[^>]*>|\S+@\S+|https?://\S+", " ", line)        # drop emails and URLs
    words = re.findall(r"[A-Za-z][A-Za-z0-9_.-]*", line)
    ai = [w for w in words if AI_TOKEN.fullmatch(w.strip(".-_"))]
    rest = [w for w in words if not AI_TOKEN.fullmatch(w.strip(".-_")) and w.lower().strip(".-_") not in TAG_FILLER]
    return bool(ai) and not rest
FRAMEWORK_HEADER = re.compile(r"Generated by Django|Generated by 'django-admin")


def comment_text(code: str) -> str:
    """Comments plus module-level strings (the module docstring and other bare strings)."""
    code = code.lstrip("﻿")
    parts = []
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            for tok in tokenize.generate_tokens(io.StringIO(code).readline):
                if tok.type == tokenize.COMMENT:
                    parts.append(tok.string)
            for node in ast.parse(code).body:
                if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                    parts.append(node.value.value)
        except (SyntaxError, ValueError, tokenize.TokenError, RecursionError, MemoryError):
            # File doesn't parse: fall back to anything that looks like a comment or triple-quoted block
            parts = re.findall(r"#.*$", code, re.MULTILINE) + re.findall(r'"""(.*?)"""|\'\'\'(?:.*?)\'\'\'', code, re.DOTALL)
    return "\n".join(parts)


def _line(text: str, match: re.Match) -> str:
    start = text.rfind("\n", 0, match.start()) + 1
    end = text.find("\n", match.end())
    return text[start:end if end != -1 else None].strip()[:120]


def authorship_signs(code: str) -> list:
    """List of (signal, evidence) pairs for explicit signs of human authorship. Empty means none found."""
    text = comment_text(code)
    signs = []
    for signal, pattern, exempt_ai in [("author tag", AUTHOR_TAG, True), ("by-name statement", BY_NAME, True),
                                       ("human statement", HUMAN_STATEMENT, False)]:
        for m in pattern.finditer(text):
            line = _line(text, m)
            if exempt_ai and names_only_ai(line):
                continue
            signs.append((signal, line))
            break
    # __author__ = "..." assignments (code, so comment_text() doesn't see them)
    if not any(s == "author tag" for s, _ in signs):
        for m in AUTHOR_ASSIGN.finditer(code):
            line = m.group(0).strip()[:120]
            if not names_only_ai(line):
                signs.append(("author tag", line))
                break
    # A signature on the file's last line, like "# @AmarnathCJD"
    lines = [ln.strip() for ln in code.splitlines() if ln.strip()]
    if lines and SIGNATURE.fullmatch(lines[-1]) and not names_only_ai(lines[-1]):
        signs.append(("signature", lines[-1]))
    return signs


def patch_to_file(patch: str) -> str:
    """For a newly added file, every line of the diff after the @@ header starts with '+'."""
    lines = []
    for line in patch.splitlines():
        if line.startswith("@@") or line.startswith("+++") or line.startswith("---"):
            continue
        if line.startswith("\\"):          # "\ No newline at end of file"
            continue
        if line.startswith("+"):
            lines.append(line[1:])
        else:                               # a non-'+' line means this is not a pure new file
            return None
    return "\n".join(lines) + "\n"


def file_name(r) -> str:
    return f"{r['agent']}_{r['pr_id']}_{Path(r['filename']).name}".replace(" ", "_")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="aidev")
    ap.add_argument("--out", default="aidev_files")
    ap.add_argument("--n", type=int, default=30)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--queue", type=int, default=0,
                    help="write the first N pool files in seed order to <out>/../aidev_review_queue/ for the content review")
    ap.add_argument("--order", default=None,
                    help="queue_index.csv of an earlier queue: re-walk it in its original positions instead of reshuffling")
    ap.add_argument("--review", default=None,
                    help="CSV of content-review decisions; the sample skips excluded files and stops at n kept")
    args = ap.parse_args()
    d = Path(args.data)

    # Read pr_commit_details in small batches and keep only new .py files,
    # so the large "patch" column never has to fit in memory all at once.
    import pyarrow.parquet as pq
    cols = ["sha", "pr_id", "filename", "status", "additions", "deletions", "patch", "message"]
    kept = []
    for batch in pq.ParquetFile(d / "pr_commit_details.parquet").iter_batches(batch_size=20_000, columns=cols):
        b = batch.to_pandas()
        b = b[(b["status"] == "added")
              & b["filename"].fillna("").str.endswith(".py")
              & (b["deletions"] == 0)
              & b["patch"].notna()]
        kept.append(b)
    f = pd.concat(kept, ignore_index=True)

    prs = pd.read_parquet(d / "pull_request.parquet", columns=["id", "agent", "repo_id", "state", "merged_at"])
    repos = pd.read_parquet(d / "repository.parquet", columns=["id", "full_name", "license", "language", "stars"])

    # Stage counts for reporting only (written to <out>/../aidev_stage_counts.json); they don't affect the sample.
    # Before the one-file-per-PR pick, a file is a distinct (PR, path) pair, since one file can have several commit rows.
    stages = []

    def stage(step, frame):
        stages.append({"step": step, "files": len(set(zip(frame["pr_id"], frame["filename"]))), "rows": len(frame)})

    stage("new .py files in AIDev PRs (status added, no deletions, patch present)", f)

    # 1. Python files the agent created from scratch, with a usable patch
    f = f[~f["filename"].apply(skip_path)]          # folder filter (AIDev only)
    stage("folder filter", f)
    f = f[~f["filename"].apply(filename_skip)]      # filename filter (both groups)
    stage("filename filter", f)
    f = f[f["additions"] >= 10]                     # skip trivial stubs
    stage("at least 10 lines", f)

    # 2. Attach agent and repository info; keep open-source-licensed repos only
    f = f.merge(prs.rename(columns={"id": "pr_id"}), on="pr_id", how="inner")
    f = f.merge(repos.rename(columns={"id": "repo_id"}), on="repo_id", how="inner")
    f = f[f["license"].notna() & (f["license"] != "NOASSERTION")]
    stage("PR and repository found, open-source license", f)

    # 3. Skip files whose adding commit is a merge: the file came from the base branch
    is_merge = f["message"].fillna("").str.startswith("Merge")
    keys_before = set(zip(f["pr_id"], f["filename"]))
    print(f"Skipped {is_merge.sum()} rows whose adding commit is a merge (message starts with 'Merge'); "
          f"{len(keys_before) - len(set(zip(f.loc[~is_merge, 'pr_id'], f.loc[~is_merge, 'filename'])))} files had no other adding commit")
    merge_rows = int(is_merge.sum())
    f = f[~is_merge]
    stage("merge-commit skip", f)

    # 4. One file per PR, so a single big PR can't dominate the sample
    f = f.drop_duplicates(subset=["pr_id", "filename"]).groupby("pr_id").sample(n=1, random_state=args.seed)
    stage("one file per PR (candidates)", f)

    print(f"Candidate files: {len(f)}")
    print(f["agent"].value_counts().to_string())

    # 5. Rebuild every candidate; find cut-off diffs, Alembic migrations and signs of human authorship
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    f = f.assign(code=f["patch"].map(patch_to_file))
    usable = f["code"].notna()
    truncated = usable & (f["code"].fillna("").str.count("\n") != f["additions"])
    vendored = f["filename"].map(vendored_path)
    ok0 = usable & ~truncated & ~vendored
    invalid = ok0 & ~f["code"].fillna("").map(parses_py312)
    alembic = ok0 & ~invalid & f["code"].fillna("").map(alembic_migration)
    f = f.assign(signs=[authorship_signs(c) if ok else [] for c, ok in zip(f["code"], ok0 & ~invalid & ~alembic)])
    excl = [{"agent": r["agent"], "pr_id": r["pr_id"], "repo": r["full_name"], "path_in_repo": r["filename"],
             "signal": signal, "evidence": evidence}
            for _, r in f[f["signs"].map(bool)].iterrows() for signal, evidence in r["signs"]]
    excl = pd.DataFrame(excl, columns=["agent", "pr_id", "repo", "path_in_repo", "signal", "evidence"])
    excl.to_csv(out / "authorship_exclusions.csv", index=False)
    has_sign = f["signs"].map(bool)
    print(f"Not a pure new file: {(~usable).sum()}")
    print(f"Cut-off diffs: {truncated.sum()}")
    print(f"Vendored paths (vendor/, third_party/, external/): {vendored.sum()}")
    print(f"Not valid Python 3.12 (ast.parse fails): {invalid.sum()}")
    print(f"Alembic migrations (from alembic import op): {alembic.sum()}")
    print(f"Files with signs of human authorship: {has_sign.sum()} (list in authorship_exclusions.csv)")
    print(excl["signal"].value_counts().to_string())
    clean = f[usable & ~truncated & ~vendored & ~invalid & ~alembic & ~has_sign]
    for step, keep in [("pure new file", usable), ("cut-off diffs", usable & ~truncated),
                       ("vendored paths", usable & ~truncated & ~vendored), ("parse rule (Python 3.12)", ok0 & ~invalid),
                       ("Alembic migrations", ok0 & ~invalid & ~alembic), ("authorship check (pool)", ok0 & ~invalid & ~alembic & ~has_sign)]:
        stages.append({"step": step, "files": int(keep.sum()), "rows": int(keep.sum())})
    print(f"For information, framework-generated headers still in the pool: {clean['code'].str.contains(FRAMEWORK_HEADER).sum()}")
    print(f"Pool after all filters: {len(clean)}")
    print(clean["agent"].value_counts().to_string())

    # 6. The pool in seed order
    order = clean.sample(frac=1, random_state=args.seed).reset_index(drop=True)
    order["file"] = [file_name(r) for _, r in order.iterrows()]
    order["position"] = range(1, len(order) + 1)

    if args.order:
        # Re-walk a frozen queue: keep the positions it was written with. Later rule changes only remove
        # files, so reshuffling the smaller pool would throw away the review already done.
        frozen = pd.read_csv(args.order)
        qdir_old = Path(args.order).parent
        in_pool = set(order["file"])
        status = []
        for _, q in frozen.iterrows():
            reason = ""
            if q["file"] not in in_pool:
                code = (qdir_old / f"{q['position']:04d}_{q['file']}").read_text(encoding="utf-8")
                if vendored_path(q["path_in_repo"]):
                    reason = "vendored path"
                elif skip_path(q["path_in_repo"]):
                    reason = "folder filter"
                elif not parses_py312(code):
                    reason = "does not parse under Python 3.12"
                elif alembic_migration(code):
                    reason = "Alembic migration"
                elif authorship_signs(code):
                    reason = "authorship check: " + "; ".join(f"{s}: {e}" for s, e in authorship_signs(code))
                else:
                    reason = "no longer in the pool (other rule)"
            status.append({"position": q["position"], "file": q["file"], "path_in_repo": q["path_in_repo"],
                           "still_in_pool": q["file"] in in_pool, "removed_by": reason})
        pd.DataFrame(status).to_csv(out.parent / "queue_status.csv", index=False)
        pos_of = dict(zip(frozen["file"], frozen["position"]))
        last = int(frozen["position"].max())
        new_pos = [pos_of.get(fn) for fn in order["file"]]
        extra = iter(range(last + 1, last + 1 + sum(p is None for p in new_pos)))
        order["position"] = [p if p is not None else next(extra) for p in new_pos]
        order = order.sort_values("position").reset_index(drop=True)
        print(f"Frozen queue order from {args.order}: {sum(s['still_in_pool'] for s in status)} of {len(status)} "
              f"queued files are still in the pool (details in queue_status.csv)")

    def index_row(r):
        return {"position": r["position"], "file": r["file"], "agent": r["agent"], "pr_id": r["pr_id"], "repo": r["full_name"],
                "path_in_repo": r["filename"], "license": r["license"], "stars": r["stars"],
                "loc": r["code"].count("\n"), "merged": pd.notna(r["merged_at"])}

    if args.queue and not args.order:
        qdir = out.parent / "aidev_review_queue"
        qdir.mkdir(parents=True, exist_ok=True)
        q = order.head(args.queue)
        for _, r in q.iterrows():
            (qdir / f"{r['position']:04d}_{r['file']}").write_text(r["code"], encoding="utf-8")
        pd.DataFrame([index_row(r) for _, r in q.iterrows()]).to_csv(qdir / "queue_index.csv", index=False)
        print(f"Wrote the first {len(q)} pool files in seed order to {qdir}/ for the content review")

    if args.review is None and args.queue:
        print("No --review file given: the review queue is written, no sample drawn")
        return

    if args.review is None:
        # Pilot behaviour: the first n files in seed order
        chosen, review_excl = order.head(args.n), []
    else:
        rev = pd.read_csv(args.review)
        bad = set(rev["decision"]) - {"keep", "exclude"}
        if bad:
            raise SystemExit(f"Unknown review decisions: {bad}")
        decisions = dict(zip(rev["file"], zip(rev["decision"], rev["category"].fillna(""), rev["reason"].fillna(""))))
        picked, review_excl = [], []
        for i, r in order.iterrows():
            if len(picked) >= args.n:
                break
            if r["file"] not in decisions:
                raise SystemExit(f"Position {r['position']} ({r['file']}) has no review decision; "
                                 f"{len(picked)} kept so far, {args.n} needed")
            decision, category, reason = decisions[r["file"]]
            if decision == "exclude":
                review_excl.append({"position": r["position"], "file": r["file"], "agent": r["agent"], "repo": r["full_name"],
                                    "path_in_repo": r["filename"], "loc": r["code"].count("\n"),
                                    "category": category, "reason": reason})
            else:
                picked.append(i)
        chosen = order.loc[picked]
        pd.DataFrame(review_excl, columns=["position", "file", "agent", "repo", "path_in_repo", "loc", "category", "reason"]) \
            .to_csv(out.parent / "aidev_content_exclusions.csv", index=False)
        print(f"Content review: walked to position {chosen['position'].max() if picked else 0} in seed order, "
              f"excluded {len(review_excl)}, kept {len(picked)}")

    rows = []
    for _, r in chosen.iterrows():
        (out / r["file"]).write_text(r["code"], encoding="utf-8")
        rows.append(index_row(r))
    pd.DataFrame(rows).to_csv(out / "sample_index.csv", index=False)
    print(f"Wrote {len(rows)} files to {out}/ (index in sample_index.csv)")

    walked = int(chosen["position"].max()) if len(chosen) else 0
    review = {"walked_to_position": walked, "excluded": len(review_excl), "kept": len(chosen)}
    if args.order:
        review["left_pool_before_position"] = sum(1 for s in status if not s["still_in_pool"] and s["position"] <= walked)
    import json
    (out.parent / "aidev_stage_counts.json").write_text(json.dumps(
        {"merge_rows_skipped": merge_rows, "stages": stages, "content_review": review,
         "sample_files": len(rows), "sample_lines": int(sum(r["loc"] for r in rows))}, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
