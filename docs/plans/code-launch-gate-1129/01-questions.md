# Research Questions

1. How are agent and fork identities represented and recorded (agent type names, parent/child links in transcript meta, session registry rows)? Where are the constants and readers defined, and how does a process or transcript show as live versus ended?
2. What state is written when a code run starts, runs and ends (run folders, start records, hand-back store rows, stop files)? Where are those files and rows written, keyed by what, and read by whom?
3. How does a plan get identified from a Skill launch (slug, plan path, arguments), and how does plan text get located and read through `lib/plan_format.py`?
4. How does the hook layer see a Skill tool call for the code skill, both fresh and resume forms? Which gate scripts match on the Skill tool, what do they read from the event, and how are they registered in `settings.json`?
5. How do existing gates produce a deny, including message text, fail-open versus fail-closed choice, and the import guard?
6. How does SendMessage reach a running agent, and how are an agent's ids found from its parent session (for example `children_named_by_meta`)?
7. How does the code fork's lifecycle end (close pass, stop file, hand-back, transcript end), and how do existing readers decide that a fork is finished?
8. How do other scripts decide that a process or session is alive (`pid_is_alive`, `live_session_rows`, `dirty_writers`, shared clone checks), and how do their tests fake a live one?
9. What do tests for existing gates look like under `tests/scripts/`? Which helpers in `toolkit_paths.py` and elsewhere build fake hook events, fake sessions, fake transcripts and fixture events, and how do they run through `tests/parallel_tests.py`?
10. Where do the code skill and its launch steps (fresh and resume) live under `claude/.claude/skills/`, and what do they say about launching a fork for a plan?

## Exploration Map

- `claude/.claude/scripts/gates/` — existing hook gates and their deny output
- `claude/.claude/scripts/lib/` — shared modules for sessions, agents, transcripts, plans and liveness
- `claude/.claude/scripts/review/handback_store.py` — run and hand-back rows
- `claude/.claude/scripts/code/` — plan and code-run helpers
- `claude/.claude/skills/code/` — the code skill and its launch steps
- `claude/.claude/settings.json` — hook registration
- `tests/scripts/` — gate tests and fixtures
- `docs/toolkit-script-rules.md` — script rules
