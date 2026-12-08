---
type: "Change"
change_type: "changed"
title: "Review loop findings carry level, rule_id and class"
description: "Reviewer findings now require the severity-core level, rule_id and class; the review loop writes its finding, run and metrics rows again, to the local files."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T19:56:37-06:00"}
seq: 32
kind: "user-rule"
components: ["script/review-core", "script/review-driver", "script/log-review-finding", "script/log-review-metrics"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_review_driver.py"
asked: "2026-12-07: finding rows log the severity-core level and rule id (agent-evals #267); user ruling the same day that agent-ledger is deprecated and rows go to the local file"
proof: []
unmeasured: "The agent-evals work intake (work_rows.py --by level) over rows from a work repo: no work-repo loop has run on this toolkit yet."
---

## Change

Reviewer findings now require level, rule_id and class. A bad level or class is refused; a malformed rule_id is kept as null with one stderr line. severity-core's gate line and Consumer mapping name the level an ask carries.

log-review-finding and log-review-metrics now write through `ledger-write --local` to the local review files, and the field_unknown retry loop is gone. `ledger-write --strict` exits 3 on a row it drops. log-review-finding refuses a `level` or `rule_id` off the ladder, an empty one included. The unused `review_finding_label` type is gone from `ledger-write`. The test suite points REVIEW_FINDINGS_FILE and REVIEW_METRICS_FILE at a temp folder, so a test never appends to the real files.

A /code, /fix, /review or /close-branch loop opts in with `--lane` and `--scope` on `review_driver.py` and `review_core.py start`; with no lane it writes no rows. `review_core` then writes, before every state save, one finding row whenever a finding's row fields change, one run row per reviewer role of each recorded round, and one metrics row when the loop first ends (an empty diff included, as NOT DISPATCHED). Findings handed to /fix from outside are counted in the metrics row and get no finding or run rows. An ask ruling records its outcome and who decided it; the driver's ruler records `session`. A row the logger cannot write never stops the loop: one stderr line names it. The row builders live in `review/review_rows.py`, with names no other toolkit module defines.

The scripts CLAUDE.md now lists `review_rows.py`, `review_row_vocab.py` and `toolkit_script` as owners. The audit review step now reads the metrics and per-finding rows from `~/.claude/review-metrics.jsonl`, written by the review loop with level and rule_id. It counts only the newest row per `finding_id`, and reports `NOT DISPATCHED` as its own result. A /fix run seeded on an empty diff writes its metrics row at the loop's real end. `review_scope_names.py` owns all three scope words.

## Evidence

user request: agent-evals #267, with the rulings in the plan folder's decision log.

## Result

The branch's own /close-branch review (lane verify, scope branch-exit, 2026-12-08 03:12-03:22Z) wrote graded rows to `~/.claude/review-findings.jsonl`: every finding row carries level and rule_id, including two asks (`disposition=ask`, `level=should-fix`, `rule_id` core:S2 and smell:S2) with `ask_outcome` and `ask_decided_by=session`; one run row per reviewer per round; and one metrics row per loop with `level_must_fix`, `level_should_fix` and `level_nit`. `work_rows.py --by level` reads the field as given; it counts rows, not findings.

## Watch

-

## Back-out

Revert this branch's commits; findings go back to severity only and the loop writes no rows.
