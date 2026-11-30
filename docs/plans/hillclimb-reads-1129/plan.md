# A hillclimb run reads what its coders and reviewers did, uncut

A hillclimb run read only the top-level transcripts of its sessions, cut by a scratch script, so it found queue and
lane trouble and no defect in the work. One script now lists every transcript of a run, prints each in pages with no
text cut, records the script's own prints, and refuses a run with an unread transcript. Criteria owner: session
(queue item `hillclimb-reads-every-worker-and-subagent`).

## Scope

- In: `claude/.claude/scripts/tools/hillclimb_reads.py` (the verbs), `claude/.claude/scripts/lib/transcript_pages.py`
  (rows to text blocks, blocks to pages; pure, no state), `claude/.claude/scripts/lib/read_run_store.py` (the run's
  state files), `claude/.claude/scripts/lib/run_transcripts.py` (the transcripts and workers of a session),
  `claude/.claude/scripts/lib/lane_sessions.py` (the lane sessions a session started),
  `claude/.claude/scripts/lib/page_groups.py` (the page ranges of each group),
  `claude/.claude/scripts/lib/reader_compaction.py` (the prints a compacted reader lost), one test file for each
  under `tests/scripts/`, one owner line in `claude/.claude/scripts/CLAUDE.md`, one change file under `docs/changes/`. Phase 2 only: `claude/.claude/skills/hillclimb/SKILL.md`.
- Out: every other skill, agent and CLAUDE.md file, `settings.json`, hooks, existing lib modules, `bin/` of
  agent-evals, any package. Only the standard library and existing lib modules.

## Phase Status

- [x] Phase 1: the script (risk: low)
- [x] Phase 2: the skill text and live runs (risk: low)

## Phase 1: the script

Session facts: `session_registry` (`session_transcripts`, `projects_dir`). Time: `transcript_time`. State folder:
`script_utils.xdg_state_home()/hillclimb-reads/<run id>/`. Writes: `write_text_atomically` (`run.json`) and
`append_jsonl` (`reads.jsonl`). State holds ids, paths, sizes, offsets and hashes only, never transcript text.
Read the rows as bytes split on `\n`; a parse with `transcript_lines.parse_object`. Follow `moment_price.py` for the
StopError / UsageError pattern and for the subprocess test style. Nothing in the repo is written at run time, and
transcript text goes to stdout only (never to stderr, an exception message or a state file).

### Verbs

1. `list [<session id>...] [--since TS] [--until TS]` starts a run with a new random run id, or `list --run <id>`
   reprints a run and adds transcripts and rows that appeared since. It prints the run id, one line per transcript
   (session, file name, agent type or `top-level`, first and last row time, rendered characters, pages, group), the
   kinds left out with rows and bytes for the whole run, files in the session folders that are not transcripts (by
   name and bytes), and the groups with their page counts. A session id with no transcript is a stop. A `TS` with no
   offset is a stop. When the run holds the session `CLAUDE_CODE_SESSION_ID` and there is no `--until`, the time of
   the first `list` is recorded and printed as the `--until`, so the run never reads its own readers. A transcript
   with no row in the window is named and has no pages.
   Transcripts of a session: every `<projects>/*/<id>.jsonl`, every `*.jsonl` at any depth below each
   `<projects>/*/<id>/`, and its workers. Agent type: `agentType` of the `agent-<id>.meta.json` beside it; no or
   unreadable meta prints `unknown agent type`. Stored results: `<projects>/*/<id>/tool-results/*`.
   Workers are the review loop's headless sessions. The harness writes each child's parent in a `derived-from` row:
   `{"type":"derived-from","v":1,"sessionId":"<child>","sessions":[{"type":"claude_code_session","id":"<parent>",
   "via":"subprocess","started":"<child>"}]}`. A child whose `custom-title` row starts `child of ` is a worker; its
   agent type is `worker: <custom title's bracket> <agentSetting of its agent-setting row>`. Workers are found
   transitively, and a worker's own subagents are in the run. A subprocess child with no such title (a bench run) is
   not read: `list` and `check` print their number and bytes. Scan only the head of each file under
   `<projects>/*/*.jsonl` (rows before the first user or assistant row, at most 256 KB), and skip a file whose mtime
   is before `--since`.
   With no session id the run holds the session `CLAUDE_CODE_SESSION_ID` (unset is a stop) and its lane sessions, as
   `lib/lane_sessions.py` finds them from two sources, both optional: lane entries (`lane_entries.all_entries`) whose
   `orchestrator` is that session, and the branches of the `herdr-worktree` calls in that session's own transcript.
   Read a call through `lib/shell_command.py` (a step whose command word's basename is `herdr-worktree`; `--prompt`,
   `--prompt-file` and `--base` take a value, the other options take none, the one bare word is the branch; a `--help`
   call is none). A call with no readable branch (a `$` word) is a stop that names the row and says to give the
   session ids. A lane session of a branch is a top-level transcript that is no subprocess child, with an mtime after
   the call or the entry's start, whose first `gitBranch` is the branch; a session with a `derived-from` `fork` of
   the current session holds the parent's rows first, so any of its rows may hold the branch. A lane entry adds its
   `session_id` and its branch. A lane branch with no session is named. A lane's own lanes are not followed. A
   session with no lane reads no other session, and works with no lanes folder and no git. With ids given, only those
   sessions are read.
