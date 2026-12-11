---
type: "Change"
change_type: "fixed"
title: "/review runs the driver detached where Bash has no background flag"
description: "/review step 1 says to start review_driver with nohup and wait on the pid in the run folder when Bash lacks run_in_background."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T07:13:07-06:00"}
seq: 6
kind: "fix"
components: ["skill/review"]
evidence: ["incident"]
watches: []
test: ""
unmeasured: "The rule meter runs on Claude Code, whose Bash has run_in_background, so it cannot grade the fallback clause."
---

## Change

`/review` step 1: run in the background with Bash `run_in_background: true`, or, when Bash lacks it, `nohup <command> &`, then wait until the pid in `<run folder>/pid` exits.

## Evidence

agent-evals #176: a harness without `run_in_background` ran the driver in the foreground, hit the 10-minute tool timeout mid-round and had to resume through nohup.

## Result

Rule meter not run (unmeasured).

## Watch

None.

## Back-out

Revert the line.
