---
type: "Change"
change_type: "fixed"
title: "Block a pathless code resume while its checkout is busy"
description: "A pathless resume via the code Skill is denied when a same-session fork still runs on a named plan in the current checkout."
generated: {"by": "process:pi", "at": "2026-12-10T00:04:49-06:00"}
seq: 1
kind: "fix"
components: ["script/code-launch-gate"]
evidence: ["session"]
watches: []
test: "tests/scripts/test_code_launch_gate.py::CodeLaunchGateTest.test_a_pathless_resume_cannot_overlap_a_running_fork_in_its_checkout"
queue: "382"
---

## Change

A top-level Skill call to `code` with pathless `resume` arguments is denied when a same-session fork is still running on a named plan in the current checkout. The shared plan resolver also recognizes legacy plans stored in a linked worktree's Git directory. Explicit plan launches retain their existing exact-plan check.

## Evidence

session

## Result

With the captured Skill event’s args replaced by `resume go on`, the gate denies the call from the live fork’s checkout and passes it from the other checkout. The linked-worktree replay also denies when the live fork uses a plan under the worktree's Git directory.

## Watch

-

## Back-out

Revert the commit.
