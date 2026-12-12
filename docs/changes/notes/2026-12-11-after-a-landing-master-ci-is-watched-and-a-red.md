---
type: "Change"
change_type: "fixed"
title: "After a landing, master CI is watched and a red merge is reverted"
description: "land_lane now watches master CI on the merged commit and reverts it through merge_gate_revert when that run ends red; rate gains a --days window."
generated: {"by": "pi/muse-ember-1.1-free", "at": "2026-12-11T14:51:02-06:00"}
seq: 8
kind: "fix"
components: ["script/herdr-worktree-prune", "script/merge-gate"]
evidence: ["reproduction"]
watches: []
test: ""
queue: "422"
---

## Change

merge_gate_revert gains watch_merged_head: it dispatches the test workflow on the base branch, waits for the run on the merged commit (one rerun of failed jobs), and on a confirmed red run records the merge if needed, reverts it through the existing revert_last_merge (which pushes the revert and pauses the gate), and reopens the issue the landed PR body names. Anything unjudgeable (no GitHub remote, no dispatch, no completed run in time) is reported skipped and reverts nothing. land_lane.land runs the watch after every pass that pushed (never on an already-merged resume), appending a green phrase to the outcome and stopping with the revert phrase on red. merge_gate_state gains has_merge_row/has_revert_row, and merge_gate_revert rate gains --days (default 30) so the weekly revert count is `rate --days 7`.

## Evidence

merge_gate_revert already reverted the newest gate merge, paused the gate and reported a 30-day rate, but nothing called it after a landing and script-tests does not run on master pushes. New tests in test_merge_gate_revert.py: a green dispatched run does not revert; a red run (twice, after rerun) reverts and reopens the named issue; no GitHub remote skips without dispatching; reopen parses owner/repo#number from the PR body; rate --days 7 reports window_days 7 as JSON. test_land_lane.py's green-landing summary now expects the master-watch phrase. tests/lint.sh passed on all edited files; test_merge_gate_revert.py (15 tests) and test_land_lane.py (59 tests) passed through tests/parallel_tests.py from the edited worktree.

## Result

A landing whose merged tree breaks master CI is reverted and the gate paused without a human prompt, and the source issue is reopened. A green master run is named in the landing summary. Landings through local remotes without GitHub skip the watch unchanged.

## Watch

-

## Back-out

Revert watch_merged_head, the land_lane watch hook, has_merge_row/has_revert_row and the rate --days option.
