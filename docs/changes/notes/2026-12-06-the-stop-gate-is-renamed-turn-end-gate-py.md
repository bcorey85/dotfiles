---
type: "Change"
change_type: "changed"
title: "The Stop gate is renamed turn_end_gate.py"
description: "The Stop and SubagentStop gate moves from gates/staged_claim_gate.py to gates/turn_end_gate.py; the old path is a shim."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-06T21:10:23-06:00"}
seq: 37
kind: "user-rule"
components: ["script/turn-end-gate"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_turn_end_gate.py"
asked: "2026-12-06: the Stop hooks get a collapse pass, not another patch (#112)"
proof: []
unmeasured: "gate_replay.py --ref 2ba453bcf0e2a47b001f80e95c59b41212b9bf97 has no old side for turn-end-gate (the ref tree lacks turn_end_gate.py). Checked instead by python3 tests/scripts/gate_replay.py exiting 0 over the Stop corpus, whose 22 calls keep their labels, plus identical block JSON from the old shim path and the new path. The one differs line (stop-announce-after-questions) is the Phase 5 run."
---

## Change

`gates/staged_claim_gate.py` is now `gates/turn_end_gate.py`, the gate that runs every Stop and SubagentStop check over one `TurnEndState`. Its stderr prefix is `turn-end-gate:`. `gates/staged_claim_gate.py` stays as a one-line shim that runs the new file, until settings.json names the new path. On 2026-12-06 the user switched settings.json's Stop and SubagentStop hooks to `turn_end_gate.py`, and the shim and its two old-name tests were deleted. The glossary gains "turn-end state".

## Evidence

user request: the Stop hooks get a collapse pass, not another patch (#112).

## Result

`gate_replay.py --ref 2ba453bcf0e2a47b001f80e95c59b41212b9bf97` has no old side for turn-end-gate, because the ref tree lacks `turn_end_gate.py`. `python3 tests/scripts/gate_replay.py` exits 0 over the Stop corpus, whose 22 calls keep their labels, and the old shim path and the new path print identical block JSON. The one differs line, `stop-announce-after-questions`, is the Phase 5 run.

## Watch

-

## Back-out

Revert this commit; the gate returns to its old name.
