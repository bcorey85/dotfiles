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

Collapsed and simplified the six toolkit scripts that exceeded the 800-line limit (-31 net lines across `claude/.claude/scripts/`), deleting dead code (`moved_head_before`, `process_stderr_text`, `BLOCKER_TAG_PATTERN`, `JSON_TYPE_NAMES`, `json_type_name`, `is_nonblank_string_list`, `unfenced_text`, `or_list`, `FULL_SUITE_IN_CI`), stale pre-`bash_ast` parser caveats, and repetitive boilerplate while extracting cohesive helper modules:
- `gates/git_discipline_gate.py` (904 -> 638 lines): extracted push review-reminder and refspec-expansion checks to `lib/git_push_checks.py`, deleted `moved_head_before`, simplified `check_coder_discard`, and trimmed stale rule-13 regex caveats.
- `lib/bash_ast.py` (914 -> 603 lines): extracted AST data types, constants, and node helpers to `lib/bash_ast_nodes.py`.
- `lib/check_scope.py` (1000 -> 676 lines): extracted runner tables and per-step runner predicates to `lib/check_runners.py`.
- `lib/launched_command.py` (998 -> 630 lines): extracted container unwrapping to `lib/docker_command.py` and launcher option tables to `lib/launcher_options.py`, compacted option tables, inlined `peeled_commands`, and trimmed stale parser caveats.
- `lib/script_core.py` (851 -> 471 lines): extracted markdown, JSON, text, env-assignment, and numbered-list helpers to `lib/script_text.py` (imported directly by `script_utils.py`, `script_state_io.py`, and `finding_paths.py`) and deleted 7 dead helpers/constants.
- `review/full_check.py` (877 -> 610 lines): moved dependency/log helpers to `review/full_check_base.py` and targeted check execution to `review/full_check_targeted.py`, trimmed the duplicated module docstring, and inlined `resolved_run_env`.

## Evidence

Full dotfiles lint (`bash tests/lint.sh`, 607 files) and targeted script test suites (973 tests across 14 test files) pass with zero behavior changes.

## Result

All six scripts are now between 471 and 676 lines (under the 800-line ceiling) with -31 net lines across `claude/.claude/scripts/`, and all 978 targeted tests pass.

## Watch

-

## Back-out

Revert the branch commit; no on-disk state or public CLI contracts changed.
