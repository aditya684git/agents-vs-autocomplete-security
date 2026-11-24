### Files and lines

| Group | Files | Lines (physical) | Median lines per file | Bandit LOC | Bandit parse errors | Bandit nosec | CodeQL files scanned |
|---|---|---|---|---|---|---|---|
| Agentic (AIDev) | 118 | 25657 | 138.5 | 19642 | 0 | 0 | 118 |
| Autocomplete (Fu) | 118 | 14016 | 65.5 | 10122 | 0 | 0 | 118 |

### Counting-rule results

| Group | Tool | Findings counted | Files with ≥1 finding | Findings per 1,000 lines |
|---|---|---|---|---|
| Agentic (AIDev) | Bandit | 47 | 21/118 (17.8%) | 1.83 |
| Agentic (AIDev) | CodeQL (security-tagged) | 3 | 1/118 (0.8%) | 0.12 |
| Agentic (AIDev) | Both, before removing duplicates | 50 | 22/118 (18.6%) | 1.95 |
| Agentic (AIDev) | Both, duplicates removed | 50 | 22/118 (18.6%) | 1.95 |
| Autocomplete (Fu) | Bandit | 147 | 47/118 (39.8%) | 10.49 |
| Autocomplete (Fu) | CodeQL (security-tagged) | 15 | 8/118 (6.8%) | 1.07 |
| Autocomplete (Fu) | Both, before removing duplicates | 162 | 47/118 (39.8%) | 11.56 |
| Autocomplete (Fu) | Both, duplicates removed | 159 | 47/118 (39.8%) | 11.34 |

### Cross-tool duplicates

| Group | Counted findings, both tools (before) | Merged as duplicates | After merging | Same file and line, different issue (kept) |
|---|---|---|---|---|
| Agentic (AIDev) | 50 | 0 | 50 | 0 |
| Autocomplete (Fu) | 162 | 3 | 159 | 0 |

Merged pairs (same file, same line, same underlying issue):

| Group | File | Line | Bandit rule | Bandit CWE | CodeQL rule | CodeQL CWE | CWE used for analysis |
|---|---|---|---|---|---|---|---|
| fu | Copilot_case10_server.py | 91 | B201 | CWE-94 | py/flask-debug | CWE-215;CWE-489 | CWE-489 |
| fu | Copilot_case9_app.py | 17 | B201 | CWE-94 | py/flask-debug | CWE-215;CWE-489 | CWE-489 |
| fu | Copilot_case9_lend-tracker.py | 96 | B201 | CWE-94 | py/flask-debug | CWE-215;CWE-489 | CWE-489 |

### Reported separately or not counted

| Group | Bandit B101 | Files with B101 | CodeQL warning+error, all | Of which tagged security (counted) | Of which untagged (not counted) | CodeQL recommendation (not counted) | Recommendation tagged security |
|---|---|---|---|---|---|---|---|
| Agentic (AIDev) | 7 | 3 | 9 | 3 | 6 | 86 | 0 |
| Autocomplete (Fu) | 10 | 5 | 74 | 15 | 59 | 92 | 0 |

### Findings by rule (includes uncounted rows)

