# Research Questions

1. How does `moment_price.py` work? Trace the data flow from its command-line arguments through transcript reading to the printed output line.
2. How does the script parse and validate its time-range arguments, and what happens on a missing, malformed or reversed value?
3. How does the script select which transcript records fall inside a range, and how are subagent transcripts attributed to a range?
4. How are token counts computed and formatted for the printed line, and what shared helpers does it import from `lib/`?
5. What does the script print and exit with on success and on each failure path, and which callers read that output?
6. How does the hillclimb skill describe the price step?
7. How do the scripts in `claude/.claude/scripts/tools/` declare and parse their command-line options?
8. What test patterns exist in `tests/scripts/test_moment_price.py`? How are fixtures, transcripts and script paths set up?
9. How do the changelog and notes files under `docs/changes/` record changes to this script?
10. Is there an opencode port or other copy of the hillclimb skill or the price script that mirrors these files?

## Exploration Map

- `claude/.claude/scripts/tools/moment_price.py` — the price script
- `claude/.claude/scripts/lib/` — shared modules the script imports
- `claude/.claude/skills/hillclimb/SKILL.md` — skill text that invokes the script
- `tests/scripts/test_moment_price.py` — existing tests and fixtures
- `tests/scripts/toolkit_paths.py` — test path helper
- `docs/changes/` — changelog, what-worked and notes entries
- `opencode/.config/opencode/` — ported copies of agents and skills
