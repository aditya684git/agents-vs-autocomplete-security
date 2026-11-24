# Replication package: security weaknesses in agentic vs autocomplete Python files

This package contains the scripts, intermediate files, results, figures and tables for the study's two research questions, RQ1 and RQ2.

- **RQ1:** do Python files written by agentic tools have security weaknesses more or less often than files written with autocomplete tools? Measured as the share of files with ≥1 finding, and as findings per 1,000 lines.
- **RQ2:** do the types of weaknesses (CWE families) differ between the two groups?

The two groups have 118 files each:
- **Agentic:** files created by coding agents in pull requests, from the AIDev dataset.
- **Autocomplete:** Python Repository-label files from Fu et al.'s released dataset.

## Layout

Run every command from this folder. The paths are the ones the scripts expect.

| Path | Contents |
|---|---|
| `extract_aidev_files.py` | Builds the agentic sample from AIDev: rebuilds new `.py` files from PR diffs, applies the filters, walks the frozen seed-42 order through the content-review decisions |
| `scripts/fu_inventory.py` | Lists Fu et al.'s Python Repository-label files (`souce-data/<tool>/repo/**/*.py`) |
| `scripts/sample_fu_files.py` | Applies the filters and listed exclusions to the Fu files (`APPROVED_22`, `CONTENT_REVIEW`, `AUTHOR_PUT_BACK`) |
| `scripts/check_commit_authors.py` | Records commit author, committer and message for each agentic file (reported only, not a filter) |
| `scripts/summarize_results.py` | Reads Bandit and CodeQL output, applies the counting and duplicate rules, and writes the per-finding and per-file tables |
| `scripts/run_stats.py` | All statistical tests |
| `scripts/make_validation_sheet.py` | Draws and blinds the 50-finding validation sample |
| `scripts/validation_agreement.py` | False-positive rates and inter-rater agreement |
| `scripts/make_figures.py` | Paper figures and LaTeX tables |
| `pilot/fu_repo_python_inventory.csv` | Inventory of the 191 Fu Repository-label Python files. The folder name is kept because the scripts read this path. |
| `full/` | Samples, tool output, results (described below) |
| `paper_figures/` | `figs/` (PDF + PNG) and `tables/` (`.tex`) |

## Data sources

The raw datasets aren't included. Place them as follows:

- **AIDev:** `aidev/pr_commit_details.parquet`, `aidev/pull_request.parquet`, `aidev/repository.parquet`. Source: H. Li, H. Zhang and A. E. Hassan, "AIDev: Studying AI coding agents on GitHub," arXiv:2602.09185 (MSR 2026), <https://arxiv.org/abs/2602.09185>.
- **Fu et al.:** the released dataset under `dataset/` (the scripts read `dataset/souce-data/...`; the folder name is spelled that way in the dataset). Source: Y. Fu et al., "Dataset of the paper: Security weaknesses of Copilot-generated code in GitHub projects: An empirical study," Zenodo, v2, 2024, <https://doi.org/10.5281/zenodo.14565942>.

The sampled files themselves are included:
- `full/aidev_files/`: 118 files. Repository, PR, path and license for each are in `sample_index.csv`; only open-source-licensed repositories were used.
- `full/fu_files/`: 118 files, from Fu et al.'s dataset.

## Environment

| Tool | Version |
|---|---|
| Python | 3.12.0 (`py -3.12` on Windows) |
| pandas / numpy / pyarrow | 3.1.1 / 2.5.4 / 26.0.1 |
| scipy / statsmodels | 1.18.1 / 0.15.0 |
| matplotlib | 3.11.2 |
| Bandit | 1.9.4 (all rules, default settings) |
| CodeQL CLI | 2.27.4, with `codeql/python-queries` 1.9.0 and the `python-security-and-quality.qls` suite |

CodeQL must use Python 3.12. On Windows, set `PY_PYTHON=3.12` and `PY_PYTHON3=3.12`; otherwise the `py` launcher may pick a newer version.

## Reproducing the results

Steps 1–3 need the raw datasets. They rewrite `full/aidev_files/`, `full/fu_files/` and their exclusion lists, and reproduce the included versions.

```
# 1. Fu inventory and sample (all files that pass the filters)
py -3.12 -I scripts/fu_inventory.py --data dataset --out pilot/fu_repo_python_inventory.csv
py -3.12 -I -B scripts/sample_fu_files.py --data dataset --inventory pilot/fu_repo_python_inventory.csv --out full/fu_files --n 0

# 2. Agentic sample: walk the frozen seed-42 order with the content-review decisions
py -3.12 -I -B extract_aidev_files.py --data aidev --out full/aidev_files --n 118 --order full/aidev_review_queue/queue_index.csv --review full/aidev_content_review.csv

# 3. Commit authorship (reported only)
py -3.12 -I scripts/check_commit_authors.py --data aidev --sample full/aidev_files/sample_index.csv --out full/aidev_commit_authors.csv

# 4. Bandit
py -3.12 -m bandit -q -r full/aidev_files -f json -o full/bandit_aidev.json
py -3.12 -m bandit -q -r full/fu_files -f json -o full/bandit_fu.json

# 5. CodeQL, for <group> = aidev and fu (Python needs no build)
codeql database create <db_dir>/full_<group> --language=python --build-mode=none --source-root=full/<group>_files --overwrite
codeql database analyze <db_dir>/full_<group> codeql/python-queries:codeql-suites/python-security-and-quality.qls --format=sarif-latest --output=full/codeql_<group>.sarif --threads=0

# 6. Counting, statistics, validation, figures
py -3.12 -I -B scripts/summarize_results.py --pilot full
py -3.12 -I -B scripts/run_stats.py --full full
py -3.12 -I -B scripts/validation_agreement.py --full full
py -3.12 -I -B scripts/make_figures.py --full full --out paper_figures
```

