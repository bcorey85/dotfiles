---
type: "Change"
change_type: "added"
title: "One command reverts the last auto-merged dotfiles change and pauses the merge gate"
description: "merge_gate_revert.py reverts the newest gate merge on master and pauses merge_gate.py; merge_gate.py records merges, refuses while paused, and self-pauses when the 30-day revert rate reaches 20%."
generated: {"by": "antigravity/gemini", "at": "2026-12-04T20:46:05-06:00"}
seq: 14
kind: "fix"
components: ["script/merge-gate", "script/merge-gate-revert"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_merge_gate_revert.py::MergeGateRevertTest"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

- Added `claude/.claude/scripts/lib/merge_gate_state.py` to own the merge gate's pause file (`~/.claude/state/merge-gate/paused`), merge/revert history (`history.jsonl`), and 30-day revert-rate threshold check (`20%` with at least `5` merges).
- Added `claude/.claude/scripts/tools/merge_gate_revert.py` (`revert`, `pause`, `resume`, `status`, `rate`) so one command reverts the newest unreverted gate merge on `master`, pushes the revert commit, records it, and pauses the gate.
- Updated `claude/.claude/scripts/tools/merge_gate.py` to refuse landings when paused (naming the pause file), self-pause at the 30-day revert-rate threshold, and record each landed commit in `history.jsonl`.
- Added both new files to `EXCLUDED_FILES` in `claude/.claude/scripts/lib/merge_gate_paths.py` and updated `tests/scripts/test_merge_gate_paths.py` for the new excluded files and `scripts/.local/bin/`.

## Evidence

Judgment: auto-merged dotfiles changes reach every session immediately; one-command revert, a pause file, and a revert-rate circuit breaker bound the blast radius of a bad merge.

## Result

- `tests/scripts/test_merge_gate_revert.py`: 4 tests pass (revert of last merge + pause, refusal while paused naming pause file, resume lifting pause, self-pause at 20% 30-day revert rate).
- `tests/scripts/test_merge_gate_paths.py`: 29 tests pass.
- `tests/scripts/test_merge_gate.py`: 54 tests pass.
- `bash tests/lint.sh` and `python3 tests/duplicate_code.py` pass on all changed Python files.

## Watch

None; revert rate is reported directly by `bin/merge_gate_revert_rate.py` during work intake.

## Back-out

Revert the commit that adds `merge_gate_state.py`, `merge_gate_revert.py`, and the `merge_gate.py` pause/recording hooks.
