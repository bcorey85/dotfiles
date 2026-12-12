---
type: "Change"
change_type: "changed"
title: "Escape and branch row contracts: branch_recap type, schema 3, diff_base sha, branch fallback"
description: "The row writer knows the branch_recap type and writes review_escape and escape_text at schema_version 3; a run row stores diff_base as the merge-base sha; a detached HEAD resolves its branch through lib/branch_identity.py, and a row whose branch cannot be named carries failed [branch]."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-11T17:06:04-06:00"}
seq: 11
kind: "fix"
components: ["script/append-jsonl-row", "script/log-review-finding", "script/log-review-metrics", "script/branch-identity"]
evidence: ["reproduction"]
watches: []
test: "tests/scripts/test_branch_identity.py::BranchIdentityTest.test_detached_head_resolves_to_the_nearest_containing_branch_and_a_tie_fails"
---

## Change

`telemetry/append-jsonl-row`: new row type `branch_recap` (file `branch-recap-receipts.jsonl`, `BRANCH_RECAP_FILE`, schema_version 1); `review_escape` and `escape_text` move to schema_version 3; `base`, `line_commit`, `diff_base`, `credit_at` and `patch_id` stay strings. The header names each.

`log-review-finding`: a run row with `diff_base=` now stores `diff_base` as the merge-base sha, not nothing. `measure_diff_loc` is split so `resolve_merge_base` computes the sha once, and both the stored value and the diff size use it. The `gate=` list adds `plan-reviewer cc pr-human pr-bot prod`.

New `lib/branch_identity.py`: `branch_of(repo)` tries `git branch --show-current`, then a rebase's head-name, then the branch tip containing HEAD with the fewest commits ahead of HEAD, and raises `BranchUnresolved` on no candidate or a tie. Its CLI prints the branch or exits 4 with the reason. `log-review-finding` and `log-review-metrics` call it when the checked-out branch is empty; on exit 4 the row is written with `failed: ["branch"]` and the script exits 0. A caller's own `branch=` drops that `failed`.

## Evidence

Tests: `python3 tests/parallel_tests.py test_log_review_finding.py test_append_jsonl_row.py test_branch_identity.py` passes (31, 23 and 2 tests). The run-row test asserts `diff_base` equals the merge-base sha, the append test expects schema_version 3, and `test_branch_identity.py` covers a detached HEAD resolving to the nearest containing branch and a tie failing.

## Result

Later escape writers can rely on these contracts: the row types and versions exist, a run row names the base its size was measured from, and a row written on a detached HEAD still names its branch or says it could not.

## Watch

-

## Back-out

Revert the changes to `append-jsonl-row`, `log-review-finding`, `log-review-metrics`, `tests/scripts/row_files.py` and the three test files, and delete `lib/branch_identity.py`.
