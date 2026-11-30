# Acceptance Criteria — hillclimb-waste-1130

> Written before implementation. The closing Verify phase reconciles these
> against the test suite.

- **AC1** — A tool result that only quotes the mark prints no `[stored result ...]` line and no second copy of its text.
- **AC2** — A result the harness really stored still prints its stored file, and says so when that file is gone.
- **AC3** — `hillclimb_reads.py list` on a window that holds a `prompt_snapshot`, `deferred_tools_record`, `api-request-shape` or `api-request-blob` row prints no page text from it, and `list` counts its bytes as left out.
- **AC4** — Rows that carry the session's own messages, tool calls, tool results, skill bodies and CLAUDE.md text still print whole.
- **AC7** — `list` prints one count line for the items with no row in the window.
- **AC8** — `list` prints one count line for the files that are not transcripts.
- **AC9** — `list --since` and `check` open no transcript last written before the window, and name the same pages and groups.
- **AC10** — A command takes a hillclimb run and prints each mechanical moment of its transcripts with file, rows, times and its own cost: identical call with identical result, refused or failed call and its retry, poll, oversized result, file read again after a compaction, report delivered more than once. A result that changed is no repeat.
- **AC11** — A moment the harness causes is marked as such, apart from the rest.
- **AC13** — The skill runs it before the readers and takes its lines as moments. The reader brief keeps every waste kind that needs judgment, all defects and the reading of every page. The main session still decides whether a repeat was needed.
- **AC16** — A transcript that is missing stays listed as gone in `list` and `check`, and is not hidden by the no-row count line.
- **AC19** — A subagent transcript written in the window under a lane that is old is still part of the run, and a lane whose branch name is found only late in its file is still linked to its run.
- **AC20** — Each time the lane search stops short (old fork parent not read whole, branch search stopped at 4 MiB), `list` prints a note naming the session.

## Manual only

- **AC5** — The page count of a fixed window drops, with the before and after counts in the change note.
  Needs the real transcripts of run 2969aa165e38 and a checkout of the base; no automated test holds them.
- **AC6** — `list` with no argument on that session ends with exit 0 under the 6 GB cap, or stops with a line that names the size and the `--since` to use.
  Needs the real 2.2 GB session under a memory cap; a fixture cannot reproduce its size.
- **AC12** — On the transcripts of run 2969aa165e38's window it prints the examples in the Context, or the lane names why one is not mechanical.
  Needs the real transcripts, which no test may open.
- **AC14** — Reader tokens on one fixed window, before and after, are in the change note.
  Needs a real reader run and its token counts.
- **AC17** — The waste command, given an unknown run or a run with an unreadable transcript, names it on stderr, exits 1, and still prints the moments of the transcripts it could read.
  Shown by a command in the verify pass; agent-evals-c3 dropped the test, 2026-11-30.
- **AC18** — The waste command says how many transcript lines it could not parse, whenever any were skipped, so a reader knows the moments are not complete.
  Shown by a command in the verify pass; the criteria owner ruled that an added criterion is no reason for a test.
