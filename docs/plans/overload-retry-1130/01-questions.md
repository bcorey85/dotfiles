# Research Questions

1. How does `lib/script_utils.py` detect that a transcript stops on an API error (`last_api_error`, `ends_on_api_error`), and which error kinds and HTTP status codes does it recognize?
2. How does `lib/api_error_stop.py` classify an error's kind and compute its resume time (`error_reason`, `resume_epoch`), and what does it do for overload, 5xx and usage-limit errors?
3. How does `scripts/.local/bin/herdr-wake-limited` find a stuck pane, send a resume prompt, and record state (once per error uuid, three in a row per session id)?
4. How is a code fork's completion notice produced and delivered to the parent session, and what fields or text does it carry (including any error text)?
5. What do the code-fork agent definitions, the `/code` skill and the review-loop agent say about a fork or coder that ends on an API error, and what do they tell the session to do next?
6. What existing mechanisms do skills, agents or scripts use to schedule a wake-up or wait (timers, Monitor until-loops, scheduled wakeups), and how do they get invoked?
7. Which hooks (Stop, SubagentStop, task-notification or similar) in `claude/.claude/settings.json` and `claude/.claude/scripts/gates/` read a fork's completion event, and what fields does each read? Where are captured event fixtures kept?
8. How do existing scripts and skills report a blocker or stop (`stop.md`, `review-stop.md`, hand-back rows), and what condition leads each one to be written?
9. What test patterns exist for scripts that read transcripts, API errors or hook events? Where are the test files under `tests/scripts/` and their fixtures, and how do tests build a transcript ending on an error?

## Exploration Map

- `claude/.claude/scripts/lib/script_utils.py` — API error detection in transcripts
- `claude/.claude/scripts/lib/api_error_stop.py` — error kind and resume time
- `scripts/.local/bin/herdr-wake-limited` — existing pane-level resume logic
- `claude/.claude/skills/` and `claude/.claude/agents/` — code fork, coder and review-loop instructions
- `claude/.claude/scripts/gates/` and `claude/.claude/settings.json` — hooks reading completion events
- `claude/.claude/scripts/review/handback_store.py` and `lib/stop_file_names.py` — blocker and stop reporting
- `tests/scripts/` — test patterns and fixtures