**Checked:** step 6 run on this package reproduces every included output byte for byte, except the figure PDFs. Those embed creation timestamps; with `SOURCE_DATE_EPOCH` set to a fixed value, they are also identical between runs.

**Validation sheet:** `scripts/make_validation_sheet.py --full full --per-group 25 --max-per-file 3 --blind-seed 7` drew the sheet. It refuses to overwrite a labelled sheet, so move `full/validation_sheet.csv` aside before regenerating it.

## Rules (where they are implemented)

- **Agentic files** (`extract_aidev_files.py`):
  - **Which files:** `.py` files with status `added` and no deletions, rebuilt from the PR diff.
  - **Skipped before the pick:** files whose adding commit is a merge (message starts with `Merge`), files in test/example/demo/sample/benchmark/fixture/migration/doc folders (`skip_path`), files matched by the filename filter (`filename_skip`), files under 10 lines, and files from repositories without an open-source license.
  - **Pick:** one file per PR (seed 42).
  - **Skipped after the pick:** cut-off diffs, vendored paths (`vendor/`, `third_party/`, `external/`), files that don't parse under Python 3.12, Alembic migrations, and files with signs of human authorship (`authorship_signs`).
  - **Sample:** the pool is shuffled with seed 42 and frozen in `full/aidev_review_queue/queue_index.csv`. The sample is the first 118 files in that order that pass the content review (`full/aidev_content_review.csv`; exclusions with reasons in `full/aidev_content_exclusions.csv`).
- **Autocomplete files** (`scripts/sample_fu_files.py`):
  - **Exclusions, in order:** the filename filter, files under 10 lines, 22 listed files (human authorship, unfilled templates or framework boilerplate), Alembic migrations, files that don't parse under Python 3.12, the authorship check, and the content review (`CONTENT_REVIEW`, with 4 files returned to the pool in `AUTHOR_PUT_BACK`).
  - **Sample:** all 118 remaining files. Every exclusion is listed in `full/fu_exclusions.csv`.
- **Counting** (`scripts/summarize_results.py`):
  - **Bandit:** every rule counts except B101 (`assert_used`), which is reported separately.
  - **CodeQL:** only `warning` and `error` results tagged `security` count.
  - **Cross-tool duplicates:** same file, same line, same underlying issue = one finding. That means a shared CWE, or the listed pair B201 / `py/flask-debug`, which is filed under CWE-489.
