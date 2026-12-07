---
type: "Change"
change_type: "removed"
title: "loop_transcript loses its review-loop ledger code"
description: "The dead ledger, receipt and repo-resolution code of the deleted review-loop gate is removed from lib/loop_transcript.py."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-06T21:01:00-06:00"}
seq: 36
kind: "user-rule"
components: ["script/loop-transcript"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_loop_transcript.py"
asked: "2026-12-06: the Stop hooks get a collapse pass, not another patch (#112)"
proof: []
unmeasured: "Checked by tests/scripts/gate_replay.py --ref 2ba453bcf0e2a47b001f80e95c59b41212b9bf97 over the Stop corpus: exactly one differs line, stop-announce-after-questions."
---

## Change

`lib/loop_transcript.py` no longer holds the review-loop gate's ledger code: `scan`, `missing_receipt_reason`, `plan_edit_reason`, `packet_ledger_reasons`, the finding and metrics call readers, `reviewed_repo`, `dead_reviewers`, `open_kinds`, `steps` and the constants and `LoopTranscript` fields behind them. The open-work fields that `code_wait`, `open_child_gate`, `fork_children`, `lane_status` and `turn_end_state` read stay. The full-check receipt tests call `full_check_receipt.receipt_problem(accepts_skipped=True)` directly.

## Evidence

user request: the Stop hooks get a collapse pass, not another patch (#112).

## Result

`gate_replay.py --ref 2ba453bcf0e2a47b001f80e95c59b41212b9bf97` prints one differs line: `stop-announce-after-questions`.

## Watch

-

## Back-out

Revert this commit; the dead ledger code returns to `lib/loop_transcript.py`.
