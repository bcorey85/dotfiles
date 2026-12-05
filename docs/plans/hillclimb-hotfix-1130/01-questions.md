# Research Questions

1. How does `lib/read_run_store.py` store run state, and what row kinds (print, `lost`, others) does it write and read? Where does a run's folder live and how is it named?
2. How do `lib/transcript_pages.py` and `lib/page_groups.py` split a transcript into pages and groups, and what size limits, headers and footers apply to a printed page?
3. How does `cmd_next` in `tools/hillclimb_reads.py` print a page, decide a page counts as read, handle a reprint that needs a quote, and choose its return status and exit code?
4. How does the quote supplied for a page get validated in `tools/hillclimb_reads.py`, and which part of the page text is compared against it?
5. What verbs does `tools/hillclimb_reads.py` expose, and what does its `check` verb verify and print on success and on failure? Trace its exit codes.
6. How does `tools/hillclimb_waste.py` over `lib/transcript_waste.py` list each kind of waste moment, and what does it print per kind?
7. How does `claude/.claude/skills/hillclimb/SKILL.md` describe the reader brief, the waste kinds, the `## Find the moments` section, the report format, the `## Read the environment` section and the queue item template? Where is any text stated in more than one place?
8. How does the skill locate and count the steering files (CLAUDE.md files, rules, skills) a run loaded, and which existing helpers list loaded files or count lines?
9. What does `lib/run_transcripts.py` and `lib/lane_sessions.py` expose about a run's transcripts, workers and sessions, and how do other tools read a session's tool results, including stored-output results via `lib/stored_result.py`?
10. What test patterns exist for these tools and the skill text in `tests/scripts/` (hillclimb reads, waste and skill-text tests), and how do they build fixtures and read the script path?
11. What does `~/agent-evals/CLAUDE.md` say about queue items and their "Done when" lines, and how do other skills phrase a queue item template?
12. What toolkit rules in `docs/toolkit-script-rules.md` and `claude/.claude/scripts/CLAUDE.md` bind edits to these scripts and the skill, including the ported copies and propagation checks?

## Exploration Map

- `claude/.claude/scripts/tools/hillclimb_reads.py` — page printing, read marks, check verb
- `claude/.claude/scripts/tools/hillclimb_waste.py` — waste moment listing
- `claude/.claude/scripts/lib/read_run_store.py` — run state rows
- `claude/.claude/scripts/lib/transcript_pages.py` — page text, escape and hash
- `claude/.claude/scripts/lib/page_groups.py` — page group ranges
- `claude/.claude/scripts/lib/transcript_waste.py` — waste kinds
- `claude/.claude/scripts/lib/stored_result.py` — stored tool result detection
- `claude/.claude/scripts/lib/run_transcripts.py` — run transcripts and workers
- `claude/.claude/skills/hillclimb/SKILL.md` — skill text
- `tests/scripts/` — hillclimb test files
- `~/agent-evals/CLAUDE.md` — queue item conventions
