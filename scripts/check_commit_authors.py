"""
For each AIDev file in the pilot sample, find the commit that added it and report its
author and committer. Report only: this does not change the sample.

The row is chosen the same way extract_aidev_files.py chose it: same filters, first match
for (pr_id, filename) in file order. Files that were added by more than one commit in the
PR are flagged, because the extractor's choice is then the first of several.

Usage (from the project root):
    py -3.12 -I scripts/check_commit_authors.py --data aidev --sample pilot/aidev_files/sample_index.csv --out pilot/aidev_commit_authors.csv
"""
import argparse
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq


AGENT_LOGIN = r"^(?:copilot|claude|codex|devin|cursor|.*\[bot\]$)"
AI_TRAILER = r"co-authored-by:.*(?:claude|copilot|codex|devin|cursor|jules)|generated with.*claude|claude\.ai/code|chatgpt\.com/codex"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="aidev")
    ap.add_argument("--sample", default="pilot/aidev_files/sample_index.csv")
    ap.add_argument("--out", default="pilot/aidev_commit_authors.csv")
    args = ap.parse_args()
    d = Path(args.data)

    sample = pd.read_csv(args.sample)
    keys = set(zip(sample["pr_id"], sample["path_in_repo"]))
    pr_ids = set(sample["pr_id"])

    cols = ["sha", "pr_id", "author", "committer", "message", "filename", "status", "additions", "deletions", "patch"]
    kept = []
    all_commits = []
    for batch in pq.ParquetFile(d / "pr_commit_details.parquet").iter_batches(batch_size=20_000, columns=cols):
        b = batch.to_pandas()
        b = b[b["pr_id"].isin(pr_ids)]
        if b.empty:
            continue
        all_commits.append(b[["pr_id", "sha", "author", "committer"]])
        match = [(p, f) in keys for p, f in zip(b["pr_id"], b["filename"])]
        b = b[match]
        b = b[(b["status"] == "added") & (b["deletions"] == 0) & b["patch"].notna()
              & ~b["message"].fillna("").str.startswith("Merge")]
        kept.append(b.drop(columns=["patch"]))
    rows = pd.concat(kept, ignore_index=True)
    commits = pd.concat(all_commits, ignore_index=True).drop_duplicates(subset=["pr_id", "sha"])

    prs = pd.read_parquet(d / "pull_request.parquet", columns=["id", "agent", "user"])
    prs = prs[prs["id"].isin(pr_ids)].rename(columns={"id": "pr_id", "user": "pr_user"})

    n_added = rows.groupby(["pr_id", "filename"]).size().rename("n_added_rows").reset_index()
    first = rows.drop_duplicates(subset=["pr_id", "filename"]).merge(n_added, on=["pr_id", "filename"])
    out = sample[["file", "agent", "pr_id", "path_in_repo", "loc"]].merge(
        first, left_on=["pr_id", "path_in_repo"], right_on=["pr_id", "filename"], how="left"
    ).merge(prs[["pr_id", "pr_user"]], on="pr_id", how="left")
    out["author_equals_committer"] = out["author"] == out["committer"]
    out["additions_match_loc"] = out["additions"] == out["loc"]
    out["first_line_of_message"] = out["message"].fillna("").str.split("\n").str[0].str[:90]
    out["author_is_agent_identity"] = out["author"].fillna("").str.contains(AGENT_LOGIN, case=False, regex=True)
    out["committer_is_agent_identity"] = out["committer"].fillna("").str.contains(AGENT_LOGIN, case=False, regex=True)
    out["message_has_ai_trailer"] = out["message"].fillna("").str.contains(AI_TRAILER, case=False, regex=True)
    out[["file", "agent", "pr_id", "sha", "author", "committer", "author_equals_committer", "pr_user",
         "author_is_agent_identity", "committer_is_agent_identity", "message_has_ai_trailer",
         "n_added_rows", "additions_match_loc", "first_line_of_message"]].to_csv(args.out, index=False)

    pd.set_option("display.width", 170)
    pd.set_option("display.max_rows", 100)
    pd.set_option("display.max_colwidth", 30)
    print(out[["agent", "author", "committer", "pr_user", "n_added_rows", "additions_match_loc"]].to_string())
    print("\nmatched rows:", out["sha"].notna().sum(), "of", len(out))
    print("author != committer:", (~out["author_equals_committer"]).sum())
    print("\nAuthor by agent:")
    print(out.groupby(["agent", "author"], dropna=False).size().to_string())
    print("\nCommitter:")
    print(out["committer"].value_counts(dropna=False).to_string())
    print("\nAuthor is an agent identity:", out["author_is_agent_identity"].sum())
    print("Committer is an agent identity:", out["committer_is_agent_identity"].sum())
    print("Commit message has an AI trailer or mention:", out["message_has_ai_trailer"].sum())
    print("Any of the three:", (out["author_is_agent_identity"] | out["committer_is_agent_identity"] | out["message_has_ai_trailer"]).sum())
    print(pd.crosstab(out["agent"], [out["author_is_agent_identity"] | out["message_has_ai_trailer"]]).to_string())
    print("\nAll commits in the 30 sampled PRs, authors:", len(commits))
    print(commits["author"].value_counts(dropna=False).head(30).to_string())


if __name__ == "__main__":
    main()
