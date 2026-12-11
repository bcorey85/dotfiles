---
type: "Change"
change_type: "changed"
title: "land_lane and merge_gate take --local-tests for fast-track hotfix lanes"
description: "land_lane.py and merge_gate.py accept --local-tests, which lands on a green local suite with no wait on the GitHub run; without the flag every lane still waits on the GitHub run."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T15:52:53-06:00"}
seq: 22
kind: "user-rule"
components: ["script/land-lane", "script/merge-gate"]
evidence: ["user rule"]
watches: []
test: ""
asked: "2026-12-07: land a fast-track hotfix lane as soon as its local tests pass, with no wait on GitHub CI; other lanes unchanged"
proof: []
unmeasured: "Wall time from a green local suite to the push on hotfix lanes; the work logs carry no per-land timing yet."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

- `scripts/tools/land_lane.py`: the module constant `TEST_SOURCE` is gone. `tests_pass`, `land_once` and `land` take `test_source` (default `GITHUB_RUN`); `--local-tests` makes the run pass `LOCAL_SUITE`, so the suite runs locally unless a green receipt covers the tree. The rerun line keeps the flag.
- `scripts/tools/merge_gate.py`: the same flag, passed down to `land_lane.land`; its rerun line and the land_lane line it names for a user stop keep the flag.
- `scripts/CLAUDE.md` owner line for land_lane names the flag in place of `TEST_SOURCE`.
- `tests/scripts/test_land_lane.py`: the local-suite class passes `--local-tests` in place of running a patched copy of the script; the in-process helper passes `test_source`.
- The git-discipline gate needed no change: the plain form allows any word of dash, letter and dot characters after the lane path.

## Evidence

User rule, 2026-12-07: a fast-track hotfix lane lands as soon as its local tests pass; every other lane keeps waiting on the GitHub run.

## Result

test_land_lane and test_merge_gate pass; lint clean on the changed files.

## Watch

The next fast-track hotfix land: the session runs `merge_gate.py <lane> --local-tests` and the push follows the local suite.

## Back-out

Revert this commit; every land waits on the GitHub run again.
