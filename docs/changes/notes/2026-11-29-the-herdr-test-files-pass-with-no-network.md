---
type: "Change"
change_type: "fixed"
title: "The herdr test files pass with no network"
description: "toolkit_paths.py sets MISE_OFFLINE unless the caller set it, and a warning on a helper's stderr no longer breaks a lane close or the worktree watch."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-29T03:18:38-06:00"}
seq: 2
kind: "fix"
components: ["script/herdr-lane-resume", "script/herdr-worktree-watch"]
evidence: ["test"]
watches: []
test: "tests/scripts/test_toolkit_paths.py::MiseOfflineTest::test_import_sets_mise_offline_when_the_caller_did_not"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`tests/scripts/toolkit_paths.py` sets `MISE_OFFLINE=1` at import when the caller has not set it. The new `scripts/.local/lib/capture-apart.bash` runs a command and keeps its stdout and stderr apart. `herdr-lane-resume` (the agent list of a close) and `herdr-worktree-watch` (the lane lookup) use it: a warning on stderr of a successful call is no longer parsed as JSON, and a failed call still prints its reason. The watch also finds herdr's `workspace_not_found` reply when a warning line comes before it.

## Evidence

55 tests in four files failed when mise could not reach nodejs.org: its WARN lines went into output that jq then parsed. The stderr tests fail against the old scripts.

## Result

Blocked network, `MISE_OFFLINE` unset: 56 failures in 206 tests before, 0 in 209 after (test_herdr_lane_resume, test_herdr_worktree_watch, test_herdr_wake_limited, test_herdr_lane_sweep).

## Watch

Read the next suite run on a machine where mise cannot reach nodejs.org.

## Back-out

Revert the Phase 1 commit; `capture-apart.bash` goes away with it.

