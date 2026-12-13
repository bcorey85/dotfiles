---
type: "Change"
change_type: "changed"
title: "Collapse six oversized toolkit scripts below the 800-line limit"
description: "Split six oversized toolkit scripts below the 800-line limit by extracting cohesive helper modules with preserved public re-exports."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-13T14:25:34-06:00"}
seq: 10
origin: "session-report"
kind: "fix"
components: ["script/git-discipline-gate", "script/bash-ast", "script/check-scope", "script/launched-command", "script/script-core", "script/full-check"]
evidence: ["tests"]
watches: []
test: ""
queue: ["571", "572", "573", "574", "575", "576"]
---

## Change

Extracted cohesive helper modules from the six toolkit scripts that exceeded the 800-line limit while keeping every existing public export intact:
- `gates/git_discipline_gate.py` (904 -> 695 lines): extracted push review-reminder and refspec-expansion checks to `lib/git_push_checks.py`.
- `lib/bash_ast.py` (914 -> 609 lines): extracted AST data types, constants, and node helpers to `lib/bash_ast_nodes.py`.
- `lib/check_scope.py` (1000 -> 691 lines): extracted runner tables and per-step runner predicates to `lib/check_runners.py`.
- `lib/launched_command.py` (998 -> 709 lines): extracted container unwrapping to `lib/docker_command.py` and launcher option tables to `lib/launcher_options.py`.
- `lib/script_core.py` (851 -> 539 lines): extracted markdown, JSON, text, env-assignment, and numbered-list helpers to `lib/script_text.py`.
- `review/full_check.py` (877 -> 691 lines): moved dependency/log helpers to `review/full_check_base.py` and targeted check execution to `review/full_check_targeted.py`.

## Evidence

Full dotfiles lint (`bash tests/lint.sh`, 607 files) and targeted script test suites (832 tests across 13 test files) pass with zero behavior changes.

## Result

All six scripts are now between 539 and 709 lines, under the 800-line ceiling, with every caller and test suite passing unchanged.

## Watch

-

## Back-out

Revert the branch commit; no on-disk state or public CLI contracts changed.
