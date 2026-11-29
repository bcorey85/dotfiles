---
type: "Change"
change_type: "fixed"
title: "land_lane gate denies the script behind launcher options"
description: "The land_lane.py gate reads xargs, watch, flock and parallel past their listed options and denies a run of the script behind them; some forms still pass, and launched_command.py names the known limits. A denial that held before still holds, over-denials included."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-28T21:36:01-06:00"}
seq: 6
kind: "fix"
components: ["script/git-discipline-gate", "script/land-lane"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_git_discipline_gate.py::LandLaneGateTest::test_a_script_behind_launcher_options_is_denied"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

A new reader, `launched_command.py`, holds the xargs, watch and flock options and parallel's common ones, and gives the words or shell text each launcher runs. `land_lane_calls.py` keeps its old scan unchanged and also judges each entry the reader gives, so the gate only ever denies more: a command denied before is still denied.

The close pass records that a launcher inside another launcher, or in text one runs, is judged as the bare form (AC9 reworded by session agent-evals-c3-owner 2026-11-28). It adds the helper `nested_code_runs_land_lane`, and more option and form tests.

## Evidence

Judgment: the gate tests run the real gate on each form.

## Result

Run against the old library (2b911de22), the final gate tests fail 118 checks in six tests (117 errors, 1 failure). After the change the gate file passes (228 tests) and the reader file passes (16 tests). A sweep of 187 command forms through old and new `runs_land_lane` finds 0 that went from denied to allowed and 46 that went from allowed to denied, each a launcher run of the script behind its options, a wrapper or shell text. A sweep of the Bash commands in `~/.claude/projects` that hold xargs, parallel, watch, flock, land_lane or `-exec` parsed 10778 of 10778 distinct commands with 0 exceptions. Old and new `runs_land_lane` differ on 0, and both deny 2.

## Watch

None.

## Back-out

Revert the commit.