2. `next <run> <group> [--quote TEXT]` (`--quote -` reads stdin, less one final newline) prints the group's first
   unread page. While that group has a printed page with no accepted quote, `next` needs a quote for that page: with
   none, or one that is not on that page, it says so, prints that page again and exits 1. An accepted quote is
   recorded and the next page prints. After the last page it prints that the group is done and exits 0. A quote is at
   least 30 characters (or the whole page body when that is shorter), an exact substring of the page body (headers
   and footers added by the pager are not body).
3. `show <run> <transcript> <page>` and `show <run> <ref>` print one page, or one repeat that a pointer names, whole.
   A repeat longer than one page prints in pages of the same size: `show <run> <ref> <part>`. Each print is recorded
   like a page. `show <run> <ref>` never makes another page read. A `show` of a transcript page makes it pending for
   a quote like `next`; its quote goes in with `quote <run> <transcript> <page> --quote TEXT`.
4. `check <run>` renders every transcript again. First line: `read <X> of <Y> transcripts, <P> of <Q> pages, every
   read page quoted` with exit 0, or `INCOMPLETE: read <X> of <Y> transcripts, <P> of <Q> pages` with exit 1, then one line for each
   unread transcript: its name, agent type, the unread pages and why (not printed, no quote, changed since it was
   read). A transcript that is new since the run's list, or gone, is named and makes the run incomplete. A page
   is read when a recorded print AND a recorded quote hold the hash of the page body as it renders now, and the
   quote's offset, length and hash still match. So a page whose text changed after the read is unread.
5. No verb, flag or argument marks a page read. A print is recorded only after stdout was flushed with no error.
6. `--help` says: a printed and quoted page shows that the text reached a reader, not that it was understood.

### What prints

One text stream per transcript, deterministic. Each row starts with a header line `#<line number> <time> <kind>`;
a row with no timestamp takes the time of the row before it, and the window (`--since`, `--until`) follows that. Rows
outside the window are not in the stream; the `list` line and page one count them.

- user and assistant rows: the string content, or each block: text whole; thinking text whole, signature dropped;
  tool_use with name and each input value whole (a string as raw text, anything else as JSON); tool_result whole,
  string or list (text items raw, any other item as JSON); any other block as JSON. Base64 image data is the one
  exception that is measured, not printed: name its media type and bytes. Say meta, compact-summary and sidechain
  flags and the model in the header line when the row has them.
- `toolUseResult` of a row stays out only where the same row holds a tool_result with non-empty text that is no
  `<persisted-output>` preview, or the stored file it names prints whole. Otherwise print it whole as JSON.