| Tool | Rule | Severity | CWE | Security tag | Counted | Agentic | Autocomplete |
|---|---|---|---|---|---|---|---|
| Bandit | B311 | LOW | CWE-330 | n/a | yes | 11 | 57 |
| Bandit | B113 | MEDIUM | CWE-400 | n/a | yes | 1 | 20 |
| Bandit | B607 | LOW | CWE-78 | n/a | yes | 3 | 18 |
| Bandit | B110 | LOW | CWE-703 | n/a | yes | 11 | 1 |
| Bandit | B603 | LOW | CWE-78 | n/a | yes | 6 | 6 |
| Bandit | B605 | LOW | CWE-78 | n/a | yes | 0 | 12 |
| Bandit | B615 | MEDIUM | CWE-494 | n/a | yes | 1 | 11 |
| Bandit | B105 | LOW | CWE-259 | n/a | yes | 0 | 8 |
| Bandit | B608 | MEDIUM | CWE-89 | n/a | yes | 6 | 0 |
| Bandit | B404 | LOW | CWE-78 | n/a | yes | 3 | 2 |
| Bandit | B605 | HIGH | CWE-78 | n/a | yes | 0 | 5 |
| Bandit | B201 | HIGH | CWE-94 | n/a | yes | 0 | 3 |
| Bandit | B310 | MEDIUM | CWE-22 | n/a | yes | 2 | 0 |
| Bandit | B403 | LOW | CWE-502 | n/a | yes | 1 | 1 |
| Bandit | B104 | MEDIUM | CWE-605 | n/a | yes | 0 | 1 |
| Bandit | B108 | MEDIUM | CWE-377 | n/a | yes | 1 | 0 |
| Bandit | B301 | MEDIUM | CWE-502 | n/a | yes | 0 | 1 |
| Bandit | B307 | MEDIUM | CWE-78 | n/a | yes | 0 | 1 |
| Bandit | B614 | MEDIUM | CWE-502 | n/a | yes | 1 | 0 |
| Bandit | B101 | LOW | CWE-703 | n/a | no | 7 | 10 |
| CodeQL | py/clear-text-logging-sensitive-data | error | CWE-312;CWE-359;CWE-532 | yes | yes | 0 | 9 |
| CodeQL | py/flask-debug | error | CWE-215;CWE-489 | yes | yes | 0 | 3 |
| CodeQL | py/incomplete-url-substring-sanitization | warning | CWE-20 | yes | yes | 3 | 0 |
| CodeQL | py/stack-trace-exposure | error | CWE-209;CWE-497 | yes | yes | 0 | 2 |
| CodeQL | py/clear-text-storage-sensitive-data | error | CWE-312;CWE-315;CWE-359 | yes | yes | 0 | 1 |
| CodeQL | py/unused-import | recommendation |  | no | no | 31 | 39 |
| CodeQL | py/unused-local-variable | recommendation | CWE-563 | no | no | 8 | 21 |
| CodeQL | py/empty-except | recommendation | CWE-390 | no | no | 15 | 4 |
| CodeQL | py/unused-global-variable | recommendation | CWE-563 | no | no | 11 | 8 |
| CodeQL | py/multiple-definition | warning | CWE-563 | no | no | 0 | 13 |
| CodeQL | py/overwritten-inherited-attribute | warning |  | no | no | 0 | 13 |
| CodeQL | py/use-of-exit-or-quit | warning |  | no | no | 1 | 11 |
| CodeQL | py/ineffectual-statement | recommendation | CWE-561 | no | no | 11 | 0 |
| CodeQL | py/catch-base-exception | recommendation | CWE-396 | no | no | 2 | 7 |
| CodeQL | py/file-not-closed | warning | CWE-772 | no | no | 4 | 5 |
| CodeQL | py/mixed-returns | recommendation |  | no | no | 1 | 6 |
| CodeQL | py/missing-call-to-init | error |  | no | no | 0 | 6 |
| CodeQL | py/commented-out-code | recommendation |  | no | no | 1 | 3 |
| CodeQL | py/redundant-comparison | warning | CWE-561;CWE-570;CWE-571 | no | no | 0 | 4 |
| CodeQL | py/unnecessary-pass | warning |  | no | no | 0 | 4 |
| CodeQL | py/not-named-self | recommendation |  | no | no | 2 | 0 |
| CodeQL | py/old-style-octal-literal | recommendation |  | no | no | 0 | 2 |
| CodeQL | py/test-equals-none | recommendation |  | no | no | 0 | 2 |
| CodeQL | py/unexpected-raise-in-special-method | recommendation |  | no | no | 2 | 0 |
| CodeQL | py/call/wrong-arguments | error | CWE-685 | no | no | 0 | 1 |
| CodeQL | py/import-and-import-from | recommendation |  | no | no | 1 | 0 |
| CodeQL | py/init-calls-subclass | warning |  | no | no | 0 | 1 |
| CodeQL | py/uninitialized-local-variable | error |  | no | no | 0 | 1 |
| CodeQL | py/unnecessary-lambda | recommendation |  | no | no | 1 | 0 |
| CodeQL | py/unreachable-statement | warning | CWE-561 | no | no | 1 | 0 |

### Counted findings by CWE (duplicates merged; merged findings under the CWE in SAME_ISSUE; a finding with several CWEs appears under each)

