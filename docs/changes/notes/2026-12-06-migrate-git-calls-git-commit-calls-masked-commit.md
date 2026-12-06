---
type: "Change"
change_type: "changed"
title: "Migrate git_calls, git_commit_calls, masked_commit_pipelines, and check_scope onto bash_ast and add tree-sitter-bash to CI"
description: "Add in-process tree-sitter-bash support to lib/bash_ast.py and GitHub CI, migrate git_calls, git_commit_calls, masked_commit_pipelines, and check_scope onto bash_ast, and delete GIT_CALL_TEXT and COMMITTING_CALL regex fallbacks."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-06T10:05:00-06:00"}
seq: 2
kind: "fix"
components: ["script/shell-command", "script/git-discipline-gate"]
evidence: ["tests"]
watches: []
test: "tests/scripts/test_bash_ast.py::BashAstBypassTest.test_commit_message_naming_bash_keeps_no_verify"
queue: "migrate-masked-commit-pipelines-and-check-scope"
---

## Change

- Added in-process `tree-sitter` + `tree-sitter-bash` support to `claude/.claude/scripts/lib/bash_ast.py` (falling back to CLI `tree-sitter` + `bash.so` with `pwd.getpwuid` home lookup for fake-`HOME` tests), decoded ANSI-C `$'...'` escapes, marked unreadable `cd` targets with `<unread>`, and added `has_substitution`, `has_error`, and `ast_simple_commands`.
- Installed `tree-sitter==0.27.0` and `tree-sitter-bash==0.25.1` in `.github/workflows/script-tests.yml`.
- Deleted `GIT_CALL_TEXT` and the legacy regex fallback in `claude/.claude/scripts/lib/git_calls.py`, handling `git rebase --exec`/`-x`, `docker`/`podman exec`/`run`, and code runners directly over `bash_ast`.
- Deleted the unused `COMMITTING_CALL` regex generator and its 5 helpers in `claude/.claude/scripts/lib/git_commit_calls.py`, and switched `is_sole_git_command` onto `bash_ast.has_substitution`.
- Migrated `claude/.claude/scripts/lib/masked_commit_pipelines.py` and `claude/.claude/scripts/lib/check_scope.py` onto `bash_ast` (with fallback only for zsh-only syntax / unclosed quotes, including `step_words` fallback in `check_scope._ast_step_words`), and added `bash_ast.py` + `tree_sitter_xml.py` to `CODER_GATE_LIB_MODULES` in `tests/scripts/toolkit_paths.py`.

## Evidence

`bash tests/lint.sh` and `python3 tests/duplicate_code.py` exit 0. All 561 tests across `test_bash_ast`, `test_git_calls`, `test_shell_command`, `test_masked_commit_pipelines`, `test_memory_cap_scope`, `test_git_discipline_gate`, and `test_coder_gate` pass.

## Result

`git_calls`, `git_commit_calls`, `masked_commit_pipelines`, and `check_scope` walk one `tree-sitter-bash` AST layer on both local machines and GitHub CI, and `GIT_CALL_TEXT` and `COMMITTING_CALL` are deleted.

## Watch

-

## Back-out

Revert the branch commit; `lib/shell_*.py` modules remain intact for other gates.
