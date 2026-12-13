---
type: "Change"
change_type: "changed"
title: "Library readers (check_scope, criteria_verdict, expected_red, test_run_output, script_core, suites_on_github, check_parts) read commands through bash_ast.read_command; node-based expansion checks in command_words"
description: "Seven library readers read commands through bash_ast.read_command, and command_words checks expansions on nodes."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-12T22:00:04-06:00"}
seq: 53
kind: "fix"
components: ["script/shell-parsers"]
evidence: ["tests"]
watches: []
test: ""
---

## Change

check_scope, criteria_verdict, expected_red, test_run_output, script_core, suites_on_github and check_parts read commands through `bash_ast.read_command`. `command_words` checks expansions on tree nodes.

## Evidence

The reader tests keep their cases, except two: `pytest "a` is now not a check, and the `--filterset=test(x)` input is now quoted.

## Result

Some gate answers change. Text that cannot be read gets each reader's unreadable value. Commands inside substitutions, unquoted heredoc bodies included, now count. The rest of a heredoc body is data. In and-steps, a group or loop is one `&&` step. `has_pipe` follows the tree's pipelines.

## Watch

-

## Back-out

Revert the readers and the command_words change together.