- A stored file named by `persistedOutputPath` (or by the path in a `<persisted-output>` result) prints whole after
  its row. Look it up by file name in the tool-results folders of that session only; a missing one prints a line that
  names it, and then the toolUseResult prints. A stored file that no row of the run's transcripts names, in the window or out of it, is listed and printed as
  its own item, like a transcript with type `stored result`.
- attachment rows: `rendered` whole when present, else the attachment as JSON. When `rendered` is present the raw
  attachment stays out only for strings that `rendered` or an earlier printed row holds; a string of it found nowhere
  prints.
- system and queue-operation rows: every text field whole.
- transport rows (`api-request`, `api-request-blob`, `api-request-shape`, `data-flow-records`,
  `data-flow-incomplete`, `session-owner`, `atis-latch`, `last-prompt`, `mode`, `permission-mode`, `ai-title`,
  `custom-title`, `agent-name`, `agent-setting`, `cost-state`, `derived-from`, `file-history-snapshot`,
  `file-history-delta`, `tools-used`): for the three api-request kinds, `last-prompt`, the titles and the
  file-history kinds, each string of 60 characters or more that equals no text printed before it in this transcript
  prints whole, with the kind; a shorter string, an id, a hash, a digest and a signature count as left out. The other
  kinds count as left out.
- an unknown row kind prints whole as JSON. A line that is no JSON object prints raw, marked `malformed`. A last line
  with no newline prints the same way and is marked `unfinished`.
- a row whose bytes equal an earlier row of the same transcript prints as a pointer.
- A block of 400 characters or more whose text already printed in this transcript prints as a pointer: its first
  line, its size, its kind, its ref and the page that holds it. The ref is the hash prefix of the block; `show`
  finds the block by rendering the run again.
- A block of 400 characters or more that at least 5 transcripts of the run hold (5 is a named constant) prints once,
  in the group `shared`, as an item of its own, and as such a pointer in each transcript. The list of these blocks is
  frozen in `run.json` when the run starts, as hashes, so a later row never changes an earlier page.
- Control characters other than newline and tab, lone surrogates and undecodable bytes print escaped as `\xNN` or
  `\uNNNN`. A `\r` prints escaped. Nothing else changes.

### Pages and groups

- A page body is at most 24,000 characters and at most 27,000 UTF-8 bytes, cut after the last newline that fits, else
  at the limit. Joined page bodies equal the stream exactly. The whole print of a page, with header and footer, stays
  under 30,000 characters, which the harness keeps whole.
- A page header names run, transcript, agent type, page n of m and the row span. Page one also prints the kinds left
  out with rows and bytes for that transcript. A page footer names the call that gives the next page.
- A group is a list of page ranges: (item, first page, last page). A group holds at most 8 pages and at most 180,000
  rendered characters, whichever is reached first. A transcript longer than that is split into consecutive ranges, and
  a short range packs with the next ones of its kind. Kinds never mix: `shared`, top-level (`t1`, ...), subagent and
  stored items (`s1`, ...); `shared` splits too (`shared1`, ...). A group's ranges never change. A page past the last
  listed page of its transcript, or a new transcript, goes to a new group at the next `list --run`; until then `check`
  names it as unread with the reason that it is in no group. `lib/page_groups.py` builds the groups and is pure.
- Every print has a print id, random, in the page header and in the record in `reads.jsonl`, with the
  `CLAUDE_CODE_SESSION_ID` of the call (or none). `lib/reader_compaction.py` finds each print id in the tool_result
  rows of that session's transcripts (`session_registry`: the top-level file and its subagent files) and says whether a
  `compact_boundary` system row or an `isCompactSummary` row follows it in the same file. `check` appends one `lost`
  row for each such print to `reads.jsonl`; a lost print no longer makes its page read, so `check` names the page as
  unread (`its reader compacted after it`) and `next` prints it again to a fresh reader. A lost page is read again by
  a new print and quote only. When the session has transcripts and none holds the print id, the page is unread
  (`no transcript holds its print`). When the call had no session id, or the session has no transcript, the page
  counts as read and `check` prints one line with the number of pages whose reader was not looked up.

