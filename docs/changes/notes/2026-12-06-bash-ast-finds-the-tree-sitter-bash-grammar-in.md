---
type: "Change"
change_type: "fixed"
title: "bash_ast finds the tree-sitter bash grammar in user and system lib dirs"
description: "bash_ast looks for the bash grammar under ~/.local/share/tree-sitter/lib and /usr/lib/tree_sitter, returns an error tree on a syntax error, and SessionStart warns when no grammar is installed."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-06T22:21:22-06:00"}
seq: 40
kind: "fix"
components: ["script/bash-ast", "script/calibration-guard"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_bash_ast.py::BashAstCliPathTest.test_unterminated_quote_on_cli_path_keeps_an_error_tree"
---

## Change

`lib/bash_ast.py` loads the bash grammar from `~/.local/share/tree-sitter/lib` and `/usr/lib/tree_sitter`. The CLI parse path returns an error tree for a syntax error, where it returned None. `gates/calibration_guard.py` warns at SessionStart when no bash grammar is installed. New `install/tree-sitter-bash` installs the grammar (wired into `setup`, `install/deps` and the script-tests workflow). `tests/parallel_tests.py` accepts test paths.

## Evidence

judgment: Phase 0 of the shell-parsers plan.

## Result

The named test covers the error tree on the CLI path.

## Watch

-

## Back-out

Revert this commit.
