---
type: "Change"
change_type: "fixed"
title: "Code launch checks the checkout that owns the named plan"
description: "A /code launch with a plan in another checkout checks for holders of the plan checkout."
generated: {"by": "process:pi", "at": "2026-12-09T23:40:12-06:00"}
seq: 8
kind: "fix"
components: ["script/code-launch-gate"]
evidence: ["session"]
watches: []
test: ""
---

## Change

Resolve the plan before checking the checkout for another writer. Without a resolvable plan checkout, keep the current-directory check.

## Evidence

Session report and hook replay.

## Result

Another writer in the launcher's checkout no longer blocks a launch targeting a different checkout, but another writer holding the target checkout now blocks it.

## Watch

-

## Back-out

Revert the change to the launch gate.
