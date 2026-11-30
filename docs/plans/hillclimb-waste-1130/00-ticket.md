# Transcript pages read a tool-results path in quoted code as a stored file and print the result twice; Hillclimb pages leave out the system prompt and tool schema rows; Hillclimb list dies on memory for an orchestrating session and prints a line for each lane transcript with no row; A script counts the mechanical waste in a hillclimb run and readers judge the rest

Source: origin/bench-base:queue/transcript-pages-read-a-tool-results-path-in.md
Source: origin/bench-base:queue/hillclimb-pages-leave-out-the-system-prompt-and.md
Source: origin/bench-base:queue/hillclimb-list-dies-on-memory-for-an-orchestrating.md
Source: origin/bench-base:queue/a-script-counts-the-mechanical-waste-in-a.md

## Transcript pages read a tool-results path in quoted code as a stored file and print the result twice
## Context
`stored_names` matches `tool-results/...` anywhere in a result that holds the text `<persisted-output>`. When the result
is source code, a plan or a page that mentions the mark, the match is a regex fragment, the file is missing, and
`_tool_use_result` then prints the whole toolUseResult JSON again (about 10,000 to 12,000 characters each time).
Seen in two transcripts: agent-a2de9eb64bce90afb #42-#43 2026-11-30T13:01:56Z, "[stored result *`. is not in the
tool-results folders of this session]"; agent-a9901626b44c6ac4f #58 2026-11-30T13:13:31Z, "[stored result ([^\s\ is not
in the tool-results folders of this session]". A reader reads a false line about lost output.

Price: 2026-11-30T13:01:56Z..2026-11-30T13:01:57Z · 2 calls · 0 min · 144,661 tokens · claude-opus-5-5 82,221 fresh / 59,928 cache read / 2,512 output
Lets the toolkit delete: nothing.

## Hillclimb pages leave out the system prompt and tool schema rows
## Context
Run 2969aa165e38 (hillclimb-reads lane 96962f04, 2026-11-30T13:13:58Z #6508): one `prompt_snapshot` row of about 88,000
characters filled pages 25 to 28. `deferred_tools_record` (#6505), `api-request-shape` and `api-request-blob` rows repeat
the same text again (agent-a2de9eb64bce90afb #12-#14, agent-a92993bb76303854e #21-#25). Group `shared1` (9 reader calls,
40,662 tokens) held only tool descriptions. Readers of groups t2, t3 and s1 spent 95,000 to 98,000 tokens each and found
nothing. A row of these kinds holds no model action; the skill and CLAUDE.md text the model loaded stays, in full.

Price: 2026-11-30T13:13:58Z..2026-11-30T13:13:59Z · 2 calls · 0 min · 193,171 tokens · claude-opus-5-5 93,488 fresh / 93,267 cache read / 6,416 output
Lets the toolkit delete: nothing.

## Hillclimb list dies on memory for an orchestrating session and prints a line for each lane transcript with no row
## Context
2026-11-30, orchestrating session 74021271 (own transcript 123 MB, lanes included about 2.2 GB of rows):
`hillclimb_reads.py list` with no window was killed, exit 137, at the 6 GB script cap (python3 anon-rss 6.27 GB). It
renders every transcript in memory at once. With `--since 13:00Z` it ran 39 s and printed over 3,000 `no row in the
window` lines (1.1 MB, 7,148 lines of output), and that stored output becomes pages of the next run.

Not from the hillclimb bar, which skips fleet-only moments: the user asked that hillclimb read the lane sessions in this
repo, and the run cannot. A one-session work run does not hit it.
Same day, session a0b58526 (three weeks, many lanes): `list` was killed at the cap too, printed 15,092 lines (2.5 MB)
for 2 transcripts with rows, and `check` with `--since` set did not finish in 115 s. About three lines per subagent name
files that are not transcripts (meta, forked-skill, marker), on every run of any size. `collect_run_files` uses `--since`
only to skip worker sessions, and `render_entry` reads each file whole: a file last written before `--since` holds no
row of the window, so `list` and `check` need not open it.
Price: 2026-11-30T13:37:38Z..2026-11-30T13:45:41Z · 6 calls · 8 min · 799,302 tokens · claude-opus-5-5 135,920 fresh / 661,162 cache read / 2,220 output

Lets the toolkit delete: the per-transcript line for an item with no row.

## A script counts the mechanical waste in a hillclimb run and readers judge the rest
## Context
The user asked for this on 2026-11-30, after run 2969aa165e38: 28 Sonnet readers, 2.4M fresh and 15.9M cache-read tokens
for 27 minutes of work. The readers returned many moments that the call log alone shows: one command run three times
with the same result, `free -m` six times, `verify-prep --help` refused, a result of 88,000 characters, whole files
opened again after a compaction, one report delivered three times. A model finds these at random and prices them poorly.

Lets the toolkit delete: the reader-brief waste lines that the script covers.

## Done when
- A tool result that only quotes the mark prints no `[stored result ...]` line and no second copy of its text.
- A result the harness really stored still prints its stored file, and says so when that file is gone.
- `hillclimb_reads.py list` on a window that holds a `prompt_snapshot`, `deferred_tools_record`, `api-request-shape` or `api-request-blob` row prints no page text from it, and `list` counts its bytes as left out.
- Rows that carry the session's own messages, tool calls, tool results, skill bodies and CLAUDE.md text still print whole.
- The page count of a fixed window drops, with the before and after counts in the change note.
- `list` with no argument on that session ends with exit 0 under the 6 GB cap, or stops with a line that names the size and the `--since` to use.
- `list` prints one count line for the items with no row in the window.
- `list` prints one count line for the files that are not transcripts.
- `list --since` and `check` open no transcript last written before the window, and name the same pages and groups.
- A command takes a hillclimb run and prints each mechanical moment of its transcripts with file, rows, times and its own cost: identical call with identical result, refused or failed call and its retry, poll, oversized result, file read again after a compaction, report delivered more than once. A result that changed is no repeat.
- A moment the harness causes is marked as such, apart from the rest.
- On the transcripts of run 2969aa165e38's window it prints the examples in the Context, or the lane names why one is not mechanical.
- The skill runs it before the readers and takes its lines as moments. The reader brief keeps every waste kind that needs judgment, all defects and the reading of every page. The main session still decides whether a repeat was needed.
- Reader tokens on one fixed window, before and after, are in the change note.

## Comments

none
