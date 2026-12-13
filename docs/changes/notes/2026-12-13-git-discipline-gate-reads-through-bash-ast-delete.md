---
type: "Change"
change_type: "changed"
title: "Git discipline gate reads through bash_ast; delete final four legacy shell_* parsers"
description: "Switch git_discipline_gate, full_check, and pytest_config onto bash_ast; add bash_ast.UNREADABLE sentinel across the five git-gate readers; tighten TL003 to ban shlex.split() everywhere; delete shell_command, shell_options, shell_quoting, shell_statements and their tests."
generated: {"by": "antigravity/gemini-3", "at": "2026-12-13T11:52:00-06:00"}
seq: 7
origin: "work-count"
kind: "fix"
components: ["script/shell-parsers", "script/git-discipline-gate"]
evidence: ["tests"]
watches: []
test: ""
queue: "136"
---

## Change

Switched `gates/git_discipline_gate.py`, `review/full_check.py`, and `lib/pytest_config.py` onto `bash_ast.read_command`, `command_words`, `git_subcommand_options`, and `launched_command`. Added `bash_ast.UNREADABLE` across `git_calls`, `git_commit_calls`, `directory_emptying_deletes`, `masked_commit_pipelines`, and `land_lane_calls`, with `git_discipline_gate` handling `no-parser` (fail-open with stderr notice) and unreadable commands (fail-closed when naming `git`, `gh`, `rm`, or land-lane scripts) up front. Updated `tests/toolkit_lint.py` TL003 to forbid `shlex.split()` everywhere, updated `test_import_guard.py`, `toolkit_paths.py`, `ruff.toml`, and `bench-classes.json`, and deleted `shell_command.py`, `shell_options.py`, `shell_quoting.py`, `shell_statements.py` and their three test files.

## Evidence

All 16 Phase 8 test files (363 tests), the full 6,355-test `dotfiles` suite, `tests/lint.sh`, and `gate_replay.py --ref origin/master` pass with 0 diffs across all 78 corpus calls (`git-discipline-gate` 58.0ms vs 60.3ms on `origin/master`), and zero references to any of the nine deleted `shell_*` modules remain. Fixed `git_calls._has_conditional_cd` to distinguish a same-line `ls & cd /x` from a next-line `git status &\ncd /linked`.

## Result

All nine hand-rolled `shell_*` parser modules are deleted; the entire toolkit parses Bash commands through `lib/bash_ast.py`.

## Watch

-

## Back-out

Revert the Phase 8 commit to restore `shell_command.py`, `shell_options.py`, `shell_quoting.py`, `shell_statements.py` and the previous `git_discipline_gate.py`.
