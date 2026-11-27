# Replication package: security weaknesses in agentic and autocomplete Python code

This package accompanies the paper and contains what is needed to reproduce its results: the sampling scripts, the two file samples, the raw Bandit and CodeQL output, the counting and statistics scripts, the manual validation, and the scripts that draw the paper's figures and tables.

The study asks two questions. RQ1 asks whether Python files written by agentic coding tools contain security weaknesses more or less often than files written with autocomplete tools, measured as the share of files with at least one finding and as findings per 1,000 lines. RQ2 asks whether the kinds of weakness, grouped into CWE families, differ between the two groups. Each group has 118 files. The agentic files were created by coding agents in pull requests from the AIDev dataset; the autocomplete files are the Python Repository-label files from Fu et al.'s dataset.

## 1. Contents

| Path | Contents |
|---|---|
| `extract_aidev_files.py` | Builds the agentic sample from AIDev: rebuilds new `.py` files from PR diffs, applies the filters, and walks the frozen seed-42 order through the content-review decisions |
| `scripts/fu_inventory.py` | Lists Fu et al.'s Python Repository-label files (`souce-data/<tool>/repo/**/*.py`) |
| `scripts/sample_fu_files.py` | Applies the filters and listed exclusions to the Fu files |
| `scripts/check_commit_authors.py` | Records commit author, committer and message for each agentic file (reported only, not a filter) |
| `scripts/summarize_results.py` | Reads the Bandit and CodeQL output, applies the counting and duplicate rules, and writes the per-finding and per-file tables |
| `scripts/run_stats.py` | All statistical tests |
| `scripts/make_validation_sheet.py` | Draws and blinds the 50-finding validation sample |
| `scripts/validation_agreement.py` | False-positive rates and inter-rater agreement |
| `scripts/make_figures.py` | Figures and LaTeX tables for the paper |
| `pilot/fu_repo_python_inventory.csv` | Inventory of the 191 Fu Repository-label Python files (the folder keeps its original name because the scripts read this path) |
| `full/` | Samples, tool output and results (Section 6) |
| `paper_figures/` | Figures in `figs/` (PDF and PNG) and tables in `tables/` (`.tex`) |

All commands are run from the package root, since the scripts use these relative paths.

## 2. Data

The raw datasets are not redistributed. To rerun the sampling, place them as follows.

- AIDev: `aidev/pr_commit_details.parquet`, `aidev/pull_request.parquet` and `aidev/repository.parquet`, from H. Li, H. Zhang and A. E. Hassan, "AIDev: Studying AI coding agents on GitHub," arXiv:2602.09185 (MSR 2026), <https://arxiv.org/abs/2602.09185>.
- Fu et al.: the released dataset under `dataset/`, from Y. Fu et al., "Dataset of the paper: Security weaknesses of Copilot-generated code in GitHub projects: An empirical study," Zenodo, v2, 2024, <https://doi.org/10.5281/zenodo.14565942>. The scripts read `dataset/souce-data/...`, which is how the folder is spelled in the dataset.

The sampled files are included. `full/aidev_files/` holds the 118 agentic files, and its `sample_index.csv` gives the repository, PR, path and license of each; only repositories under an open-source license were used. `full/fu_files/` holds the 118 autocomplete files.

## 3. Environment

| Tool | Version |
|---|---|
| Python | 3.12.0 (`py -3.12` on Windows) |
| pandas / numpy / pyarrow | 3.1.1 / 2.5.4 / 26.0.1 |
| scipy / statsmodels | 1.18.1 / 0.15.0 |
| matplotlib | 3.11.2 |
| Bandit | 1.9.4 (all rules, default settings) |
| CodeQL CLI | 2.27.4, with `codeql/python-queries` 1.9.0 and the `python-security-and-quality.qls` suite |

CodeQL must analyse the code as Python 3.12. On Windows, set `PY_PYTHON=3.12` and `PY_PYTHON3=3.12`, otherwise the `py` launcher may pick a newer version.

