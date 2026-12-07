---
type: "Change"
change_type: "removed"
title: "Stop checks lose their per-gate transcript readers"
description: "The per-gate Stop transcript readers are deleted; every Stop check reads turn_end_state."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-06T20:45:05-06:00"}
seq: 34
kind: "user-rule"
components: ["script/user-prompts", "script/script-utils", "script/overload-retry"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/gate_replay_corpus.json::stop-announce-after-questions"
asked: "2026-12-06: the Stop hooks get a collapse pass, not another patch (#112)"
proof: []
unmeasured: "Checked by tests/scripts/gate_replay.py --ref 2ba453bcf0e2a47b001f80e95c59b41212b9bf97 over the Stop corpus: exactly one differs line, stop-announce-after-questions."
---

## Change

`user_prompts.turn_launched_background` and `script_utils.bash_commands` are deleted, with the tests that read a transcript path. `user_prompts.turn_launched_in` covers the launch tests. No caller was left: the turn-end state is the one reader.

## Evidence

user request: the Stop hooks get a collapse pass, not another patch (#112).

## Result

`gate_replay.py --ref 2ba453bcf0e2a47b001f80e95c59b41212b9bf97` prints one differs line: `stop-announce-after-questions`, deny before and allow now.

## Watch

-

## Back-out

Revert this commit; the old readers return.
