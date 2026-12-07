---
type: "Change"
change_type: "added"
title: "bash_ast read_command reads a Bash command into statements"
description: "bash_ast gains read_command, one memoized parse with statements, redirects, heredocs and unreadable reasons; masked_commit_pipelines reads through it; check_output reads macOS framework python's missing-script line."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T23:06:25-06:00"}
seq: 41
kind: "fix"
components: ["script/bash-ast", "script/masked-commit-pipelines", "script/check-output"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_check_output.py::CheckOutputTest.test_a_macos_framework_python_missing_script_line_stops_the_check"
---

## Change

`lib/bash_ast.py` gains `read_command`: one memoized parse per command text, giving statements with words, redirects, heredocs, character spans and an unreadable reason (no parser, syntax, zsh, gap). The walkers live in `bash_ast_steps.py`, `bash_ast_words.py` and `bash_ast_walk.py`. `masked_commit_pipelines` finds statements with `statement_at`. The old step relations in `shell_steps` and `shell_statements` are renamed `legacy_*` until their modules go. `lib/check_output.py` reads the missing-script line of a macOS framework python (`.../MacOS/Python: can't open file`), so coder_gate counts it as a command error on macOS. CI pins tree-sitter CLI v0.26.9.

## Evidence

judgment: Phase 1 of the shell-parsers plan (agent-evals #136); the macOS line came from the first macos-latest CI run.

## Result

The named test covers the macOS line. test_bash_ast covers read_command.

## Watch

-

## Back-out

Revert this commit.
