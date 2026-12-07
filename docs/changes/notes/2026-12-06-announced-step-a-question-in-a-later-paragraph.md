---
type: "Change"
change_type: "fixed"
title: "announced-step: a question in a later paragraph lets an announcement pass"
description: "Every Stop check reads its transcript facts from turn_end_state, and an announcement followed by a question in a later paragraph no longer blocks."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-06T20:08:55-06:00"}
seq: 33
kind: "fix"
components: ["script/staged-claim-gate", "script/announced-step", "script/permission-question"]
evidence: ["live false block on 2026-12-06"]
watches: []
test: "tests/scripts/gate_replay_corpus.json::stop-announce-after-questions"
asked: "2026-12-06: the Stop hooks get a collapse pass, not another patch (#112)"
proof: []
unmeasured: "Checked by tests/scripts/gate_replay.py --ref 2ba453bcf0e2a47b001f80e95c59b41212b9bf97 over the 79-call corpus: exactly one differs line, stop-announce-after-questions."
---

## Change

`turn_end_state` gains the newest user prompt, whether the turn launched background work and the session's Bash commands, from the tail or one whole-file pass. The staged-claim, permission-question and announced-step checks read them from it instead of re-reading the transcript. announced_step now lets an announcement pass when a later paragraph of the same message puts a question to the user. A sentence that ends on `?` followed by markdown or closing punctuation (`**`, `)`, quotes, backticks) now counts as a question, so it is exempt where it used to block.

## Evidence

user request: the Stop hooks get a collapse pass, not another patch (#112). The question-paragraph case is a live false block of 2026-12-06.

## Result

`gate_replay.py --ref 2ba453bcf0e2a47b001f80e95c59b41212b9bf97` prints one differs line: `stop-announce-after-questions`, deny before and allow now.

## Watch

-

## Back-out

Revert this commit; each check reads the transcript itself again and the announcement blocks as before.
