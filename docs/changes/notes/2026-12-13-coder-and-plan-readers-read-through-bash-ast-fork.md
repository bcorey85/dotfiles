---
type: "Change"
change_type: "changed"
title: "Coder and plan readers read through bash_ast; fork_review refuses a phase end after unreadable calls"
description: "Coder and plan readers read through read_command and give no words on unreadable text; fork_review refuses a phase end after an unreadable call; bash_ast parser loading moved to bash_ast_parse."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-13T07:21:34-06:00"}
seq: 3
origin: "session-report"
kind: "fix"
components: ["script/shell-parsers", "script/coder-gate", "script/fork-review"]
evidence: ["tests"]
watches: []
test: ""
---

## Change

gate_commands, coder_gate_commands, plan_verification, clone_pairs, bash_ast_file_writes, command_file_writes, inline_python_writes, transcript_anchors, reuse_searches and repo_file_writes read through `bash_ast.read_command` and give no words on unreadable text. fork_review refuses a phase end when an unreadable phase_start, plan_edit or full_check call follows the coder. `bash_ast.py` is split: parser loading moved to `lib/bash_ast_parse.py`, and `bash_ast` re-exports `BashNode`, `bash_grammar_path`, `encode_source` and `parse_bash`.

## Evidence

The bash_ast and fork_review gate tests pass.

## Result

Unreadable command text gives no words in these readers. A phase end after an unreadable phase_start, plan_edit or full_check call is refused. Existing imports of the four re-exported names from `bash_ast` keep working.

## Watch

-

## Back-out

Revert the readers, the fork_review check and the module split together.
