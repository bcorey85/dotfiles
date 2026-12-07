---
type: "Change"
change_type: "fixed"
title: "Ask for review from the upstream merge base, not a stale saved HEAD"
description: "The push denial and review_driver's default base name the merge base with the branch's upstream when it is newer than every saved reviewed base."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T19:27:53-06:00"}
seq: 34
kind: "fix"
components: ["script/reviewed-tree", "script/git-discipline-gate", "script/review-driver"]
evidence: ["sighting"]
watches: []
test: ""
---

## Change

`reviewed_tree.newest_reviewable_base` returns the merge base of HEAD and `@{upstream}` when it is newer than the newest saved base, or when no saved base is an ancestor of HEAD. The rule 8 denial and `review_driver.py`'s default base both read it.

## Evidence

sighting

## Result

A branch whose saved base is far behind gets a review request that spans only its unpushed commits. No test: a refused push loses no work and writes no wrong record.

## Watch

-

## Back-out

Revert the commit.
