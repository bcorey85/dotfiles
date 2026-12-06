---
type: "Change"
change_type: "fixed"
title: "Serialize land_lane merge-CI-push cycle per repo"
description: "land_lane.py serializes the merge-CI-push cycle with a per-repo flock and script-tests.yml cancels superseded runs per ref."
generated: {"by": "antigravity/gemini-4", "at": "2026-12-06T16:13:46-06:00"}
seq: 11
kind: "fix"
components: ["script/land-lane"]
evidence: ["live-run"]
watches: []
test: "tests/scripts/test_land_lane.py::HookAndSourceTest.test_second_lane_waits_on_per_repo_landing_lock_before_calling_gh"
---

## Change

`land_lane.land()` now holds a per-repo exclusive flock (`<git-common-dir>/land-lane.lock`, default 3600s timeout, override via `LAND_LANE_LOCK_TIMEOUT`) across the merge -> CI wait -> push cycle, after failing fast on a dirty lane or wrong base branch in `<main>`. `.github/workflows/script-tests.yml` adds a per-ref `concurrency` group with `cancel-in-progress: true` (issue #103).

## Evidence

live-run

## Result

Concurrent `land_lane.py` and `merge_gate.py` invocations on the same repo queue cleanly behind one active landing run instead of saturating GitHub Actions runners and throwing away green runs on `PushRejectedError`. `test_land_lane.py` (51 tests) and `test_merge_gate.py` (62 tests) pass, and `tests/lint.sh` passes.

## Watch

-

## Back-out

-
