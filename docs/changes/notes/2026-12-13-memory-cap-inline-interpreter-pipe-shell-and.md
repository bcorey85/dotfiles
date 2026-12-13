---
type: "Change"
change_type: "changed"
title: "Memory cap, inline interpreter, pipe shell, and comment bloat gates read through bash_ast"
description: "Switch memory_cap_scope, inline_interpreter_hint, pipe_shell_check and comment_bloat_gate onto bash_ast.read_command, quoted_spans and heredoc_body_line_numbers; drop their shell_* imports and text-rebuilding fallbacks."
generated: {"by": "antigravity/gemini-3", "at": "2026-12-13T11:36:00-06:00"}
seq: 5
origin: "work-count"
kind: "fix"
components: ["script/shell-parsers", "script/inline-interpreter-hint", "script/comment-bloat-gate"]
evidence: ["tests"]
watches: []
test: ""
queue: "136"
---

## Change

Switched `lib/memory_cap_scope.py`, `gates/inline_interpreter_hint.py`, `tools/pipe_shell_check.py`, and `gates/comment_bloat_gate.py` to read through `bash_ast.read_command`, `bash_ast.quoted_spans`, and `bash_ast.heredoc_body_line_numbers`. Removed `LEADING_LIST_KEYWORDS`, `_cap_single_step`, `_capped_step`, `_capped_lines`, `unparsed_runs_stdin_code`, `part_reads_stdin_code`, `split_part_reads_stdin_code`, and all `shell_*` imports from these four files. `capped_command` now preserves leading blanks and rewrites commands containing comments; `inline_interpreter_hint` blanks comments alongside quoted spans and fails open on unreadable top-level text; `comment_bloat_gate` keeps heredoc `#` lines as data even on shell files with syntax errors and fails open when no parser is available.

## Evidence

All 5 Phase 6 test suites (`test_memory_cap_scope`, `test_inline_interpreter_hint`, `test_pipe_shell_check`, `test_comment_bloat_gate`, `test_one_script_change`), `tests/lint.sh`, and `gate_replay.py --ref origin/master` pass with 0 diffs across all 78 corpus calls.

## Result

The four gates share `bash_ast` with zero remaining `shell_*` imports.

## Watch

-

## Back-out

Revert the Phase 6 commit to restore the previous `shell_*`-based implementations of these four files.