- **Statistics** (`scripts/run_stats.py`; alpha = 0.05, two-sided):
  - **RQ1:** Pearson χ² without continuity correction (Fisher's exact if any expected count < 5), with the odds ratio and Woolf CI. Logistic regression `has_finding ~ group + log(lines)`. Mann-Whitney U on findings per 1,000 lines, with rank-biserial r and a bootstrap CI (10,000 resamples, seed 42).
  - **RQ2:** Fisher's exact test per CWE family (top 5 plus Other) with Holm adjustment, and an overall Monte Carlo permutation test (10,000 permutations).
  - **Sensitivity analyses:** Bandit only, CodeQL only, excluding B311, Bandit MEDIUM/HIGH plus CodeQL, and each group's 2 highest-finding files removed.

## Outputs in `full/`

| File | Contents |
|---|---|
| `aidev_files/`, `fu_files/` | The two samples, each with `sample_index.csv`; `aidev_files/authorship_exclusions.csv` lists authorship exclusions |
| `aidev_review_queue/` | Frozen seed-42 queue (first 160 pool files) and `queue_index.csv` |
| `queue_status.csv` | Queued files that left the pool under later rules, and why |
| `aidev_stage_counts.json`, `aidev_extract_output.txt`, `fu_sample_output.txt` | Files left after each filtering step |
| `aidev_content_review.csv`, `aidev_content_exclusions.csv`, `fu_exclusions.csv`, `fu_pool.csv` | Review decisions and exclusions with reasons |
| `bandit_*.json`, `codeql_*.sarif` | Raw tool output |
| `findings_long.csv`, `per_file.csv`, `report_tables.md` | Every finding with counting and duplicate flags; per-file counts; summary tables |
| `aidev_commit_authors.csv`, `aidev_commit_authors_output.txt` | Commit authorship check (report only) |
| `STATS.md`, `stats_results.json`, `stats_file_level.csv` | Statistical results (readable and unrounded) and the file-level data they use |
| `validation_*.csv`, `VALIDATION.md`, `validation_results.json` | Validation sample, labels, key and results (see below) |

The CodeQL SARIF files record the local install path of the query packs, as CodeQL writes it. This doesn't affect any result.

## Validation

**Sample:** 50 counted findings, 25 per group (seed 42, at most 3 per file). The sheet was blinded:
- **Rows:** shuffled with seed 7 and numbered V01–V50.
- **Group column:** removed.
- **File names:** reduced to their original base names.

The id-to-group mapping is in `full/validation_key.csv`.

**Labels:**
- **The author's labels are final:** they are in `full/validation_sheet.csv` (true positive Y/N, confidence, note), with the same list in `full/validation_labels.csv`. The author labelled the sheet without opening `validation_claude.csv` or `validation_key.csv` until finished.
- **Second rater:** `full/validation_claude.csv` was produced on 2026-11-09 by a separate, fresh Claude Code session. Its labels were used only to measure agreement (Cohen's kappa).
  - **What it was given:** only the prompt below. It wasn't told the purpose of the labels, or that another rater would label the same sheet.
  - **What it saw:** it labelled from the blinded sheet. It reported listing the folder's contents once, so it saw file names, but it didn't open `validation_key.csv` or any of the other files the prompt names.
  - **Column name:** the prompt listed the column as "true_positive (Y/N)", where "(Y/N)" described the allowed values. The session named the column "true_positive", and the analysis reads the actual column name.

Exact prompt given to the second-rater session:

```
Label the 50 static-analysis findings in full/validation_sheet.csv (V01-V50) as true or false positives.

Judge each row only from the sheet itself: file name, rule, CWE, message and code snippet. To keep the labelling blind to group, do NOT open full/validation_key.csv or any file that reveals which group a row belongs to (including sample_index.csv files, findings_long.csv, per_file.csv, RESULTS.md, STATS.md).
Do NOT edit full/validation_sheet.csv. Write your labels to a new file instead.

For each row, answer: "Could this actually cause a security problem in this code?"
- Y = a real security weakness here: untrusted input, an attacker or real data could plausibly make it cause harm, even in a small way.
- N = harmless in this context, or not a security issue at all.
When unsure, give your best guess and mark confidence as low.

Use these guidelines:
- B311 random: Y for passwords, tokens, keys, IDs; N for games, dice, shuffling, test data.
- B113 no timeout: Y for servers, bots or unattended services; N for one-off scripts calling a known API.
- B404 import subprocess: N (import only).
- B603/B607/B605 running commands: Y if the command includes user input or external data; N if fixed/hardcoded.
- B110 try/except/pass: Y if it hides security-relevant errors (e.g. auth failures); N for ordinary cleanup.
- B108 /tmp: Y for shared or sensitive files; N for throwaway local files.
- B104 bind 0.0.0.0: Y for a real network service; N for local development.
- B201 / py/flask-debug: Y if the app could be deployed; N if clearly local-only.
- B324 weak hash: Y for passwords/security; N for caching or checksums.
- B301/B403 pickle: Y if loading untrusted data; N for the program's own local files.
- py/clear-text-logging-sensitive-data: Y if passwords, tokens or keys are actually logged.
- py/stack-trace-exposure: Y if a web app returns the trace to clients.
- Any other rule: apply the same question.

Output: full/validation_claude.csv with columns id, true_positive (Y/N), confidence (high/low), reason (one short sentence). Then stop and tell me it's done. Don't compute any statistics.
```

## Figures and tables

All are generated by `scripts/make_figures.py`:
- **Figures:** 3.5 in wide, 8 pt Times-like serif, grayscale.
- **Tables:** IEEEtran style. The preamble needs `\usepackage{array}`.
- **Captions:** the same as in the paper.

| Item | Data |
|---|---|
| `figs/fig_pipeline` | `full/aidev_stage_counts.json`; `pilot/fu_repo_python_inventory.csv` + `full/fu_exclusions.csv` |
| `figs/fig_cwe_families` | `full/stats_results.json` (`rq2_families`) |
| `figs/fig_sensitivity` | `full/stats_results.json` (`sensitivity`, `rq1_logistic`) |
| `tables/tab_sample.tex` | `full/per_file.csv`, both `sample_index.csv` files |
| `tables/tab_rq1.tex`, `tables/tab_rq2.tex` | `full/stats_results.json` |
| `tables/tab_validation.tex` | `full/validation_results.json` |
| `figs/shown_values.json` | Every number drawn in the figures |

**Rounding:** figures and tables round to 2 decimals from the unrounded values in the JSON files, so three values differ from rounding `STATS.md`'s 3-decimal text:
- CodeQL-only upper CI: 0.95 (0.95500).
- MEDIUM/HIGH OR: 0.42 (0.42462).
- Top-2-removed upper CI: 0.60 (0.60469).

**CWE family display labels** (figure and `tab_rq2`) → names in `STATS.md`:

| Display label | Name in `STATS.md` |
|---|---|
| Code/command injection | Command and code injection |
| Resource consumption | Uncontrolled resource consumption |
| Exception handling | Improper exception handling |
| Info. exposure | Sensitive information exposure |

Weak randomness and Other are unchanged.
