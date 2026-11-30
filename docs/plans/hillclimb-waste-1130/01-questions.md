# Research Questions

1. How does the transcript page module render a transcript entry into text pages? Trace the path from a transcript row to a printed page, including how a tool result and its `toolUseResult` field are turned into text.
2. How are stored tool-result files found and named for a result? Where does the code match `tool-results/` paths, what text triggers the match, and what is printed when the named file is missing from the session's tool-results folders?
3. What row types and keys appear in session and subagent transcripts (messages, tool calls, tool results, skill bodies, CLAUDE.md text, `prompt_snapshot`, `deferred_tools_record`, `api-request-shape`, `api-request-blob`, meta, forked-skill, marker files)? Where is each kind written or defined, and which readers consume it?
4. How does `tools/hillclimb_reads.py` implement `list` and `check`? Trace the data flow from the command arguments through `collect_run_files` and `render_entry` to the printed lines, including how `--since` and the window are applied, and how page and group ranges are chosen.
5. What does `list` print for items that have no row in the window and for files that are not transcripts? How is that output stored and read by later runs, and what shared modules (`lib/page_groups.py`, `lib/read_run_store.py`, `lib/run_transcripts.py`, `lib/lane_sessions.py`, `lib/transcript_pages.py`) own each part?
6. How much memory do the render and collect steps hold at once, and what memory cap applies to a script run (`agent-script-cap.zsh`, `lib/memory_cap_scope.py`)?
7. How do the hillclimb skill and its reader brief describe the waste kinds readers look for, the call-log information available per transcript, and the order of steps (what runs before the readers)? Where are these texts and their consumers?
8. What existing code in `lib/run_transcripts.py`, `lib/loop_transcript.py`, `lib/script_utils.py`, `tools/` and `telemetry/` classifies or compares tool calls and results in a transcript? How do these read tool-use ids, results and timestamps, and how is token cost per row or call computed?
9. How do existing tools attribute transcript rows to the harness or the model, and what cost or location fields do they report?
10. What tests exist for `hillclimb_reads.py`, the transcript page module, and the page group and run-store modules? Where are their fixtures and how do they build transcripts, and what do the existing tests say about a result that quotes the stored-output mark?
11. How do toolkit scripts report errors and failures (check commands, exit codes, stop lines), and what do `docs/toolkit-script-rules.md` and `claude/.claude/scripts/CLAUDE.md` require of a command, its tests, and its callers?

## Exploration Map

- `claude/.claude/scripts/tools/` — hillclimb reads command and neighboring tools
- `claude/.claude/scripts/lib/` — transcript pages, page groups, run store, run transcripts, lane sessions, shared helpers
- `claude/.claude/skills/` — hillclimb skill, reader brief and any scripts under its folder
- `tests/scripts/` — test files and fixtures for the modules above
- `scripts/.local/lib/agent-script-cap.zsh` — memory cap of script runs
- `docs/` — toolkit script rules, glossary, and earlier plans on hillclimb reads
