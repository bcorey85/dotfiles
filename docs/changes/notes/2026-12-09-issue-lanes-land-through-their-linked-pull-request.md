---
type: "Change"
change_type: "changed"
title: "Issue lanes land through their linked pull request"
description: "Issue lanes open a regular PR at claim and merge its checked head through GitHub before deleting the remote lane branch."
generated: {"by": "pi/assistant", "at": "2026-12-09T20:24:52-06:00"}
seq: 8
kind: "user-rule"
components: ["script/land-lane", "script/merge-gate"]
evidence: ["command replay"]
watches: []
asked: "2026-12-09: Preserve a regular pull request for issue work from claim through automatic merge, then remove the remote lane branch."
---

## Change

The queue claim opens or reuses a regular PR in the lane repository. The landing commands merge the recorded PR after their usual checks, then remove the remote lane branch only if it still points to the merged head.

## Evidence

GitHub records the lifecycle of the same PR rather than only a branch push.

## Result

Reclaiming agent-evals issue 398 reused dotfiles PR 20 and recorded its URL on the issue.

## Watch

None.

## Back-out

Revert the landing and queue changes together so an issue claim does not require a missing helper.
