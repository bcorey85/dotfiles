---
type: "Change"
change_type: "fixed"
title: "Bash PreToolUse hook quotes unquoted grep glob flags for zsh"
description: "inline_interpreter_hint.py now rewrites unquoted grep/egrep/fgrep --include, --exclude, and --exclude-dir glob flags with single quotes through updatedInput (no extra hook process). Before, zsh aborted those calls with 'no matches found: --include=*...'."
generated: {"by": "antigravity/gemini-4", "at": "2026-12-06T22:54:37-06:00"}
seq: 41
kind: "fix"
components: ["script/inline-interpreter-hint"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_inline_interpreter_hint.py::InlineInterpreterHintTest.test_unquoted_grep_glob_flags_are_rewritten_quoted_and_already_quoted_pass_through"
---

## Change

Folded `quote_grep_globs` and `emit_grep_glob_rewrite` into the existing `gates/inline_interpreter_hint.py` Bash PreToolUse hook (no new hook process or `settings.json` change). When an unquoted `grep`/`egrep`/`fgrep` command carries an unquoted `--include`, `--exclude`, or `--exclude-dir` glob value (without brace expansion or heredocs), the hook rewrites the value in single quotes via `updatedInput` with no `permissionDecision`.

## Evidence

Six sightings of `(eval):1: no matches found: --include=*` in coder/code-fork subagents (agent-evals #126).

## Result

`grep -rn x --include=*.py .` is rewritten to `grep -rn x --include='*.py' .` before zsh executes it, while already-quoted flags and quoted strings pass through untouched.

## Watch

None: proved by test.

## Back-out

Remove `quote_grep_globs`, `emit_grep_glob_rewrite`, and the branch in `main()` in `gates/inline_interpreter_hint.py`.
