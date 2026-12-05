---
type: "Change"
change_type: "changed"
title: "Harden merge-gate excluded imports, fix rerun path, and widen paths with rule-meter check"
description: "Walk transitive Python imports into merge_gate_paths.EXCLUDED_FILES, point linked-worktree rerun lines at the main checkout's gate, widen .claude/merge-gate-paths to skills, agents, rules, and docs/rule-anchors.md, and verify rule-meter counts in change notes."
generated: {"by": "antigravity/gemini", "at": "2026-12-04T21:17:10-06:00"}
seq: 15
kind: "fix"
components: ["script/merge-gate", "script/git-discipline-gate"]
evidence: ["tests", "user rule"]
watches: []
test: "tests/scripts/test_merge_gate.py::MergeGateTest::test_transitive_import_launched_command_fails_excluded_and_exits_three"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

- `claude/.claude/scripts/lib/merge_gate_paths.py`: replace the hand-kept Python-module entries in `EXCLUDED_FILES` with an AST import walk (`imported_script_files`) starting from `merge_gate.py`, `merge_gate_revert.py`, `land_lane.py`, and `land_lane_calls.py`, so every transitive import under `claude/.claude/scripts/` (including `launched_command.py`, `shell_command.py`, `git_raw_diff.py`, and `script_utils.py`) stays excluded automatically.
- `claude/.claude/scripts/tools/merge_gate.py`: resolve `rerun_line` through `main_gate_path()` so invoking a lane worktree's copy of `merge_gate.py` prints a rerun command targeting the main checkout's gate rather than the linked worktree copy.
- `.claude/merge-gate-paths`: widen landable paths to include `claude/.claude/skills/`, `claude/.claude/agents/`, `claude/.claude/rules/`, and `docs/rule-anchors.md` alongside `claude/.claude/scripts/`, `tests/scripts/`, `docs/changes/`, and `scripts/.local/bin/`. `CLAUDE.md`, `orchestration.md`, `settings.json`, and safety gates remain excluded.
- `claude/.claude/scripts/tools/merge_gate.py`: implement `check_rule_meter` to inspect added/modified change notes in the lane diff and pass when a rule-prose edit carries valid rule-meter on/off counts in `Result` (or is a `kind: "fix"` non-rule wiring edit), failing with a clear detail when rule-meter evidence is missing.

## Evidence

Unit tests cover the transitive import walk, `launched_command.py` failing `excluded` with exit 3, the linked-worktree rerun line naming the main checkout's gate, and skill edits with rule-meter counts, `kind: "fix"` wiring notes, and pending notes.

## Result

All 89 tests in `test_merge_gate.py` and `test_merge_gate_paths.py` pass, and `bash tests/lint.sh` is clean on all modified Python files.

## Watch

—

## Back-out

Revert this commit on dotfiles `master`.
