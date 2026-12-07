---
type: "Change"
change_type: "fixed"
title: "Review loop merges repeated findings"
description: "The review loop keeps one entry for findings that repeat across reviewers and rounds."
generated: {"by": "claude-code/claude-fable-5-2", "at": "2026-12-07T11:29:21-06:00"}
seq: 13
kind: "fix"
components: ["agent/review-loop"]
evidence: ["census"]
watches: []
test: ""
queue: "224"
---

## Change

`review_core.py record` merges a finding into a saved one of the same round on the same file and line when their titles are at least 0.6 alike (`text_similarity`, case ignored). An advisory is also merged into an advisory of an earlier round on the same file with the same claim, whatever its line, and an ask into an earlier round's ask that is still open or was rejected. A fixed finding never absorbs a repeat. A repeat that needs a fix or a ruling takes the place of a saved advisory. The finding that stays keeps the other's id in `merged_ids`, so a later round does not raise it again. The output carries a `merged` count.

## Evidence

census: one review-core run with one advisory recorded three times (two reviewers in round one, again in round two) and one ask recorded twice. Across the 22 saved loop states on this machine, every same-line pair at 0.6 or above was the same claim, and no different claim reached it.

## Result

A replay of two advisories and two asks from two reviewers, then the advisory and the ask again in round two in other words, leaves one advisory and one ask.

## Watch

-

## Back-out

Revert the commit.
