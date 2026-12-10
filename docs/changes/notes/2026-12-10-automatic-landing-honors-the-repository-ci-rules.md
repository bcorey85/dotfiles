---
type: "Change"
change_type: "fixed"
title: "Automatic landing honors the repository CI rules"
description: "The landing gate no longer rejects a repository solely for optional strict CI or ruleset bypass actors."
generated: {"by": "pi/gpt-6.2-astra", "at": "2026-12-10T09:56:36-06:00"}
seq: 5
kind: "fix"
components: ["script/merge-gate", "script/land-lane"]
evidence: ["test run"]
watches: []
test: ""
asked: "2026-12-10: Remove the local gate's strict-CI and no-bypass prerequisites; leave the GitHub rules unchanged."
---

## Change

Require a GitHub pull request rule that allows merge commits, required status checks, and a rule blocking force updates. Do not require strict status checks or an empty bypass list. Before asking GitHub to merge, the tool still checks the tested head and re-reads the base ref. GitHub's merge API pins the head, not the base, so with non-strict CI a concurrent base update after that last check can still race the merge.

## Evidence

test run

## Result

The native PR landing path keeps its existing checks and accepts the branch rules currently published for dotfiles master. No GitHub settings were changed.

## Watch

-

## Back-out

Restore the strict-status and bypass-list predicates in lane_pr.py.
