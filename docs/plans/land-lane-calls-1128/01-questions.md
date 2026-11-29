# Research Questions

1. How does `lib/land_lane_calls.py` decide whether a shell command runs `land_lane.py`? Trace the flow from its entry function to its boolean result, including how it finds the command word.
2. How do `lib/shell_command_words.py` and `lib/shell_command.py` identify which word of a command is its name, and how do they treat wrapper commands? Where are the wrapper tables defined?
3. How do `lib/shell_quoting.py` and `lib/shell_statements.py` (`shell_code`) handle words inside quoted strings, heredocs and comments, and which callers rely on that?
4. Where is `runs_land_lane` called, and what does each caller (gates, hooks, `settings.json`) do with its result?
5. How is `tools/land_lane.py` invoked today (path forms, arguments, interpreter prefixes) in skills, agents, docs and scripts?
6. How do other gates that detect a named script or command behind wrappers (for example `lib/git_commit_calls.py`, `lib/check_scope.py`) find it?
7. What does `tests/scripts/test_git_discipline_gate.py` cover, how are its cases structured (fixtures, helpers, allow and deny assertions), and how does it reach the land-lane check?
8. What other tests exist for `land_lane_calls` and the shell word helpers, and where are the test files?
9. How do the gates report a deny (message text, exit code, JSON shape), and is each gate fail-open or fail-closed?

## Exploration Map

- `claude/.claude/scripts/lib/land_lane_calls.py` — the call detector for the land-lane script
- `claude/.claude/scripts/lib/shell_command_words.py` — command-name word resolution
- `claude/.claude/scripts/lib/shell_command.py` — shell command parsing helpers
- `claude/.claude/scripts/lib/shell_quoting.py` — quote positions
- `claude/.claude/scripts/lib/shell_statements.py` — code text extraction from commands
- `claude/.claude/scripts/tools/land_lane.py` — the script being detected
- `claude/.claude/scripts/gates/` — hook gates that call the detector
- `claude/.claude/settings.json` — hook wiring
- `tests/scripts/test_git_discipline_gate.py` — gate tests
- `tests/scripts/` — other related tests
