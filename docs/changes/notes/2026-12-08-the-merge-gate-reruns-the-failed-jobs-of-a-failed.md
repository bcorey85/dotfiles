---
type: "Change"
change_type: "changed"
title: "The merge gate reruns the failed jobs of a failed run it finds already finished"
description: "A merge_gate or land_lane run whose first read finds the GitHub run already failed reruns its failed jobs once and waits for the new attempt to end green."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-08T23:56:12-06:00"}
seq: 14
kind: "fix"
components: ["script/merge-gate", "script/land-lane"]
evidence: ["incident"]
watches: []
test: "tests/scripts/test_github_run.py::GithubRunTest.test_a_failed_run_on_the_first_read_gets_its_failed_jobs_rerun_once"
queue: "339"
---

## Change

`claude/.claude/scripts/lib/github_run.py` `require_green_run`: when the first read finds the newest run finished and not green, it runs `gh run rerun <id> --failed` once and waits for a newer attempt of that run (the `attempt` field). Only a completed attempt with conclusion success passes; a failed rerun, a refused rerun or a pending attempt past the timeout stops as before. A run that fails while the wait watches it still stops at once.

## Evidence

incident

## Result

A flaky CI failure no longer needs a new commit or a manual rerun: rerunning the gate reruns the failed jobs. Walked by hand over flake-then-green, rerun-fails-again, rerun-refused and fails-while-watched; the new github_run tests pin the rerun, the wait past the old attempt and the stop on a failed new attempt.

## Watch

-

## Back-out

Revert the commit.
