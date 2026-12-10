---
type: "Change"
change_type: "fixed"
title: "Block a pathless code resume while its checkout is busy"
description: "A pathless code resume refuses to run alongside a live code fork from the same session when its plan belongs to the current checkout."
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

`claude/.claude/scripts/gates/code_launch_gate.py` checks the current checkout for a live fork on a named plan before allowing `/code resume` without a plan argument. Explicit plan launches retain their existing exact-plan check.

## Evidence

session

## Result

The captured Skill event with a pathless resume returned no decision before the fix. Replayed against a live fork on a plan in the same Git checkout, it now returns a denial naming that fork. All 30 launch-gate tests pass without a model call.

## Watch

-

## Back-out

Revert the commit.
