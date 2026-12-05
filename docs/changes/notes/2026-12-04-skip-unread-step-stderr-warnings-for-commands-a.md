---
type: "Change"
change_type: "fixed"
title: "Skip unread-step stderr warnings for commands a caller does not act on"
description: "shell_steps.placed_commands warns on stderr only when an unreadable step names a command the caller checks."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-04T20:05:08-06:00"}
seq: 9
kind: "fix"
components: ["script/shell-steps"]
evidence: ["work-log"]
watches: []
test: ""
---

## Change

Added `warn_commands` to `shell_steps.placed_commands` so callers using `skip_unread=True` limit stderr unread-step warnings to steps that name one of the commands they inspect. Passed `warn_commands=(RM_COMMAND,)` from `directory_emptying_deletes.py` and `warn_commands=shell_command.CONTAINER_PROGRAMS` from `docker_run_names.py`.

## Evidence

work-log

## Result

Plain search commands with quoted pipes (such as `grep -n 'a\|b' file` or `rg -n '^\| ' QUEUE.md`) print zero `shell_steps: step not read` lines through `git_discipline_gate.py`. Unreadable steps naming `rm`, `docker`, or `podman` still print the warning once per call.

## Watch

-

## Back-out

Revert the commit on `claude/.claude/scripts/lib/shell_steps.py`, `directory_emptying_deletes.py`, `docker_run_names.py`, and `tests/scripts/test_directory_emptying_deletes.py`.
