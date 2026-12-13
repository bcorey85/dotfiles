---
type: "Change"
change_type: "changed"
title: "Quality check cap, wait loop, rg path, and deferred push read through bash_ast; delete shell_steps and shell_directory"
description: "Switch quality_check_cap, wait_loop_gate, rg_path_gate, and deferred_push_check onto bash_ast.read_command and placed_statements; treat --fix/--write check invocations as file-editing steps (#179); delete shell_steps, shell_directory, and bash_ast.ast_simple_commands."
generated: {"by": "antigravity/gemini-3", "at": "2026-12-13T11:45:00-06:00"}
seq: 6
origin: "work-count"
kind: "fix"
components: ["script/shell-parsers", "script/quality-check-cap", "script/wait-loop-gate", "script/rg-path-gate"]
evidence: ["tests"]
watches: []
test: ""
queue: "136"
---

## Change

Switched `gates/quality_check_cap.py`, `gates/wait_loop_gate.py`, `gates/rg_path_gate.py`, and `review/deferred_push_check.py` onto `bash_ast.read_command` and `launched_command.placed_statements`. Added `bash_ast.is_outer`, removed `bash_ast.ast_simple_commands`, folded in `#179` (`--fix`/`--write` check steps like `ruff check --fix x` count as file-editing steps before a chained check), and deleted `lib/shell_steps.py`, `lib/shell_directory.py`, and `tests/scripts/test_shell_steps.py`.

## Evidence

All 11 Phase 7 test suites (including the new `#179` `ruff check --fix` test) and `tests/lint.sh` pass, and zero references to `shell_steps` or `shell_directory` remain in the repo.

## Result

Only `git_discipline_gate.py` remains on the legacy `shell_*` modules (Phase 8); `shell_steps` and `shell_directory` are gone.

## Watch

-

## Back-out

Revert the Phase 7 commit to restore `shell_steps.py`, `shell_directory.py`, and the previous gate implementations.
