# Research Questions

1. How does `lib/shell_command.py` split a Bash command into statements and pipeline stages? Which functions expose the operators (`&&`, `||`, `;`, `|`, `|&`) and the stages of a pipeline, and what do they return?
2. How do `lib/shell_steps.py` and `lib/shell_command_words.py` decide whether a step runs after another step and which word is a command's name? What do `runs_only_after_success` and `step_surely_ran` read?
3. How do `lib/git_commit_calls.py` and `lib/git_alias_commits.py` decide that a call makes a commit (`git_call_commits`, `git_commit_dirs`)? Which callers use them?
4. Which gate script under `claude/.claude/scripts/gates/` (or at the top of `scripts/`) enforces git discipline, and how does it read a Bash hook event, pick its checks and build its deny output? Where is it registered in `settings.json`?
5. How does the toolkit detect `set -o pipefail`, `set -eo pipefail` or `shopt`-style settings in a command or shell, if it does at all? Which existing gates read such state?
6. How do existing gates word their deny text when they name an approved form of a command? Where are those texts defined, and does a shared helper build them?
7. How do other gates treat a check command followed by a chained step (`is_check`, `command_check_scope`, `runs_tests` in `lib/check_scope.py`) and how do they handle a pipeline whose last stage is `tail` or `head`?
8. What fail-open or fail-closed choice does the git-discipline gate make when it cannot parse a command, and how is that recorded in comments and tests?
9. What test files under `tests/scripts/` cover the git-discipline gate and the shell parsing libraries? How do they build hook events, call the gate, and assert on allow and deny results, and which fixtures exist for captured events?
10. How do `tests/scripts/toolkit_paths.py` and the env-var path convention locate a script under test, and how are the lint and complexity gates applied to gate scripts?
11. Which other callers (skills, agents, hooks, `settings.json`, docs) mention the git-discipline gate or its deny messages?

## Exploration Map

- `claude/.claude/scripts/gates/` — hook gates, including the git-discipline gate
- `claude/.claude/scripts/lib/shell_command.py`, `shell_steps.py`, `shell_command_words.py`, `shell_statements.py`, `shell_quoting.py` — shell parsing owners
- `claude/.claude/scripts/lib/git_commit_calls.py`, `git_alias_commits.py`, `check_scope.py` — commit and check detection
- `claude/.claude/settings.json` — hook registration
- `tests/scripts/` — gate and shell-parser tests, `toolkit_paths.py`
- `claude/.claude/scripts/CLAUDE.md`, `docs/toolkit-script-rules.md` — script ownership and test rules