## 4. Reproducing the results

Steps 1–3 need the raw datasets. They rewrite `full/aidev_files/`, `full/fu_files/` and their exclusion lists, and reproduce the included versions. Step 6 needs only this package. Running it reproduces every included output byte for byte except the figure PDFs, which embed a creation timestamp; with `SOURCE_DATE_EPOCH` set to a fixed value, those are identical between runs as well.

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

The validation sheet was drawn with `scripts/make_validation_sheet.py --full full --per-group 25 --max-per-file 3 --blind-seed 7`. The script refuses to overwrite a sheet that already has labels, so move `full/validation_sheet.csv` aside before regenerating it.

## 5. Method details

### Agentic sample (`extract_aidev_files.py`)

Candidates are `.py` files that a pull request adds (status `added`, no deletions), rebuilt from the PR diff. Before one file is picked per PR, the script skips files whose adding commit is a merge (message starting with `Merge`), files in test, example, demo, sample, benchmark, fixture, migration or documentation folders (`skip_path`), files caught by the filename filter (`filename_skip`), files under 10 lines, and files from repositories without an open-source license. One file per PR is then picked with seed 42. After the pick, it drops cut-off diffs, vendored paths (`vendor/`, `third_party/`, `external/`), files that do not parse under Python 3.12, Alembic migrations, and files with signs of human authorship (`authorship_signs`).

The remaining pool is shuffled with seed 42 and the order is frozen in `full/aidev_review_queue/queue_index.csv`. The sample is the first 118 files in that order that pass the content review. The review decisions are in `full/aidev_content_review.csv`, and the excluded files with their reasons in `full/aidev_content_exclusions.csv`.

### Autocomplete sample (`scripts/sample_fu_files.py`)

The exclusions are applied in this order: the filename filter; files under 10 lines; 22 files excluded on manual inspection for explicit signs of human authorship, unfilled templates or framework-generated boilerplate (`MANUAL_EXCLUSIONS`); Alembic migrations; files that do not parse under Python 3.12; the authorship check; and the content review (`CONTENT_REVIEW`). Four files whose only sign of test code is a "test" or "experiment" comment were kept (`KEPT_AFTER_REVIEW`), since such a comment usually means the person was trying out the tool. All 118 files that remain are used, and every exclusion is listed in `full/fu_exclusions.csv`.

### Counting findings (`scripts/summarize_results.py`)

Every Bandit rule counts except B101 (`assert_used`), which is reported separately. For CodeQL, only results at `warning` or `error` level that carry the `security` tag count. When both tools report the same underlying issue on the same line of the same file, it counts as one finding. "The same issue" means the two results share a CWE, or form the listed pair B201 / `py/flask-debug`, which is filed under CWE-489.

### Statistics (`scripts/run_stats.py`)

All tests are two-sided with alpha = 0.05. For RQ1, the share of files with a finding is compared with Pearson's χ² test without continuity correction (Fisher's exact test if any expected count is below 5), reported with the odds ratio and Woolf confidence interval. A logistic regression `has_finding ~ group + log(lines)` adjusts for file size, and findings per 1,000 lines are compared with the Mann-Whitney U test, reported with the rank-biserial r and a bootstrap confidence interval (10,000 resamples, seed 42). For RQ2, each of the five most common CWE families and the pooled "Other" family is tested with Fisher's exact test and Holm adjustment, and the overall difference with a Monte Carlo permutation test (10,000 permutations).

The sensitivity analyses repeat RQ1 with Bandit only, with CodeQL only, without B311, with Bandit MEDIUM/HIGH findings plus CodeQL, and with each group's two highest-finding files removed.

## 6. Output files in `full/`

