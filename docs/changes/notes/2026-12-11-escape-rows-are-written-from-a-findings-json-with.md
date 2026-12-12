---
type: "Change"
change_type: "added"
title: "Escape rows are written from a findings JSON with branch-tied credit"
description: "A findings-JSON escape writer records escape rows tied to the branch's credited review, with a miss reason and a worktree snapshot."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-11T17:21:22-06:00"}
seq: 12
kind: "fix"
components: ["script/escape-rows"]
evidence: ["reproduction"]
watches: []
test: "tests/scripts/test_log_escape.py::LogEscapeTest.test_an_escape_is_written_as_two_rows_with_desc_only_in_the_text_row"
---

## Change

New `lib/escape_findings.py` reads an escape findings JSON, `lib/credited_review.py` finds the review that
holds credit for the branch, and `lib/miss_reason.py` names why the review missed. New
`telemetry/log_escape.py` writes the escape row from those. `lib/worktree_snapshot.py` gains
`save_snapshot`. The review-findings path lives in `lib/review_findings_file.py`, shared with
`tools/deferred_findings.py`, and `lib/branch_identity.py` reads git through `script_core.git_output`.

The append-jsonl-row header and the `tests/changed_scope.py` comment name `log_escape` in place of the deleted `log-escape`.

## Evidence

Tests for the writer and the row appenders: `tests/scripts/test_log_escape.py`,
`test_append_jsonl_row.py`, `test_log_review_finding.py`, `test_telemetry_switch.py`.

## Result

An escape found after review is logged as a row tied to the branch's credited review, so the escape
ratchet can count it against that review.

## Watch

-

## Back-out

Delete the three lib modules and `log_escape.py` (keep `review_findings_file.py` for `deferred_findings.py`), and remove `save_snapshot` from `worktree_snapshot.py`.
