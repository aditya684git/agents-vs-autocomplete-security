"""
Inventory of Fu et al.'s Python Repository-label files (read-only on the dataset).

Identification rule: a file is Python + Repository-label if its path inside the
dataset matches  souce-data/<tool>/repo/**/*.py  (case-insensitive on the label folder).

Usage (from the project root):
    py -3.12 -I scripts/fu_inventory.py --data dataset --out pilot/fu_repo_python_inventory.csv
"""
import argparse
import hashlib
import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.append(str(PROJECT_ROOT))
from extract_aidev_files import skip_path  # noqa: E402  (same filter as the agentic side)


def count_lines(raw: bytes) -> int:
    """Physical lines, counted like the AIDev side (blank lines and comments included)."""
    return len(raw.decode("utf-8", errors="replace").splitlines())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="dataset")
    ap.add_argument("--out", default="pilot/fu_repo_python_inventory.csv")
    args = ap.parse_args()

    root = Path(args.data) / "souce-data"
    rows = []
    for p in sorted(root.rglob("*.py")):
        rel = p.relative_to(root).as_posix()
        parts = rel.split("/")
        if parts[1].lower() != "repo":          # 2nd level is the label: repo or code
            continue
        raw = p.read_bytes()
        rows.append({
            "tool": parts[0],
            "path": rel,
            "name": parts[-1],
            "bytes": len(raw),
            "lines": count_lines(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
            "skip_path_raw": skip_path(rel),
        })
    df = pd.DataFrame(rows)
    df.to_csv(args.out, index=False)
    print(f"Python Repository-label files: {len(df)}")
    print(df["tool"].value_counts().to_string())


if __name__ == "__main__":
    main()
