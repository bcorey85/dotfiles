---
type: "Change"
change_type: "fixed"
title: "Revert the failed landing by exact commit through a tested pull request"
description: "A confirmed failure of base CI opens a separate hotfix PR for the exact failed commit, even if another merge has landed. The automatic path never pushes a revert directly to the base."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-12T12:44:43-06:00"}
seq: 2
kind: "fix"
components: ["script/merge-gate"]
evidence: ["reproduction"]
watches: []
test: "tests/scripts/test_merge_gate_revert.py::MergeGateRevertTest.test_watch_red_run_reverts_and_reopens_the_source_issue"
queue: "422"
---

## Change

`claude/.claude/scripts/tools/merge_gate_revert.py` pauses the gate after a failed rerun. In a temporary worktree at the fetched base it opens a separate hotfix claim and PR, then reverts the failed SHA (first parent for a merge). It uses `claude/.claude/scripts/tools/land_lane.py` for a single landing pass under the existing lock. A required rollback claim rules out an unclaimed PR, an indirect base push and a local-remote fallback. The PR must pass CI on the tested head and the normal publication checks. The watcher does not call itself on a rollback.

Record the failed SHA and the GitHub merge SHA on publication. Reopen the source issue and close the rollback issue after confirmation. Conflicts and failed checks leave the gate paused for recovery. The explicit manual revert command remains separate.

## Evidence

reproduction

## Result

The old automatic path selected the newest row and pushed directly. In a disposable Git repo the landing CLI and real queue commands ran against simulated GitHub responses. A second commit landed after the broken merge. Two failing CI attempts led to a separate green rollback PR. Only the later file survived, history recorded the original broken merge, the gate paused, the source issue reopened and the rollback issue closed. No production revert was attempted.

## Watch

Compare the first live rollback PR with the failed SHA and the recorded merge SHA.

## Back-out

Revert this change together with the automatic watch; do not restore latest-row selection to unattended rollback.
