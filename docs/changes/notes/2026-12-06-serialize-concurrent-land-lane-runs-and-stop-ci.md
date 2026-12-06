---
type: "Change"
change_type: "fixed"
title: "Serialize concurrent land_lane runs and stop CI retry storms"
description: "Serialize concurrent land_lane.py runs on <main_git_dir>/land-lane.lock via file_lock.py and stop duplicate/superseded script-tests CI runs."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-06T16:17:40-06:00"}
seq: 13
kind: "fix"
components: ["script/land-lane"]
evidence: ["judgment"]
watches: []
test: ""
---

## Change

- `claude/.claude/scripts/tools/land_lane.py`: wrap the retry loop in `land()` with an exclusive lock on `<git-common-dir>/land-lane.lock` via `file_lock.hold_exclusive` (`LAND_LOCK_TIMEOUT_SECONDS = github_run.RUN_TIMEOUT_SECONDS`), turning a lock timeout into `LandError`. Keeps `merge-gate.lock` on `push_guard` so `merge_gate_revert.py` stays unblocked during CI waits.
- `.github/workflows/script-tests.yml`: add top-level `concurrency` (`group: script-tests-${{ github.ref }}`, `cancel-in-progress: true`) and `branches-ignore: [master]` under `on.push`, keeping the 6-part matrix.

## Evidence

Concurrent `land_lane.py` runs raced on `master` pushes, triggering retry storms, superseded branch CI runs, and duplicate `master` runs that starved GitHub Actions runners.

## Result

`bash tests/lint.sh claude/.claude/scripts/tools/land_lane.py` passes and `python3 tests/parallel_tests.py test_land_lane.py` passes (50/50 tests).

## Watch

-

## Back-out

Revert the commit on `fix/land-lane-serialize-and-ci`.
