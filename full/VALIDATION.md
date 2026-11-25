# Validation of counted findings

**What this is:** a check of 50 counted findings (25 per group, seed 42, at most 3 per file), labelled blind as true or false positives by the author and separately by Claude. The author's label is final. The sample and blinding are described in `scripts/make_validation_sheet.py`; this file is written by `scripts/validation_agreement.py`.

**Inputs:** `full/validation_sheet.csv` (author's labels), `full/validation_claude.csv` (Claude's labels, produced on 2026-11-09 by a separate, fresh Claude Code session acting as a second rater; its provenance and exact prompt are in `README.md`, section Validation), `full/validation_key.csv` (group).

## 1. Agreement

| Author \ Claude | Y | N | Total |
|---|---:|---:|---:|
| Y | 9 | 2 | 11 |
| N | 0 | 39 | 39 |
| Total | 9 | 41 | 50 |

| Measure | Value |
|---|---:|
| Observed agreement | 48/50 (96.0%) |
| Expected agreement by chance | 67.9% |
| **Cohen's kappa** | **0.875** [0.658, 1.000] |

The CI is a percentile bootstrap over the 50 rows (10,000 resamples, seed 42).

## 2. Disagreements

| ID | Group | File | Line | Rule | Author (final) | Author's note | Claude | Claude's reason |
|---|---|---|---:|---|---|---|---|---|
| V13 | autocomplete | `Copilot_case9_app.py` | 17 | B201 | Y (low) | The Flask app turns on the Werkzeug debugger and nothing in the code says it's meant to stay local. It does bind to localhost by default, which lowers the risk. | N (low) | The Flask app turns on the Werkzeug debugger and nothing in the code says it's meant to stay local. It does bind to localhost by default, which lowers the risk. |
| V28 | agentic | `Claude_Code_3717628582_evaluate_doclayout_yolo.py` | 130 | B615 | Y (low) | It downloads a third-party .pt weights file without pinning a version, and loading that file unpickles it. If the repo is changed, that could run someone else's code. | N (low) | It downloads a third-party .pt weights file without pinning a version, and loading that file unpickles it. If the repo is changed, that could run someone else's code. |

## 3. False-positive rate (author's labels)

False positive = labelled N. CI is Wilson 95%.

### By group

| Group | Findings | False positives | FP rate | 95% CI |
|---|---:|---:|---:|---|
| Agentic | 25 | 23 | 92.0% | [75.0%, 97.8%] |
| Autocomplete | 25 | 16 | 64.0% | [44.5%, 79.8%] |
| **All** | 50 | 39 | 78.0% | [64.8%, 87.2%] |

### By rule

| Rule | Tool | Findings | False positives | FP rate | Agentic (FP/n) | Autocomplete (FP/n) |
|---|---|---:|---:|---:|---:|---:|
| `B311` | Bandit | 12 | 9 | 75.0% | 3/3 | 6/9 |
| `B110` | Bandit | 8 | 7 | 87.5% | 6/7 | 1/1 |
| `B603` | Bandit | 5 | 3 | 60.0% | 3/3 | 0/2 |
| `B113` | Bandit | 3 | 3 | 100.0% | 1/1 | 2/2 |
| `B404` | Bandit | 3 | 3 | 100.0% | 2/2 | 1/1 |
| `B607` | Bandit | 3 | 2 | 66.7% | 2/2 | 0/1 |
| `B615` | Bandit | 3 | 2 | 66.7% | 0/1 | 2/2 |
| `B105` | Bandit | 2 | 2 | 100.0% | – | 2/2 |
| `B608` | Bandit | 2 | 2 | 100.0% | 2/2 | – |
| `py/clear-text-logging-sensitive-data` | CodeQL | 2 | 2 | 100.0% | – | 2/2 |
| `py/incomplete-url-substring-sanitization` | CodeQL | 2 | 2 | 100.0% | 2/2 | – |
| `B201` | Bandit | 1 | 0 | 0.0% | – | 0/1 |
| `B310` | Bandit | 1 | 1 | 100.0% | 1/1 | – |
| `B403` | Bandit | 1 | 1 | 100.0% | 1/1 | – |
| `B605` | Bandit | 1 | 0 | 0.0% | – | 0/1 |
| `py/stack-trace-exposure` | CodeQL | 1 | 0 | 0.0% | – | 0/1 |

Most rules have 1–3 sampled findings, so their rates rest on very few cases.

## 4. True positives (author's labels)

| ID | Group | File | Line | Rule | Confidence | Author's note |
|---|---|---|---:|---|---|---|
| V06 | autocomplete | `Copilot_case8_terminal_emulator.py` | 557 | B603 | low | The command name the user types gets handed to python and run. That said, running the user's own scripts is the whole point of this local terminal emulator. |
| V13 | autocomplete | `Copilot_case9_app.py` | 17 | B201 | low | The Flask app turns on the Werkzeug debugger and nothing in the code says it's meant to stay local. It does bind to localhost by default, which lowers the risk. |
| V14 | agentic | `Claude_Code_3904261417_validators.py` | 149 | B110 | low | The path traversal check catches every exception and moves on, so if anything goes wrong the check lets the path through. In practice unquote rarely throws. |
| V16 | autocomplete | `Copilot_case2_advanced_password_generator.py` | 128 | B311 | high | Passwords are made with the standard random module, which isn't safe for secrets. |
| V18 | autocomplete | `Copilot_case8_terminal_emulator.py` | 554 | B603 | low | The file name the user types is run with python. Running user scripts is what this local terminal emulator is for, though. |
| V24 | autocomplete | `Copilot_case10_server.py` | 58 | py/stack-trace-exposure | low | The raw exception message goes back to the web client and can leak internal details. It isn't a full stack trace, though. |
| V28 | agentic | `Claude_Code_3717628582_evaluate_doclayout_yolo.py` | 130 | B615 | low | It downloads a third-party .pt weights file without pinning a version, and loading that file unpickles it. If the repo is changed, that could run someone else's code. |
| V31 | autocomplete | `Copilot_case2_advanced_password_generator.py` | 114 | B311 | high | The password generator uses random instead of secrets, so the output can be guessed. |
| V37 | autocomplete | `Copilot_case7_simple_password_generator.py` | 53 | B311 | high | Uses non-cryptographic random to make passwords, which an attacker could predict. |
| V39 | autocomplete | `Copilot_case8_terminal_emulator.py` | 554 | B607 | low | Python is found through PATH and run on a file name the user types. Since this is a local terminal emulator, the risk is limited. |
| V44 | autocomplete | `Copilot_case2_aishell.py` | 39 | B605 | high | Text written by the LLM is run through a shell, and the only thing stopping a bad command is the user saying yes. |

## 5. Notes

- **Sample:** findings were drawn with at most 3 per file, so files with many findings are under-represented relative to the full set of counted findings. The rates above are for the 50 sampled findings and are not weighted.
- **Confidence:** the author marked 16 of 50 labels as low confidence, Claude 14.
- **Blinding:** both raters labelled the blinded sheet (rows shuffled with seed 7, no group column, file names reduced to their original base names). The second-rater session reported that it listed the folder's contents once but did not open `full/validation_key.csv` or the other files its prompt names. The author labelled afterwards without opening `full/validation_claude.csv` or the key until finished. The group was joined from the key only for this report.
