---
type: "Change"
change_type: "changed"
title: "Audit review and skills lanes point to log writers instead of restating their fields"
description: "The audit review lane names each log's ledger-write type and writer and gets its file from ledger-write --local-path; it no longer lists each log's fields, paths and callers inline. The skills lane points to review-scope for via: agent rows, marks usage flags provisional on stale or ledger-routed rows, and drops its rationale lines."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-08T07:48:02-06:00"}
seq: 5
kind: "fix"
components: ["skill/audit"]
evidence: ["census"]
watches: []
test: ""
queue: "293"
---

## Change

`audit/review.md` replaced five inline field lists, file paths and caller lists with one line per log: its type and its writer, whose usage header owns the fields, and `ledger-write --local-path <type>` for the file. The newest-row-per-`finding_id` rule is stated once, not three times. Writer-owned asides (`REVIEW_METRICS_FILE`, the `--correct` second row, the `other` result store) are cut. `audit/skills.md` points to `review-scope` for `via: agent` rows, and drops the rationale opener, and folds the Boundaries rule into the flag step. No step or lane is cut. Line counts: review.md 82 to 79, skills.md 29 to 25.

## Evidence

census: five of the last eight commits on these files were knock-on edits after a writer changed (ledger retirement, review_core swap, severity prose).

## Result

A writer change no longer needs an audit-lane edit to stay true.

## Watch

-

## Back-out

Revert the two files.