### Other changes

- Owner line in `claude/.claude/scripts/CLAUDE.md`: a transcript as uncut text pages is `lib/transcript_pages.py`;
  which pages of a hillclimb run a reader printed and quoted is `tools/hillclimb_reads.py`.
- Change file, kind `user-rule`, dated 2026-11-29, with a paraphrase of the rule and never a quote: a hillclimb run
  reads every transcript of its sessions, subagents included, whole, and takes no shortcut on cost. Made with
  `python3 ~/agent-evals/bin/build_changes.py new "<title>" --by claude-code/claude-opus-5-5 --root
  /home/brandon/dotfiles-hillclimb-reads/docs/changes`, then `python3 ~/agent-evals/bin/build_changes.py --root
  /home/brandon/dotfiles-hillclimb-reads/docs/changes`. Name each test as `file::test`. The Result says the live runs
  come with the skill text.

Size estimate: 900 lines of script in all, 950 lines of tests.

### Test cases

`tests/scripts/test_transcript_pages.py` (pure) and `tests/scripts/test_hillclimb_reads.py` (subprocess, with a temp
`CLAUDE_CONFIG_DIR` and `XDG_STATE_HOME`; every transcript synthetic):

- scope: no argument with no lane (an unrelated session and a bench child stay out, no lanes folder exists), no
  argument with two lanes (one from a lane entry, one from a herdr-worktree call whose entry is gone), a forked lane,
  a worker and a worker's subagent, a `$` branch, `CLAUDE_CODE_SESSION_ID` unset.
- list: a session with two subagents (one with no meta) and one with none; a session id under two project folders; a
  start time that leaves rows out; an unknown session; the current session with and without `--until`.
- A 100,000-character result comes back whole from the joined page bodies; the same with one line of 60,000
  characters and with 4-byte characters (both limits hold); CRLF and control characters.
- A repeat in one transcript: the pointer has first line, size, kind, ref and page; `show` prints it whole and is
  recorded. A block in five transcripts is in `shared` once and a pointer in each. A block in four prints in each.
- A harness copy with text nowhere else prints; one equal to a printed row does not, and is counted on page one and
  in list. The same pair for toolUseResult, for a persisted result with its stored file, and with that file missing.
- Thinking text prints and its signature does not. Unknown kind, malformed line, unfinished line, compaction rows,
  duplicate rows, image block.
- next: no quote, a quote not on the page, a short one, a header quote: exit 1 and the same page again; a good quote
  moves on; the group ends with done.
- check: fails with nothing read, with one page not quoted, with a transcript that grew after it was read (only its
  new part unread when the earlier page was full), with a new subagent transcript, with a rewritten page; passes
  after a walk over every group.
- Groups: the groups of a run cover every page of every transcript exactly once, also after a transcript grows and
  `list --run` adds groups; a 20-page transcript splits; the 8-page bound binds on short pages and the character bound
  on long pages.
- Compaction, on a fixture subagent transcript in the shape of real ones (a `system` row with subtype
  `compact_boundary` and `compactMetadata`, then a `user` row with `isCompactSummary`): a page printed before it is
  unread in `check`, `next` prints it again, and after a new print and quote `check` passes; a page printed after it
  stays read. One test for a print no transcript holds and one for a session with no transcript.
- A `next` whose stdout is closed records no print.
- State files hold none of the transcript text; the repo and the projects folder are unchanged after every verb.

#### Automated Verification

- [x] **Pages**: rows to text to pages - `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=8G -p MemorySwapMax=0 python3 tests/parallel_tests.py test_transcript_pages.py`
- [x] **Verbs**: list, next, show, quote, check - `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=8G -p MemorySwapMax=0 python3 tests/parallel_tests.py test_hillclimb_reads.py`
- [x] **Lint**: the changed files - `bash tests/lint.sh <changed .py files>`

