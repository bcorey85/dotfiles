---
type: "Change"
change_type: "changed"
title: "Fork checks read the fork transcript once"
description: "The missing-review and close-pass fork checks share one `read_fork_review` parse of the fork transcript."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-06T20:54:02-06:00"}
seq: 35
kind: "user-rule"
components: ["script/fork-review", "script/fork-close-pass"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_fork_review_gate.py::ForkReviewGateTests.test_the_fork_is_read_once_for_every_call_with_the_same_transcript"
asked: "2026-12-06: the Stop hooks get a collapse pass, not another patch (#112)"
proof: []
unmeasured: "Checked by tests/scripts/gate_replay.py --ref 2ba453bcf0e2a47b001f80e95c59b41212b9bf97 over the Stop corpus: exactly one differs line, stop-announce-after-questions."
---

## Change

`fork_review.read_hook_fork` parses a code fork's transcript once per process with `read_fork_review`; `missing_review_reason` and `close_pass_reason` both use it. `read_fork_review` also records whether the fork ran a /close-branch Skill call, so `close_pass_reason` no longer reads the transcript again. A failed read is kept and raised on each call, so each check still prints its own cannot-read line.

## Evidence

user request: the Stop hooks get a collapse pass, not another patch (#112).

## Result

`gate_replay.py --ref 2ba453bcf0e2a47b001f80e95c59b41212b9bf97` prints one differs line: `stop-announce-after-questions`.

## Watch

-

## Back-out

Revert this commit; each fork check reads the transcript itself again.
