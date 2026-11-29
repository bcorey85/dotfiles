# Research Questions

1. How does `lib/unread_overwrite.py` decide that a session has not read a file since it last changed? Trace the data flow from its entry point to its verdict, including how the last write and the last read are located.
2. How is a session transcript located and read for a given hook payload, and which record shapes (Read, Write, Edit tool uses and their results) does the unread-overwrite logic recognise? Where are those shapes defined?
3. How is a transcript timestamp turned into epoch seconds, and how are the file's modification time and transcript times compared in the unread-overwrite check?
4. How does the Write gate load and call the unread-overwrite check, and in what order does it run relative to the other Write checks for a code-fork Write inside a run folder?
5. How is a code-fork session identified in a hook payload (agent type, transcript path, agent id), and how does the transcript of a fork differ from the main session's transcript?
6. What do the fork-write-scope rules allow a code fork to write, and which files in a run folder (for example `fix-findings.md`) do they cover?
7. How do the deny messages of the unread-overwrite check get built, and what paths does the check exempt or treat specially?
8. What test files exist for the unread-overwrite check and the Write gate, what fixtures or helpers do they use to build transcripts and hook payloads, and where are they?
9. How does the review loop's resume fork produce and rewrite files in its run folder, and which tools does that fork have available?

## Exploration Map

- `claude/.claude/scripts/lib/unread_overwrite.py` — the unread-overwrite check
- `claude/.claude/scripts/lib/transcript_time.py` — transcript timestamp conversion
- `claude/.claude/scripts/lib/session_registry.py` — session transcript lookup
- `claude/.claude/scripts/gates/` — Write gate and fork-write-scope
- `claude/.claude/scripts/lib/agent_names.py` — agent type names the gates key on
- `claude/.claude/scripts/review/` — review loop and run-folder files
- `tests/scripts/` — tests and fixtures for these gates