## Phase 2: the skill text and live runs

Starts from the pushed hash of fix/hillclimb-bar that agent-evals-c3 sends; merge it in first. Edits only
`claude/.claude/skills/hillclimb/SKILL.md`. The lane's main session does this phase, not a coder.

1. The reading step: `list`, one reader subagent at a time or in parallel per group, `next` with one quote per page,
   `check` before the report. Cut the `mcp__ledger__session` instruction.
2. The reader brief asks first for waste (tokens, calls, time, repeat reads, rework rounds, steps that bought
   nothing), then for defects in the work. The report lists waste first, largest price first, then work defects, then
   the rest; its first line is the count line of `check`. An incomplete run queues nothing.
3. Live runs on two synthetic sessions, after agent-evals-c3 agrees to the cost; counts and tokens in the change file.

### Launch commands of the live runs

Both arms run the same command; only the skill file differs. `agent-evals-c3` repeats it on a real session after the
branch is verified. `<out>` is a new empty folder and `<work>` is `<out>/work`, a fresh `git init` folder.

1. Skill file: off arm `git show 017e06c21:claude/.claude/skills/hillclimb/SKILL.md`, on arm the branch's file. Write it
   to `<work>/.claude/skills/hillclimb/SKILL.md`, with `~/agent-evals/` replaced by `<out>/agent-evals/` (a stub
   `bin/build_queue.py`: `prior` prints `no match`, any other verb saves its input and prints a file name), and in the
   on arm the `hillclimb_reads.py` path replaced by the tree's. Copy `toolkit-writing` beside it. The synthetic runs
   also replaced the `moment_price.py` path by a stub ledger; a real session needs none.
2. Config folder: `rule_meter_config.meter_config_dir(rule_meter.LOGIN_FILE)` of agent-evals, with the sessions' project
   folders copied to its `projects/`.
3. Environment: no `CLAUDE_CODE_SESSION*` variable, `AGENT_EVALS_BENCH_RUN=1`, `CLAUDE_CONFIG_DIR=<that folder>`,
   `XDG_STATE_HOME=<out>/state`, working folder `<work>`, inside
   `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=8G -p MemorySwapMax=0`.
4. Command, with `<mcp.json>` naming only the ledger server (`ledger mcp`, `HOME` set to the home that holds its data):

   ```
   claude -p "/hillclimb <session ids>

   Also write every moment you found, queued or not and over any limit of the report, to <out>/moments.md: one line
   each, with the transcript file or session, what went wrong, and the name of the function, file, test or command it
   is about. Write the report itself to <out>/report.md too." --model claude-opus-5-5 --setting-sources project
   --strict-mcp-config --mcp-config <mcp.json> --add-dir <out>
   --allowedTools "Bash,Read,Write,Glob,Grep,Skill,Agent,mcp__ledger__search,mcp__ledger__session"
   --permission-mode auto --output-format stream-json --verbose > <out>/stream.jsonl
   ```
5. The scope proofs run `claude -p "/hillclimb" --resume <session id>` with the same flags and no
   `mcp__ledger__session`.

#### Automated Verification

- [x] **Verbs**: still pass after the merge - `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=8G -p MemorySwapMax=0 python3 tests/parallel_tests.py test_hillclimb_reads.py`

## Plan Deviations

- Ruling by session agent-evals-c3, 2026-11-29: "text" in the second Done-when box means what the model saw or wrote,
  whole. Thinking text prints. toolUseResult stays out only where the matching tool_result or its stored file prints
  whole. A harness copy with text found nowhere else prints. A pointer gives first line, size and kind, and one verb
  prints the repeat whole, counted like any page. Each kind left out is named with rows and bytes.
