---
type: "Change"
change_type: "fixed"
title: "Gates import one small refusal module and land-lane reads the hook-python launcher as Python"
description: "wait_loop_gate and rg_path_gate import a stdlib-only gate_refusal module in place of hook_input, so each gate starts in about 35 ms in place of 50 ms, and the land-lane deny catches land_lane.py run through the hook-python launcher."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-28T11:54:23-06:00"}
seq: 2
kind: "fix"
components: ["script/wait-loop-gate", "script/rg-path-gate", "script/git-discipline-gate"]
evidence: ["review", "tests"]
watches: []
test: "tests/scripts/test_hook_input.py::GateRefusalImportTest::test_the_deny_helpers_load_without_script_utils; tests/scripts/test_hook_input.py::GateRefusalImportTest::test_hook_input_reexports_the_same_helpers; tests/scripts/test_git_discipline_gate.py::LandLaneGateTest::test_every_form_that_runs_the_script_is_denied; tests/scripts/test_git_discipline_gate.py::LandLaneGateTest::test_a_mention_that_runs_nothing_passes"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

New `claude/.claude/scripts/lib/gate_refusal.py` owns `GATE_TAG`, `hook_name`, `refusal_reason`, `decision_line` and `emit_decision`, with stdlib imports only. `hook_input.py` re-exports them, so its callers are unchanged. `wait_loop_gate.py` and `rg_path_gate.py` import `gate_refusal` directly. `land_lane_calls.py` treats the `hook-python` launcher as a Python interpreter, run bare or through `sh`, `bash`, `zsh`, `dash` or `ksh`.

The branch-end structure pass then replaced two local copies in `land_lane_calls.py` with `memory_cap_scope.program_words` (renamed from `test_program_words`) and `shell_command.skip_options`, and `land_lane.dirty_files` returns only the status codes, since its one caller dropped the rename map.

## Evidence

The branch-wide review of weekend-toolkit-fixes-v3 found that both gates pulled in `hook_input` and its `script_utils` chain on every Bash call, about 50 ms each; with `gate_refusal` they start in about 35 ms. It also found that `sh ~/.claude/scripts/tools/hook-python .../land_lane.py <lane>` passed the land-lane deny. The touched test files give 54 tests OK, and ruff is clean.

## Result

Two Bash-hook gates start faster on every call, and the land-lane deny holds for the launcher form.

## Watch

None: the tests are the check.

## Back-out

`git revert` the commit.
