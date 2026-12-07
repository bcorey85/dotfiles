---
type: "Change"
change_type: "fixed"
title: "The git discipline gate denies every autostash and judges a push by review credit alone"
description: "git-discipline-gate denies every pull or push with an autostash and gives the push_branch.py text; rule 8 judges a push by review_credit.check_credit alone."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-06T22:35:02-06:00"}
seq: 38
kind: "fix"
components: ["script/git-discipline-gate"]
evidence: ["tests"]
watches: []
test: ""
---

## Change

- `scripts/gates/git_discipline_gate.py`: an autostash is always denied, with the push_branch.py text.
- Rule 8 reads `review_credit.check_credit` and nothing else.
- The pair exception and the saved base are removed.
- `tests/scripts/test_git_discipline_gate.py` and `tests/scripts/gate_replay_corpus.json` follow the new rules.

## Evidence

tests

## Result

The gate has one push rule: review credit. No autostash passes.

## Watch

-

## Back-out

Revert this commit; the pair exception, saved base and autostash allowance return.