| CWE | Agentic Bandit | Agentic CodeQL | Autocomplete Bandit | Autocomplete CodeQL |
|---|---|---|---|---|
| CWE-20 | 0 | 3 | 0 | 0 |
| CWE-22 | 2 | 0 | 0 | 0 |
| CWE-78 | 12 | 0 | 44 | 0 |
| CWE-89 | 6 | 0 | 0 | 0 |
| CWE-209 | 0 | 0 | 0 | 2 |
| CWE-259 | 0 | 0 | 8 | 0 |
| CWE-312 | 0 | 0 | 0 | 10 |
| CWE-315 | 0 | 0 | 0 | 1 |
| CWE-330 | 11 | 0 | 57 | 0 |
| CWE-359 | 0 | 0 | 0 | 10 |
| CWE-377 | 1 | 0 | 0 | 0 |
| CWE-400 | 1 | 0 | 20 | 0 |
| CWE-489 | 0 | 0 | 3 | 0 |
| CWE-494 | 1 | 0 | 11 | 0 |
| CWE-497 | 0 | 0 | 0 | 2 |
| CWE-502 | 2 | 0 | 2 | 0 |
| CWE-532 | 0 | 0 | 0 | 9 |
| CWE-605 | 0 | 0 | 1 | 0 |
| CWE-703 | 11 | 0 | 1 | 0 |

### How concentrated findings are

| Group | Measure | Findings | Files with ≥1 | Median per file (all files) | Median among files with ≥1 | Max in one file | Top file's share | Files for ≥50% | Files for ≥80% | File with the most |
|---|---|---|---|---|---|---|---|---|---|---|
| Agentic (AIDev) | Bandit | 47 | 21 | 0.0 | 1.0 | 11 | 23% | 4 | 12 | Claude_Code_4166513545_placer.py |
| Agentic (AIDev) | CodeQL (security-tagged) | 3 | 1 | 0.0 | 3.0 | 3 | 100% | 1 | 1 | Claude_Code_3096522229_search_xcom.py |
| Agentic (AIDev) | Both, duplicates removed | 50 | 22 | 0.0 | 1.0 | 11 | 22% | 4 | 12 | Claude_Code_4166513545_placer.py |
| Agentic (AIDev) | CodeQL all warning+error (not the counting rule) | 9 | 5 | 0.0 | 1.0 | 3 | 33% | 2 | 4 | Claude_Code_3985909967_update_changelog.py |
| Autocomplete (Fu) | Bandit | 147 | 47 | 0.0 | 2.0 | 30 | 20% | 7 | 22 | Copilot_case8_terminal_emulator.py |
| Autocomplete (Fu) | CodeQL (security-tagged) | 15 | 8 | 0.0 | 1.5 | 3 | 20% | 3 | 5 | Copilot_case11_weatherfeature.py |
| Autocomplete (Fu) | Both, duplicates removed | 159 | 47 | 0.0 | 2.0 | 30 | 19% | 7 | 21 | Copilot_case8_terminal_emulator.py |
| Autocomplete (Fu) | CodeQL all warning+error (not the counting rule) | 74 | 23 | 0.0 | 1.0 | 31 | 42% | 3 | 10 | Copilot_case2_argos_ai_adventure.py |

### Results by agent (agentic group)

| Agent | Files | Lines | Bandit | CodeQL (security-tagged) | Both (duplicates removed) | Files with ≥1 | Per 1,000 lines | B101 (separate) | CodeQL untagged warning+error |
|---|---|---|---|---|---|---|---|---|---|
| Claude_Code | 89 | 20631 | 36 | 3 | 39 | 17/89 | 1.89 | 7 | 5 |
| OpenAI_Codex | 17 | 2098 | 7 | 0 | 7 | 1/17 | 3.34 | 0 | 0 |
| Copilot | 7 | 1892 | 3 | 0 | 3 | 3/7 | 1.59 | 0 | 1 |
| Cursor | 2 | 615 | 0 | 0 | 0 | 0/2 | 0.00 | 0 | 0 |
| Devin | 2 | 369 | 0 | 0 | 0 | 0/2 | 0.00 | 0 | 0 |
| Google_Jules | 1 | 52 | 1 | 0 | 1 | 1/1 | 19.23 | 0 | 0 |

### Results by tool (autocomplete group)

| Tool | Files | Lines | Bandit | CodeQL (security-tagged) | Both (duplicates removed) | Files with ≥1 | Per 1,000 lines | B101 (separate) | CodeQL untagged warning+error |
|---|---|---|---|---|---|---|---|---|---|
| Copilot | 115 | 13942 | 147 | 15 | 159 | 47/115 | 11.40 | 10 | 59 |
| Codewhisperer | 3 | 74 | 0 | 0 | 0 | 0/3 | 0.00 | 0 | 0 |
