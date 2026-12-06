---
type: "Change"
change_type: "changed"
title: "Add tree-sitter bash AST layer, split six over-1000-LOC scripts, and enforce size caps in lint.sh"
description: "Add lib/bash_ast.py backed by tree-sitter CLI + bash.so to close six git-gate bypasses, split all six >1000-LOC scripts under 1000 LOC, and enforce hard <=1000 LOC and startup-context size caps in tests/lint.sh."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-06T00:29:20-06:00"}
seq: 1
kind: "fix"
components: ["script/shell-command", "script/git-discipline-gate", "script/lint", "script/script-utils", "script/plan-format", "rule/global", "skill/coder-core"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_bash_ast.py::BashAstBypassTest.test_commit_message_naming_bash_keeps_no_verify"
queue: ["replace-four-hand-rolled-shell-parsers-in-lib", "split-six-over-1000-loc-dotfiles-scripts-and", "cap-always-loaded-startup-context-and-coder-core"]
---

## Change

- Added `claude/.claude/scripts/lib/bash_ast.py` (tree-sitter CLI + `bash.so`, ~1.6 ms) and wired `git_calls.py`, `git_destructive_calls.py`, `land_lane_calls.py`, and `launched_command.py` to close all six shell-parser bypasses.
- Split all six >1,000-LOC scripts (`script_utils.py`, `plan_format.py`, `review_loop_script.py`, `shell_command.py`, `full_check.py`, `hillclimb_reads.py`) into cohesive sibling modules under 1,000 LOC while preserving public re-exports.
- Added `check_size_caps` in `tests/test_quality.py` (invoked by `tests/lint.sh`) enforcing `<= 1,000 LOC` on all toolkit scripts (zero allowlists), `<= 60` lines on `CLAUDE.md`, and `<= 1,850` words on `coder-core/SKILL.md`.

## Evidence

census

## Result

All six bypass cases are denied in `tests/scripts/test_bash_ast.py`, every toolkit script is under 1,000 LOC, `tests/duplicate_code.py` passes, and `bash tests/lint.sh` enforces the caps mechanically.

## Watch

-

## Back-out

-
