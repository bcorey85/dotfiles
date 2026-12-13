---
type: "Change"
change_type: "changed"
title: "Format dotfiles Python with ruff, check format in lint, and format Python at turn end"
description: "Format all 598 dotfiles Python files with ruff 0.17.6 (AST-verified zero behavior change), add ruff format --check to tests/lint.sh (whole-tree and per-file) with CI pinned to ruff==0.17.6, and teach format_changed.py to format Python in repos that configure ruff format."
generated: {"by": "antigravity/gemini-3", "at": "2026-12-13T13:38:00-06:00"}
seq: 9
origin: "user"
kind: "fix"
components: ["script/format-changed", "script/format-files"]
evidence: ["tests"]
watches: []
test: ""
queue: "519"
---

## Change

Formatted all Python files in `dotfiles` with `ruff format` (`0.17.6`, verified with AST comparison across all 547 reformatted files; converted `\0` before digits to `\x00` in two test fixtures so string merging preserves exact bytes). Added `[format]` to `ruff.toml`, added `ruff format --check` to `tests/lint.sh` (whole-tree and per-file mode), bumped CI `script-tests.yml` to `ruff==0.17.6`, compacted static option sets via `command_words.word_set` in `check_scope.py` and `launched_command.py` and tightened `_CLI_CONTEXT` in `hillclimb_reads.py` to stay under the 1,000-line cap after formatting, and updated `gates/format_changed.py` + `lib/format_files.py` to run `ruff format` on edited Python files at turn end in repos that configure `ruff format` (without `ruff check --fix`).

## Evidence

AST comparison passed with 0 mismatches across all 547 reformatted files; `ruff format --check .`, `tests/lint.sh`, and the test suites pass.

## Result

`dotfiles` Python is formatted once and enforced by `tests/lint.sh`, and Claude Code turns format edited Python files in repos that configure `ruff format`, preventing stray formatting diffs.

## Watch

-

## Back-out

Revert the `#519` commits.
