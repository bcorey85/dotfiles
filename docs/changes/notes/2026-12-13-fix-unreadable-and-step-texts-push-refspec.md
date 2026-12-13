---
type: "Change"
change_type: "changed"
title: "Fix unreadable and_step_texts, push refspec positional walk, and single-quoted redirect var expansion"
description: "Return None from bash_ast_steps.and_step_texts on unreadable commands, replace set-based push positional filtering in git_discipline_gate with an index walk, and skip variable expansion inside single-quoted redirect targets in bash_ast_file_writes."
generated: {"by": "antigravity/gemini-3", "at": "2026-12-13T12:46:00-06:00"}
seq: 8
origin: "session-report"
kind: "fix"
components: ["script/shell-parsers", "script/git-discipline-gate"]
evidence: ["tests"]
watches: []
test: ""
queue: "584"
---

## Change

Fixed three post-merge review findings from `#136` (tracked in `#584`, items 1–3):
1. `lib/bash_ast_steps.py` (`and_step_texts`): return `None` when `not parsed.readable` instead of `[]`, matching its docstring contract.
2. `gates/git_discipline_gate.py` (`_raw_push_has_expanding_refspec`): walk push arguments by index (`_push_positional_nodes`) so option values matching a positional word or `--` are handled accurately.
3. `lib/bash_ast_file_writes.py` (`_with_variables_read`, `_redirect_write`): do not expand `$VAR` inside single-quoted redirect targets, and slice redirect operator prefix using UTF-8 byte offsets.

## Evidence

`tests/lint.sh`, `build_changes.py --check`, and all affected test suites pass.

## Result

Unreadable commands no longer read as empty step lists in `and_step_texts`, push refspec expansion checking tracks positional arguments accurately, and single-quoted redirect targets keep literal `$VAR` names.

## Watch

-

## Back-out

Revert the `#584` commit.
