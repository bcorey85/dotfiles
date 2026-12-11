---
type: "Change"
change_type: "fixed"
title: "Coder gate refuses a coder's shell write into the repo"
description: "coder_gate.py bash-hook refuses a coder's redirect, heredoc or tee that writes a file inside the work tree, and points it to Write or Edit."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T12:02:42-06:00"}
seq: 15
kind: "fix"
components: ["script/coder-gate"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_coder_gate.py::CommandCheckScopeTests.test_the_bash_hook_refuses_a_coders_shell_write_into_a_repo_file_and_not_the_main_sessions"
queue: "coder-writes-files-via-heredoc-after-a-hook-block"
---

## Change

`coder_gate.py bash-hook`, the PreToolUse Bash hook that already refuses a coder's whole-package check, now also refuses a coder's Bash command that writes a file inside its git work tree through an output redirect (`>`, `>>`, `&>`, a heredoc's `> file`) or a `tee` file argument. The reason names the paths and points to Write or Edit, and to the scratchpad for scratch files. Each refusal logs a `shell-write-deny` row to the coder gate log. Targets are read with tree-sitter (`bash_ast.ast_file_writes`, with scoped `cd` tracking) and judged in `lib/repo_file_writes.py`: paths under the git directory, outside the work tree, or behind an expansion other than `~` and `$HOME` pass. Only agent type `coder` is judged; the main session and every other agent pass untouched. No new hook process. A crash fails closed: it exits 2 and blocks the call. A missing bash parser passes: with neither the `tree_sitter_bash` wheel nor the CLI and grammar, or when the CLI parse fails, no write is seen.

`tee` is matched by basename, and its file words come from one owner, `shell_command.tee_file_operands`, which `fork_review.writes_stop_file` and `shell_statements.reads_heredoc_as_data` now call too. A `tee` run by `xargs`, `parallel`, `watch` or `flock` counts; the launcher's flags are not parsed, so a `tee` word among its arguments reads as the command. `bash_ast` walks scoped `cd` once (`_walk_scoped`) for both placed commands and file writes.

Deletes: the two private copies of the tee file rule in `fork_review.py` and `shell_statements.py`, and the second scoped-`cd` walker.

## Evidence

Census of agent-ledger coder transcripts (dotfiles, agent-evals and bench sessions left out; work logs carry no per-call Bash text, so they cannot answer this): coder Bash calls that wrote a file inside the repo were 7 of 1671 before 2026-11-01 and 72 of 12222 after (source files, tests, plan docs and scratch edit scripts). No gate denied them: `fork_write_scope.py` judges Write calls of code-fork only, and the safety gate's write rules cover protected paths only.

## Result

Replay of all 79 logged writes through `coder_gate.py bash-hook` in a fresh git repo: 79 denied for agent type coder, 79 passed for the main session. Hook median for a coder call 61 ms against 57 ms before.

## Watch

`shell-write-deny` rows per week in `coder-gate.jsonl`.

## Back-out

Revert the commit; the hook entry in settings.json is unchanged.
