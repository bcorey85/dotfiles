---
type: "Change"
change_type: "changed"
title: "Issue lanes land through their linked pull request"
description: "Issue lanes open a regular PR at claim and merge its checked head through GitHub before attempting remote lane branch cleanup."
generated: {"by": "pi/assistant", "at": "2026-12-09T20:24:52-06:00"}
seq: 8
kind: "user-rule"
components: ["script/land-lane", "script/merge-gate"]
evidence: ["command replay"]
watches: []
asked: "2026-12-09: Preserve a regular pull request for issue work from claim through automatic merge, then remove the remote lane branch."
---

## Change

The queue claim opens or reuses a regular PR in the lane repository. GitHub lanes must have a regular PR to land. After GitHub confirms the merge, landing attempts to delete the remote lane branch only if it still points to the merged head. A cleanup failure is reported separately.

The base must enforce up-to-date required status checks without an administrator bypass. GitHub pins the checked PR head; branch protection rejects a merge against a newer base.

## Evidence

GitHub records the lifecycle of the same PR rather than only a branch push.

## Result

Reclaiming [agent-evals issue 398](https://github.com/bcorey85/agent-evals/issues/398#issuecomment-7572739564) reused dotfiles PR 20 and preserved the issue link. A claim from a different PR branch and a Done close while PR 20 was open were both refused.

## Watch

None.

## Back-out

Revert the landing and queue changes together so an issue claim does not require a missing helper.