| File | Contents |
|---|---|
| `aidev_files/`, `fu_files/` | The two samples, each with `sample_index.csv`; `aidev_files/authorship_exclusions.csv` lists the authorship exclusions |
| `aidev_review_queue/` | The frozen seed-42 queue (first 160 pool files) and `queue_index.csv` |
| `queue_status.csv` | Queued files that later left the pool under another rule, and why |
| `aidev_stage_counts.json`, `aidev_extract_output.txt`, `fu_sample_output.txt` | Files remaining after each filtering step |
| `aidev_content_review.csv`, `aidev_content_exclusions.csv`, `fu_exclusions.csv`, `fu_pool.csv` | Review decisions and exclusions, with reasons |
| `bandit_*.json`, `codeql_*.sarif` | Raw tool output |
| `findings_long.csv`, `per_file.csv`, `report_tables.md` | Every finding with its counting and duplicate flags, per-file counts, and summary tables |
| `aidev_commit_authors.csv`, `aidev_commit_authors_output.txt` | Commit authorship check (reported only) |
| `STATS.md`, `stats_results.json`, `stats_file_level.csv` | Statistical results (rounded for reading, and unrounded) and the file-level data they use |
| `validation_*.csv`, `VALIDATION.md`, `validation_results.json` | Validation sample, labels, key and results (Section 7) |

The CodeQL SARIF files contain the local install path of the query packs, as CodeQL records it; this does not affect any result.

## 7. Validation

A sample of 50 counted findings, 25 from each group (seed 42, at most three per file), was labelled as true or false positives. Before labelling, the sheet was blinded: the rows were shuffled with seed 7 and numbered V01–V50, the group column was removed, and file names were reduced to their original base names. The mapping from ID to group is kept separately in `full/validation_key.csv`.

The author's labels are final. They are in `full/validation_sheet.csv` (true positive Y/N, confidence and a note), and the same labels are in `full/validation_labels.csv`. The author did not open `validation_claude.csv` or `validation_key.csv` until labelling was finished.

A second set of labels, used only to measure agreement (Cohen's κ), is in `full/validation_claude.csv`. It was produced on 2026-11-09 by a Claude Code session with no prior context, which was given only the prompt below and was not told what the labels were for or that another rater would label the same sheet. It labelled from the blinded sheet. It reported listing the folder's contents once, so it saw the file names, but it did not open `validation_key.csv` or any of the other files the prompt names. The prompt describes the output column as "true_positive (Y/N)", where "(Y/N)" gives the allowed values; the session named the column `true_positive`, which is the name the analysis reads.

The prompt, verbatim:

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

## 8. Figures and tables

All figures and tables are generated by `scripts/make_figures.py`. Figures are 3.5 in wide, in an 8 pt Times-like serif font and grayscale. Tables use IEEEtran style and need `\usepackage{array}` in the preamble. Captions are the same as in the paper.

| Item | Data |
|---|---|
| `figs/fig_pipeline` | `full/aidev_stage_counts.json`; `pilot/fu_repo_python_inventory.csv` and `full/fu_exclusions.csv` |
| `figs/fig_cwe_families` | `full/stats_results.json` (`rq2_families`) |
| `figs/fig_sensitivity` | `full/stats_results.json` (`sensitivity`, `rq1_logistic`) |
| `tables/tab_sample.tex` | `full/per_file.csv` and both `sample_index.csv` files |
| `tables/tab_rq1.tex`, `tables/tab_rq2.tex` | `full/stats_results.json` |
| `tables/tab_validation.tex` | `full/validation_results.json` |
| `figs/shown_values.json` | Every number drawn in the figures |

The figures and tables round to two decimals from the unrounded values in the JSON files. Three values therefore differ from what rounding the three-decimal text in `STATS.md` would give: the CodeQL-only upper CI is 0.95 (0.95500), the MEDIUM/HIGH odds ratio is 0.42 (0.42462), and the top-2-removed upper CI is 0.60 (0.60469).

The figure and `tab_rq2` use shorter labels for four CWE families. In `STATS.md` these are "Command and code injection" (shown as Code/command injection), "Uncontrolled resource consumption" (Resource consumption), "Improper exception handling" (Exception handling) and "Sensitive information exposure" (Info. exposure). Weak randomness and Other are unchanged.
