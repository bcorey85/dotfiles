---
type: "Change"
change_type: "added"
title: "Branch facts hooks took about 80 ms combined for a Bash call that creates a commit"
description: "The branch facts hook adds a median of about 37 ms before and 42 ms after a Bash call."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-11T18:37:51-06:00"}
seq: 18
kind: "procedure-rule"
components: ["script/branch-facts"]
evidence: ["census"]
watches: []
proof: ["2026-12-11 run: 20 pre/commit pairs on a temporary repo, one real commit between each pair, gave pre median 36.8 ms (max 41.5) and commit median 42.3 ms (max 46.1), exit 0 and no stderr each, and 20 commit facts written"]
---

## Change

The latency of the branch facts hook (`telemetry/branch_facts.py`) is measured. It runs before and after every Bash call, so its cost is paid on each.

## Evidence

census: 20 pre/commit pairs with a real commit between them, each a fresh process, HOME set to an empty directory.

## Result

Median 36.8 ms for `pre` and 42.3 ms for `commit` on a call that made a commit, so about 80 ms combined for that call.

## Watch

-

## Back-out

-
