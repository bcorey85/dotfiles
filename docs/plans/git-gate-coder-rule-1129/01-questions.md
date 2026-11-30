# Research Questions

1. How is the shell command text of a hook event parsed into git calls, and which modules own git subcommand option facts (`checkout`, `switch`, `restore` option values, pathspecs)?
2. Where is the text constant `CODER_INDEX_DENIED` defined, where is it emitted, and what does its full wording say about each way out?
3. How does the gate decide that a caller is a coder as opposed to the main session, and which agent type names or session facts does it read?
4. Which git calls does the gate currently classify as index writes or as destructive, and how are `git restore`, `git restore --worktree`, `git restore --staged`, `git checkout -- <paths>` and `git checkout <paths>` each classified for a coder and for the main session?
5. Which existing modules report the uncommitted change of a repo and its paths, and does the gate read any of them?
6. How does the gate resolve the folder a git call runs in (`-C`, `cd`, worktrees) and the paths it names, including pathspec forms such as `.`, directories and globs?
7. What deny output shape (JSON `permissionDecision` or exit code) do the gates produce, and how do the omp bridge and `settings.json` consume it?
8. What other files, skills, agents, docs or opencode copies quote the text of `CODER_INDEX_DENIED` or tell a coder to run `git restore` or `git checkout --`?
9. What test files cover the git gate and coder deny rules, how do they build fixtures of hook events, repos and dirty files, and how do they invoke the script?
10. How do the gates handle failure to read repo state (fail-open or fail-closed), and how is that stated in the code?

## Exploration Map

- `claude/.claude/scripts/gates/` — hook gates and their deny texts
- `claude/.claude/scripts/lib/git_destructive_calls.py` — git calls that destroy work
- `claude/.claude/scripts/lib/git_subcommand_options.py` — checkout, switch and restore option facts
- `claude/.claude/scripts/lib/git_commit_calls.py` — git call and folder resolution
- `claude/.claude/scripts/lib/uncommitted_change.py` — uncommitted change reading
- `claude/.claude/scripts/lib/shell_command.py` — command parsing
- `claude/.claude/scripts/lib/agent_names.py` — agent type names
- `claude/.claude/settings.json` — hook wiring
- `omp/.omp/agent/hooks/pre/` — bridge to the gate scripts
- `opencode/.config/opencode/agents/` — ported copies that may quote the text
- `tests/scripts/` — gate tests and fixtures
