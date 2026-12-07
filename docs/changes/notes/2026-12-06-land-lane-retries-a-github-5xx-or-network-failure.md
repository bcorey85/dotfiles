---
type: "Change"
change_type: "fixed"
title: "land_lane retries a GitHub 5xx or network failure of gh run list"
description: "github_run.py tries `gh run list` again after 15, 30 and 60 seconds when it fails on a GitHub 5xx or a network error, within the run timeout, so land_lane.py and merge_gate.py no longer stop on one HTTP 502."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T20:00:41-06:00"}
seq: 33
kind: "fix"
components: ["script/land-lane", "script/merge-gate"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_github_run.py::GithubRunTest.test_a_github_5xx_on_run_list_is_tried_again_until_the_run_reads_green"
---

## Change

`lib/github_run.py` reads `gh run list` through one loop: a failure whose text names a 5xx status or a network error is tried again after 15, 30 and 60 seconds, while the run timeout lasts. Any other failure stops at once, as before.

## Evidence

census

## Result

A transient HTTP 502 during the wait for the script-tests run no longer ends a land_lane or merge_gate run.

## Watch

-

## Back-out

Revert the commit.
