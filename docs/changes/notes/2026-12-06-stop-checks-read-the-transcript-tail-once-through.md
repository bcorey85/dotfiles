---
type: "Change"
change_type: "changed"
title: "Stop checks read the transcript tail once through turn_end_state"
description: "A new lib module, turn_end_state, reads the transcript tail once per Stop call; overload_retry takes the tail from it through staged_claim_gate instead of reading the file itself."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T20:05:28-06:00"}
seq: 32
kind: "user-rule"
components: ["script/staged-claim-gate", "script/overload-retry"]
evidence: ["user request"]
watches: []
test: ""
asked: "2026-12-06: the Stop hooks get a collapse pass, not another patch (#112)"
proof: []
unmeasured: "Checked by tests/scripts/gate_replay.py --ref 2ba453bcf over the 79-call corpus: 0 differs lines."
---

## Change

`claude/.claude/scripts/lib/turn_end_state.py` adds `TurnEndState`, which reads and caches the transcript tail (`TAIL_BYTES`, moved from `overload_retry.py`). `staged_claim_gate` builds one state per Stop call and hands it to `overload_retry`, which no longer reads the transcript itself. Decisions are unchanged.

## Evidence

user request: the Stop hooks get a collapse pass, not another patch (#112).

## Result

`gate_replay.py --ref 2ba453bcf` prints no differs line over the 79-call corpus.

## Watch

—

## Back-out

Revert this commit; `overload_retry.py` reads the tail itself again.
