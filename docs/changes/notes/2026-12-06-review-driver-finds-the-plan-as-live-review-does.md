---
type: "Change"
change_type: "added"
title: "review_driver finds the plan as live /review does"
description: "With no --plan, the driver takes the plan the code-phase run file names, through live review_launch.launch_plan."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T09:51:06-06:00"}
seq: 15
kind: "fix"
components: ["script/review-core"]
evidence: ["none"]
watches: []
test: ""
---

## Change

`run_loop` calls `review_launch.launch_plan(repo, None)`, which reads the `plan` key of the code-phase run file under the
git dir and keeps it only when it names a file in the repo.

## Evidence

None: a port of live /review with empty arguments.

## Result

Not measured.

## Watch

None.

## Back-out

Drop the `launch_plan` call.
