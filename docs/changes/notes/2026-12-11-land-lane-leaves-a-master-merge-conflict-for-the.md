---
type: "Change"
change_type: "fixed"
title: "land_lane leaves a master merge conflict for the lane to resolve and rerun"
description: "tools/land_lane.py aborted any conflict when merging master into a lane, so every conflict needed a human hand-off. It now leaves the merge in progress, stops naming the conflicted files and the rerun, and refuses a rerun while MERGE_HEAD remains (unresolved conflicts listed, or commit the resolved merge). After the lane commits the resolution, the rerun retests the resolved tree and lands it."
generated: {"by": "pi/gpt-6.2-sol", "at": "2026-12-11T10:21:51-06:00"}
seq: 2
kind: "fix"
components: ["script/land-lane"]
evidence: ["agent-evals#420: planted conflict against master resolves in the lane and lands on rerun in tests/scripts/test_land_lane.py"]
watches: []
test: "tests/scripts/test_land_lane.py::LandLaneTest::test_a_left_conflict_resolved_and_committed_in_the_lane_lands_on_rerun"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`merge_base_into_lane` no longer aborts a conflicted merge of <remote>/<base> into the lane; it raises a stop naming the conflicted files, says the merge is left in progress, and prints the rerun line main() already adds. `land_once` now starts with `stop_on_unfinished_merge`: while MERGE_HEAD exists it stops before anything else, listing unresolved conflicts or naming the commit step when the resolution is staged. Once the lane commits the merge, the normal flow runs: base is an ancestor, tests (CI or local suite) cover the resolved tree, and the landing completes. A merge that fails without a conflicted path is still reported as itself and left untouched.

## Evidence

agent-evals#420 (user-ruled factory gap, 2026-12-10): land_lane stopped on any conflict with master and every conflict needed a human. The planted-conflict tests in tests/scripts/test_land_lane.py cover both routes: the local-suite class resolves and commits in the lane and lands on rerun, and the GitHub-route class stops before any run is read with gh.calls() empty.

## Result

`python3 tests/parallel_tests.py test_land_lane.py`: 59 tests OK. `bash tests/lint.sh` on both changed files: all checks passed.

## Watch

None.

## Back-out

Revert the commit.