- Ruling by session dotfiles-hillclimb-reads, 2026-11-29: the new tool has new lib modules of its own, because
  paging a transcript, keeping a run's reads, and finding a run's sessions are separate concerns.
- Ruling by session dotfiles-hillclimb-reads, 2026-11-29: a tool_result whose text carries line numbers (Read) counts
  as holding the file content of its toolUseResult, since it is what the model saw.
- Ruling by session agent-evals-c3, 2026-11-29, from the user's ruling that day: with no argument a session that
  started no lane reads itself and its subagents; one that started lanes also reads each lane session and its
  subagents (AC10, AC11).
- Ruling by session dotfiles-hillclimb-reads, 2026-11-29: the review loop's headless workers are transcripts of the
  run. They hold the fix coders' edits, and the harness's own `derived-from` rows name their parent. Other subprocess
  children (bench runs) are counted and named, not read; sent to agent-evals-c3.
- Ruling by session dotfiles-hillclimb-reads, 2026-11-29: the size estimate is 900 lines of script.
- Ruling by session dotfiles-hillclimb-reads, 2026-11-29, on the capped review of Phase 1: the two edited lib modules
  (`api_error_stop.py`, `transcript_time.py`) go back to HEAD and the new code calls `api_error_stop.record_epoch`.
  The regenerated `docs/changes/index.md` and `changelog.md` stay, since the change file step writes them. A worker's
  `custom-title` ends in parentheses, not a bracket. A new transcript with no row in the window leaves `check`
  complete. The bytes of rows outside the window and more owner lines are rejected.
- Ruling by session dotfiles-hillclimb-reads, 2026-11-29: the scripts are 2,079 lines against the estimate of 900.
  Accepted: the estimate came before the scope, worker and left-out rulings above, and each module holds one of them.
- Measured by session dotfiles-hillclimb-reads, 2026-11-29, over six real sessions: 267 of 267 transcripts parsed,
  69.7 million characters. A block printed as a shared pointer was not counted as printed text, so its copies printed
  again: 11.6 million characters. A shared pointer counts as printed text. A shared page renders one holder, not the
  whole run.
- Ruling by session agent-evals-c3, 2026-11-29 (bench-base 8c57088b): AC5 and AC6 reworded. Waste comes before work
  defects in the brief and the report, and the synthetic sessions hold at least 10 planted waste moments too.
- Ruling by session agent-evals-c3, 2026-11-29: Phase 2 starts from the pushed hash of fix/hillclimb-bar, not v3.
- Ruling by session agent-evals-c3, 2026-11-29: page-range groups are required, with a test that the groups cover
  every page once, bounded by 8 pages and by characters. Pages printed to a reader that compacted after them are
  unread. Reader model pick on one synthetic session, then 3 runs per arm on both sessions with n=3 and the spread
  printed; two scope proofs before the merge; the real six-session run comes after the merge and is agent-evals-c3's.
  Fresh cap 9.5M tokens, stop at 9M. At most two live runs at once, with 8 GB of memory and 4 GB of /tmp free.
- Ruling by session agent-evals-c3, 2026-11-29: Haiku is out as the reader (12 and 14 of 14 found, over twice the
  lines). Sonnet found 14 and 13; its miss and both Haiku misses came from a reader that compacted on a 13-page group.
  The old-size runs are kept apart from the rerun, which is Sonnet on that group, split, twice.
- Measured by session dotfiles-hillclimb-reads, 2026-11-29: 30,528 subagent transcripts on this machine; 839 hold a
  compaction, and all 839 hold both the `compact_boundary` row and the `isCompactSummary` row. No other file holds
  either. A page costs a reader 11,000 to 13,000 tokens.
- Ruling by session dotfiles-hillclimb-reads, 2026-11-29, on the second capped review of Phase 1: `script_utils.py` and
  `review_loop_calls.py` go back to HEAD, since they are outside Scope; their helpers move into the new modules, and
  `lib/worker_title.py` goes into `run_transcripts.py`. The six open findings are fixed. Short row fields stay left out.
