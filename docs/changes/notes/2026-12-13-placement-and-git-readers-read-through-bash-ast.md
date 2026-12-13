---
type: "Change"
change_type: "changed"
title: "Placement and git readers read through bash_ast; delete shell_pipelines, shell_command_words, shell_expansion"
description: "Switch directory_emptying_deletes, bash_opened_paths, docker_run_names, git_calls, git_commit_calls, git_alias_commits, land_lane_calls, git_destructive_calls and masked_commit_pipelines to bash_ast.read_command and placed_statements; delete shell_pipelines, shell_command_words and shell_expansion."
generated: {"by": "antigravity/gemini-3", "at": "2026-12-13T11:21:36-06:00"}
seq: 4
origin: "work-count"
kind: "fix"
components: ["script/shell-parsers", "script/git-discipline-gate"]
evidence: ["tests", "bench"]
watches: []
test: ""
queue: "136"
---

## Change

Switched `directory_emptying_deletes`, `bash_opened_paths`, `docker_run_names`, `git_calls`, `git_commit_calls`, `git_alias_commits`, `land_lane_calls`, `git_destructive_calls` and `masked_commit_pipelines` to read through `bash_ast.read_command` and `launched_command.placed_statements`, removed `bash_ast.ast_placed_commands` / `PlacedCommand`, fixed `bash_ast` redirect target deduplication and list-redirect gap/target walking, updated `claude/.claude/scripts/CLAUDE.md` module ownership lines, and deleted `shell_pipelines.py`, `shell_command_words.py`, `shell_expansion.py` and their tests.

## Evidence

17 Phase 5 test files (489 tests) pass, `tests/lint.sh` passes, `gate_replay.py --ref origin/master` reports 0 diffs across all 78 corpus calls, and the 70,635-command `bash_ast_bench.py` run surfaced and verified fixes for redirect target duplication, list-redirect heredoc `-` gap words, list-redirect substitution targets, and `cd -` placement.

## Result

Placement and git readers share the single `bash_ast.read_command` parse with zero `shell_pipelines`, `shell_command_words`, or `shell_expansion` imports left in the repo.

## Watch

-

## Back-out

Revert the Phase 5 commit to restore the three deleted `shell_*` modules and previous reader implementations.
