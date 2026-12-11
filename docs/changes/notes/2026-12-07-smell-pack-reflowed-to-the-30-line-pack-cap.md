---
type: "Change"
change_type: "changed"
title: "Smell pack reflowed to the 30-line pack cap"
description: "severity-packs/smell.md joins three wrapped line pairs, 32 to 29 lines, with the same words in the same order; no rule changes."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T06:46:14-06:00"}
seq: 2
kind: "user-rule"
components: ["shared/severity-core"]
evidence: ["user rule"]
watches: []
test: ""
asked: "2026-12-07: do queue item 190, bring the smell pack under the 30-line pack cap with no rule change"
unmeasured: "Layout only: a word diff is empty, so neither the rule meter nor a bench regrade can change."
---

## Change

- `severity-packs/smell.md`: the evidence_gate's last sentence, smell:S3 and smell:N each move from two lines to one. The file goes from 32 lines to 29, under the #180 pack cap of 30.

## Evidence

User rule, 2026-12-07 ("do 190"). The #180 contract caps each pack at 30 lines.

## Result

`git diff --word-diff=porcelain` shows no added or removed words. rule-anchors check clean. The r4 regrade that #190 named was skipped: the graders would read the same words.

## Watch

Nothing: the text a reviewer reads is unchanged.

## Back-out

Revert this commit: the three line pairs wrap again.