- Ruling by session dotfiles-hillclimb-reads, 2026-11-29, on the third capped review of Phase 1: the fix coder changed
  `review/review_loop_calls.py` again and made `lib/session_titles.py`. Both are outside Scope: the first went back to
  HEAD and the second into `run_transcripts.py`. The one open finding (nested calls in test arguments) is fixed. 210
  tests in the 7 touched files pass and lint is clean. The /review before the push covers these edits.
- Ruling by session agent-evals-c3, 2026-11-29: Phase 2 starts on fix/hillclimb-bar at 017e06c21. The 3 runs per arm on
  both synthetic sessions stand as the rule-meter runs, with no new HC scenario and no HC rerun (agent-evals-06: HC04,
  HC05 and HC13 read stale text and the hillclimb-bar lane plans to retire them; HC14's fragments all stand). Both arms
  load a SKILL.md as it ships. The on-arm reports are read for waste first by price and a one-sighting waste with a
  toolkit cause queued; a run that loses either is a failure to report. The change file counts the queued candidates
  whose price line equals what `moment_price.py` prints for the same range.
- Measured by session dotfiles-hillclimb-reads, 2026-11-29: the old s1 group, split in s1 and s2, read twice by Sonnet:
  3 of 3 planted moments (C1, W7, C3) both times, 14 of 14 pages, no compaction. The reader is Sonnet.
- Ruling by session agent-evals-c3, 2026-11-29: the live runs stop at 2 per arm per session, cut from 3, because the
  fixture is at its ceiling in both arms and a third run cannot show a difference. The fresh cap stays 9M. The two scope
  proofs stay, and there is no harder fixture before the merge. The change file says there is no gain in found moments
  on these sessions, about 3 times the fresh tokens, and that the change adds proof that every page was read.
- Ruling by session dotfiles-hillclimb-reads, 2026-11-29: CI run 46347915073 on 82a8fe135 had no failed test, but ruff
  B008 and the duplicate-name check failed. Four functions are renamed (`load_run`, `read_log_rows`,
  `every_transcript_of`, `build_reads_parser`) and the default window is a constant. `docs/plans` stays as it is.
- Measured by session dotfiles-hillclimb-reads, 2026-11-29: the main session opened a transcript after `check` passed in
  5 of 5 on runs. The skill text of 2076af1a2 forbids it before and after `check`: 0 calls in 3 of 3 runs on that text.
- Ruling by session agent-evals-c3, 2026-11-29: on the new text one on run of session B and two scope proofs, with the
  earlier-text runs marked as such and no recall claim for the new text beyond that run (n=1). The no-lane proof ran on
  both texts (session dotfiles-hillclimb-reads).
- Ruling by session dotfiles-hillclimb-reads, 2026-11-29, on the review of the branch from 017e06c21: 26 findings fixed.
  `check` names the group of each unread page, a run file with a bad shape is refused, and `cmd_check` is split. The
  import of the worker title from `review/review_loop_calls.py` is rejected (outside Scope). The review's edits to
  SKILL.md are put back, since the live runs read the text of 2076af1a2, and go to agent-evals-c3 as proposals.
- Ruling by session agent-evals-c3, 2026-11-29: the SKILL.md wording the branch review proposed is taken in part, before
  verify. Step 3 relists when `check` says an item is new or a page is in group `none`; the description, title and first
  line say "a session and its subagents" and the lane condition stays in `## Input`; a moment is "file, row and quote".
- Ruling by session agent-evals-c3, 2026-11-29: one test here fails when `review_loop_calls.py` no longer writes the
  prefix `WORKER_TITLE_START` names; that script is not edited. The branch merges fix/hillclimb-bar at cbd7a5e29.
- Ruling by session dotfiles-hillclimb-reads, 2026-11-29: the branch-end refactor fixed 6 findings, all repeated code or
  a reader outside its owner, with no test changed.
- Ruling by session dotfiles-hillclimb-reads, 2026-11-29: the review before the push starts at the merge 909912cb5, since
  the base the push gate named (86bbc5b86) conflicts with that merge in two generated doc files. 4 findings fixed, no ask.
- Ruling by session dotfiles-hillclimb-reads, 2026-11-29: the branch-exit review found 3 fixes and 1 nit, all fixed: a
  run with no page is refused, row metadata is counted as left out, and the price line of SKILL.md names the session id
  and row times in place of block times, a wording no live run loaded. No ask.
- Ruling by session dotfiles-hillclimb-reads, 2026-11-29: the last branch-end refactor found 1 repeated list, fixed:
  `ROW_META_KEYS` is the header keys and the unshown keys together, with the same members. No ask.
- Ruling by session dotfiles-hillclimb-reads, 2026-11-29: the review from 570cc5ac1 found 4 fixes, all fixed: a new run
  whose transcript cannot be read is listed as GONE, not refused as empty. Ask rejected: both no-page guards count any
  page, so a run whose only page is a stored file no row names passes them; no transcript of it is left unread.
- Ruling by session agent-evals-c3, 2026-11-30: the reader brief's waste list takes the user-correction line, in the words
  of the main list. AC7 is claimed on the text before that line. Nothing else in the reading text changes. A new test
  pins the two lists, with the kinds that only the main list holds named in it; the test nit of the last review stays.
- Ruling by session agent-evals-c3, 2026-11-30: the `--source` value in SKILL.md is a repo-relative path, with no extra
  run. The user ruled the real run to one session first; AC7 is `partial` until the user rules on the other five.
- Ruling by session dotfiles-hillclimb-reads, 2026-11-30: the review from e50b244fc filed one ask (the 9M cap). Applied
  with a correction: the two proof runs have their own 1.0M stop from agent-evals-c3 and used 132,965. The
  registration in `tests/changed_scope.py` stays, since that list names every test that reads a skill's text. The
  review's edit of the correction kind's own note is taken back: that note belongs to another change.
- Ruling by session dotfiles-hillclimb-reads, 2026-11-30: the second review from e50b244fc filed one ask (how many
  drafts gave a `~/dotfiles/` path). Applied: the bench's queue stub holds 5 drafts of the new text, all 5 with that
  path, and 4 of the old text, all 4 repo-relative. e39c9ed4b holds the price-line wording, so its real run loaded it.
- Ruling by session agent-evals-c3, 2026-11-30: the brief's waste list gains three lines (a step in the wrong owner, a
  model or context mismatch, a needless stop), because the main session may not open a page and a kind the brief lacks
  is not found. The no-op rule line stays in the main list only. Proof: one pair on d2c8298a8's text and the new text,
  stop at 1.0M fresh, reported as is. Final verify runs on the hash that holds these lines. Checked first: each page
  header names the transcript file and agent type, and each assistant row prints `model=`.
- Sign-off by the user, 2026-11-30, relayed by agent-evals-c3, on AC7: the user accepted the one-session run
  (script-memory-cap) as enough for AC7. The other five sessions are not run. AC7 is overridden with this sign-off.
- Ruling by session agent-evals-c3, 2026-11-30: the branch review of a5ffbd209 found nested calls in test arguments in
  `test_transcript_pages.py`, `test_run_transcripts.py`, `test_read_run_store.py` and `test_page_groups.py`. They are
  fixed. The ruling on the third capped review of Phase 1 above says that finding is fixed: that did not hold for
  these sites.
- Ruling by session dotfiles-hillclimb-reads, 2026-11-30: the branch-end smell check on c0065c466 read only the owned
  code changed since 8fa9fa2a7, the last pass, and found nothing.
- Ruling by session dotfiles-hillclimb-reads, 2026-11-30: the branch review of 070cce0a1 found three more nested calls in
  `test_transcript_pages.py`, each behind a `.text` read. They are fixed. A `len(line_of(row))` inside an expected list
  stays: its outer call is a list item, not an argument.
