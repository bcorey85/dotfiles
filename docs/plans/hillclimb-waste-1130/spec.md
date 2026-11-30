# Hillclimb: cleaner pages, one transcript at a time, and a script that finds the mechanical waste

> Ticket: ./00-ticket.md (four queue items; criteria 1 to 14 are its Done-when lines in order)
> Research: ./02-research.md (goal-blind, produced before design began)
> Decisions: ./03-decisions.md (the design-resolution ledger)
> Date: 2026-11-30

<!-- Source precedence: on anything concrete, THIS file wins over the ledger (which records why, not what). A disagreement between them is a spec bug — report it. -->

## Summary

Hillclimb pages stop printing text no reader needs: a second copy of a result that only quotes the stored mark, and four kinds of system prompt and tool schema rows. `list` and `check` hold one transcript at a time and open no transcript last written before the window, so an orchestrating session can be read. A new lib module finds the mechanical waste moments of a transcript, a new command prints those of a run, and the hillclimb skill runs it before its readers. Every page is still read and quoted.

## Phase Status

- [x] Phase 1: Page rules, contracts folded in (risk: high)
- [x] Phase 2: One transcript at a time, stale files not opened (risk: high) — atomic: the renderer, the stale rule and discovery must agree or `list` and `check` name different pages
- [x] Phase 3: Waste module and command (risk: high)
- [x] Phase 4: Skill step (risk: low)
- [x] Phase 5: Close pass — /close-branch parallel review, one fix, fix-diff gate, recap (risk: high)

No Phase 0 and no walking skeleton: each shape a phase shares with a later one is one Python module, named in its own phase, and Phases 1 to 3 are useful alone.

## Decisions

1. D1 Stored test — a result is stored when its text starts with `<persisted-output>` and the `Full output saved to: <path>` header parses, or when `toolUseResult.persistedOutputPath` is set. Only that path counts. Trade-off: a tag-first text whose header does not parse prints whole and names nothing.
2. D2 Left-out kinds — `api-request-shape`, `api-request-blob`, and attachments of type `prompt_snapshot` and `deferred_tools_record` print a header line only, their bytes counted. `api-request` keeps printing.
3. D3 List memory — one transcript at a time; keep a summary, free the text. Trade-off: two passes on a new run.
4. D4 Skip by last write — a transcript with mtime before `since` is not rendered, and an unnamed stored file older than it is no item. The same rule in `list` and `check`.
5. D5 Old run — no version key; a changed page reads as unread.
6. D6 Split — rendering moves from `hillclimb_reads.py` to a lib module; the waste counter is a lib module with its own command.
7. D7 Moment rules — the Phase 3 table (Delivery, Repeat and order changed by R1).
8. D8 Harness mark — a field on the moment, printed in its own section.
9. D9 Skill — the command runs after `list`; no brief line is reworded or cut.
10. Q1 Discovery may read heads of old files, up to 4 MiB in the branch search (with G2). Ruled by agent-evals-c3, 2026-11-30; it reads ticket AC9 as rendering and the reader look-up.
11. Q2 An old unnamed stored file is no item. Ruled by agent-evals-c3, 2026-11-30.
12. Q3 The finished command runs on the fixed window; a refused run stops and is reported.
13. Q4 One reader run on the fixed window, after code, review and fixes.
14. G1 No call counts as inherited for an old fork parent; its lanes join, with a note.
15. G2 Branch search reads the first 4 MiB of a file, with a note each time it stops there.
16. P1 Policy answers — an unreadable transcript is GONE in `list` and `check`, a line that does not parse prints raw in its page, the waste command has no memory bound, and a stored text whose header does not parse prints whole with no warning.
17. R1 Plan review round 1 — match texts, delivery by agent, Repeat runs, order by item characters, poll line, reader run in Phase 5.
18. R2 Plan review round 2 — `check` wiring, text order, message and notification pairs, item characters, Bash operands by quote information. Accepted by agent-evals-c3, 2026-11-30, with N5 changed.

## Approaches Considered and Not Taken

Four.

- `persistedOutputPath` as the only stored test: a subagent's result row can come with no `toolUseResult`, so its stored text goes unread.
- A `waste` verb in `hillclimb_reads.py`: the file passes 1000 lines, and the counter is tied to one run.
- Counting each queue-operation copy as a delivery: the harness writes those copies, so every report becomes a moment.
- Equal report text as the delivery test: the notification after a report holds a 148-character stub.

## Constraints

- No edit to `settings.json` or to any CLAUDE.md file but `claude/.claude/scripts/CLAUDE.md`. `verify-prep` and the closing skills' argument text stay as they are.
- No user words in any file or fixture. Fixtures copy the shape of a real row, with made-up text.
- The sealed recall fixture and its lane are never opened.
- No full suite on this machine. The gate is the GitHub script-tests run on the pushed hash. Every test command below runs with this prefix: `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=8G -p MemorySwapMax=0`.
- A measurement on real transcripts runs under `systemd-run --user --scope --quiet -p MemoryMax=6G -p MemorySwapMax=0`, one at a time, after `free -g` shows 8 GB available. Only the main session runs one: a coder opens no real transcript. A denied call ends that scan: no narrower form, and the denial is reported. The refused scans of 74021271 stay not run.
- A test is added only for a ticket criterion or for a failure a person will likely hit that loses work, writes a wrong record, crashes or ships a defect unseen.
- Python 3.10, no new dependency. `hillclimb_reads.py` (933 lines) gets no new verb.
- Size = added plus removed lines, moved code apart. More than twice a phase's estimate stops for a report before review.
- Real stored results (exercised, this session): the text starts with `<persisted-output>`, then at times a line `<artifact-content-authored-by-others/>`, then `Output too large (<size>). Full output saved to: <path>`.
- Files (exercised, head and tail of 23,185 top-level files): no mtime is earlier than the last row time; 166 of 166 fork links come before the first conversation row; the first `gitBranch` is past 256 KiB in 936 files, the furthest at 1.43 MB.
- Rows a moment is read from (exercised: rows of this lane's transcripts and of the window; literals of Claude Code 2.1.332): the match texts of Phase 3.
- A 22 MiB transcript peaks at 139 MiB when rendered alone (exercised). The 74021271 peak is declared-only until Phase 2 measures it.

## External Contracts

- Claude Code transcript rows (exercised): the stored header form above. If it changes, a stored result prints as its short preview only, and the stored file becomes an item of its own.
- Claude Code transcript rows (exercised): a `tool_result` links to its call by tool use id; `requestId` groups the rows of one request. If broken, a cost is counted twice or is missing.
- File mtime (exercised): never earlier than the last row written. If a tool sets an older mtime, that transcript is not read; `list` counts it as not opened.
- `run.json` (exercised): no version key. Every key keeps today's shape and order, `other_files` included (a list of `[path, size]`).
- `hillclimb_reads.py` verbs, arguments and exit codes (exercised by `test_hillclimb_reads.py`): unchanged. `list` output changes in two lines only (Phase 2 change 5), plus the lane-search notes, which `check` prints too. Reader of that output: the hillclimb skill.

## Approach

`stored_result.py` owns "is this result stored, and as what". `transcript_pages.py` stays pure. `run_rendering.py` renders a run's items one at a time and folds each into a summary or a verdict. `hillclimb_reads.py` keeps the verbs, printing and `check`. `transcript_waste.py` streams rows through `transcript_lines.parse_object` and returns moments; it knows no run. `hillclimb_waste.py` joins a run to it.

## Dependencies

None to install.

### Reuse Map

Paths are below `claude/.claude/scripts/`.

| Need | Use |
|---|---|
| Rendering, pages, hashes, escaping | `lib/transcript_pages.py` `render_transcript`, `plain_rendering`, `Window`, `Rendering`, `escape_text` |
| Rows of a transcript | `lib/transcript_lines.py` `parse_object` |
| Run files, heads, fork parents | `lib/run_transcripts.py` `collect_run_files`, `HeadCache`, `head_rows`, `stored_file_paths`, `fork_parents`, `whole_file_fork_parents` |
| Run state, groups | `lib/read_run_store.py` `load_run`; `lib/page_groups.py` |
| Compaction rows | `lib/reader_compaction.py` `is_compaction_row` |
| Agent messages, notifications, refused calls, interrupts, writes | `lib/loop_transcript.py` `AGENT_MESSAGE`, `NOTIFICATION`, `NOTIFIED_TASK`, `INTERRUPT_PREFIX`, `refused_call_ids`, `WRITE_TOOL_NAMES`, `record_texts`, `block_texts`, `input_paths` |
| Calls and results in a row | `lib/script_utils.py` `makes_own_calls` (first), `record_blocks`, `block_input` |
| Sleep steps, Bash readers | `lib/shell_command.py` `step_words`, `resolved_command_words`; each simple command with its folder: `lib/shell_steps.py` `placed_commands(command, cwd, skip_unread=True)`; its raw, still-quoted words: `lib/shell_command_words.py` `placed_raw_words`, `command_word_index`, `unquoted_word`; what a raw word expands: `lib/shell_expansion.py` `unquoted_expanding_word`, `has_substitution_or_tilde` |
| Usage keys, synthetic model | `lib/code_context.py` `USAGE_KEYS`, `SYNTHETIC_MODEL` |
| Row time | `lib/api_error_stop.py` `record_epoch` |
| Tests | `rows_bytes`, `user`, `assistant`, `result_row`, `stored_files`, `stamp_at` in `test_transcript_pages.py`; `HillclimbReadsCase` in `test_hillclimb_reads.py`; `toolkit_paths.py` |

New units: `stored_result.py` (today two readers disagree and a third needs the fact); `run_rendering.py` (the code exists only inside `hillclimb_reads.py`); `run_transcripts.written_before` (the one mtime test, in `subprocess_children`, counts a failed stat as old); `transcript_waste.py` (no unit compares a call with its result, and `code_context.reply_tokens` leaves out sidechain rows, which subagent transcripts are made of); `hillclimb_waste.py`.

## Implementation Plan

### Acceptance Criteria

- **Criteria file**: `acceptance-criteria.md` beside the plan

## Phase 1: Page rules

### Overview

A result that quotes the stored mark prints once, and four row kinds leave the pages.

### Changes Required:

#### 1. The stored test

**File**: `claude/.claude/scripts/lib/stored_result.py` (new)
**Changes**: `STORED_NAME`, `PERSISTED_TAG`, `is_inside_tool_results`, `stored_names`, `_result_texts` and what `_result_texts` needs move here from `transcript_pages.py`. New `stored_name_of_text(text) -> str | None`: the name in a result text that starts with the tag, whose next lines are an optional `<artifact-content-authored-by-others/>` line and then a header line that holds `Full output saved to: <path>`, with or without `Output too large (<size>).` or `Output too large.` before it; None for any other text. The `PERSISTED` fixtures of `test_hillclimb_reads.py` stay valid. New `is_stored_text(text) -> bool` reads it. `stored_names(record)` returns the name from `persistedOutputPath` and from each stored result text, without duplicates and without unsafe names. A preview that quotes another path adds no name.

#### 2. The pages

**File**: `claude/.claude/scripts/lib/transcript_pages.py`
**Changes**:
- imports `stored_result`; the moved names are read from there, with no alias left behind.
- `_tool_use_result`: the plain-text test uses `is_stored_text` in place of `PERSISTED_TAG not in text`. The unsafe-name guard and the "is not in the tool-results folders" line stay.
- `api-request-blob` and `api-request-shape` move from `PRINTING_TRANSPORT_KINDS` to `LEFT_OUT_TRANSPORT_KINDS`.
- `LEFT_OUT_ATTACHMENTS = ("prompt_snapshot", "deferred_tools_record")`: such an attachment row prints its header line only, and the whole line's bytes count as left out under the attachment type. Nothing of the row enters `block_hashes`.

#### 3. Tests

**Files**: `tests/scripts/test_stored_result.py` (new), `tests/scripts/test_transcript_pages_left_out.py` (new), `tests/scripts/test_transcript_pages.py`
**Changes**:
- `test_stored_result.py`: a text that quotes the tag and a path names nothing; a stored text names one path, with and without the artifact line; a tag-first text with no header names nothing.
- `test_transcript_pages_left_out.py`: a quoting row prints no `[stored result` and its text once; a stored result prints its file, and the missing-file line when it is gone; a row of each of the four kinds prints none of its text and is counted under its kind; a message, a call, a result, a skill body, a CLAUDE.md row and an `api-request` row beside them print whole.
- `test_transcript_pages.py`: `PERSISTED` takes the real tag-first shape; the test of two persisted paths in one text now expects the first path only. Each other test keeps its assertion.

#### 4. Owner line and change notes

**Files**: `claude/.claude/scripts/CLAUDE.md`, `docs/changes/` (two notes and the generated pages, by the main session)
**Changes**: an Owners line for `lib/stored_result.py`. The notes: the quoted mark; the left-out kinds with page counts before and after.

### Success Criteria

#### Automated Verification:

- [x] **Test-verified**: the stored test and the left-out rows — `python3 tests/parallel_tests.py test_stored_result.py test_transcript_pages_left_out.py`
- [x] **Test-verified**: the pages and the tool still work (the unchanged cases are GREEN before the change) — `python3 tests/parallel_tests.py test_transcript_pages.py test_hillclimb_reads.py`
- [x] **Lint-verified**: `bash tests/lint.sh claude/.claude/scripts/lib/stored_result.py claude/.claude/scripts/lib/transcript_pages.py tests/scripts/test_stored_result.py tests/scripts/test_transcript_pages_left_out.py tests/scripts/test_transcript_pages.py`
- [x] The owner line is present: `rg -q "lib/stored_result.py" claude/.claude/scripts/CLAUDE.md`
- [x] **Agent-run**: `list` on the fixed window (the scope and bounds of run 2969aa165e38) before this phase (from a checkout of the base) and after it: the page count drops. Both counts go in the note.

#### Manual Verification:

- [x] **Manual-verified**: after the Agent-run `list`, `hillclimb_reads.py show <run> <the lane transcript> <page of row #6508>` prints that row's header line and no prompt text, and `list` counts `prompt_snapshot` as left out.

**Size estimate**: 90 code lines (60 more moved), 150 test lines.

---

## Phase 2: One transcript at a time, stale files not opened

### Overview

`list` and `check` hold the text of one transcript at a time, read no transcript last written before the window, and name the same pages and groups.

### Changes Required:

#### 1. Rendering of a run

**File**: `claude/.claude/scripts/lib/run_rendering.py` (new)
**Changes**: moved from `hillclimb_reads.py`: the item kinds, `set_labels`, `entry_label`, `stored_reader`, `read_stored_text`, the render functions, `add_shared_items`, `add_unnamed_stored`, `start_key`, `group_kind`, `assign_groups`, `item_groups`, `render_settled`, `settle`, `counts_as_transcript`, `counted_transcripts`. Then:
- `ItemSummary` (NamedTuple, holds no text): `chars`; `page_chars` (a tuple of page lengths; the page count is its length); `first_time`, `last_time` (timestamp texts or None, as `Rendering`); `left_out`; `named_stored` (frozenset); `opened` (False for a file last written before the window).
- A generator yields `(entry, rendering or None)` for one transcript, then drops it. Each consumer deletes its own name for the rendering before it asks for the next one. The generator collects the named stored files and the shared texts; a second one yields the stored and shared items. No list or dict of renderings is kept.
- A new run makes one hash pass, then one page pass. The hash pass keeps digest to (number of transcripts, smallest item id). A digest that `SHARED_MIN_TRANSCRIPTS` transcripts hold is shared, and its holder is the smallest item id, as today. A listed run uses its frozen hashes and makes one page pass.
- `list` folds each rendering into an `ItemSummary`. `check` looks up its readers and indexes the log rows before the page pass, and folds each rendering into its verdict while the text is alive. Output follows `run["items"]`, never the pass order.
- The second render when only stored items were added is dropped.
- `show`, `quote` and `next` render the items they need, one at a time. `find_ref_text` renders one item at a time and stops at the first hit.
- A transcript that is `written_before` the window gives an empty rendering with `opened` False and is not opened. None still means gone.

#### 2. The command

**File**: `claude/.claude/scripts/tools/hillclimb_reads.py`
**Changes**: the moved code goes. `apply_file_facts` runs before any rendering, so it leaves out every stored file last written before the window; one that an in-window row names still prints in its row, because `stored_reader` finds names on the disk. `discover` and `resolve_sessions` pass `run["since_epoch"]` to `lane_sessions`. `look_up_readers` takes the run and passes its `since_epoch` to `look_up`, for `check`, and still records the `lost` rows; `reader_verdicts` does the same for `next` and `quote`, and writes nothing.

#### 3. Stale files

**Files**: `claude/.claude/scripts/lib/run_transcripts.py`, `claude/.claude/scripts/lib/reader_compaction.py`
**Changes**: `written_before(file, epoch) -> bool`: the mtime is before `epoch`; False when `epoch` is None or the stat fails. `subprocess_children` keeps its own mtime test: its stat failure counts as old. `reader_compaction.look_up(prints, since_epoch=None)` opens no transcript that is `written_before`. A session whose files are all skipped gives `NO_TRANSCRIPT_HOLDS`.

#### 4. Discovery

**File**: `claude/.claude/scripts/lib/lane_sessions.py`
**Changes**: `lane_sessions(session_id, heads, until_epoch=None, since_epoch=None)`. An old file is one `written_before` `since_epoch`; a file written in the window keeps today's whole reads.
- `_launcher_rows` reads line by line and skips an old copy.
- An old fork parent is not read whole. No call counts as inherited from it, so its lanes join the run, and one note names the parent.
- `_read_head` and `_parent_row_ids` take an old file's fork parents from its head rows (`run_transcripts.fork_parents`).
- `_first_branch` on every file, and `_holds_branch` on an old file, search at most `BRANCH_SEARCH_BYTES = 4 * 1024 * 1024`. Each time a search stops there with no answer, a note names the session, once for each session.
- The notes join `LaneScan.notes`. `_parent_row_ids` and `_HeadTable` hand their notes back; no module state.

#### 5. The printed list

**File**: `claude/.claude/scripts/tools/hillclimb_reads.py`
**Changes**: an item with no page and not gone, stored items included, prints no line of its own. One line counts them: `items with no row in the window: <n> (<m> not opened: last written before it)`. One line, summed from `run["other_files"]`, replaces the per-file lines: `files that are not transcripts: <n>, <bytes> bytes`. A GONE item keeps its line in `list` and `check`. Item numbers stay the position in `run["items"]`.

#### 6. Tests

**Files**: `tests/scripts/test_run_rendering.py` (new), `tests/scripts/test_hillclimb_reads.py`, `tests/scripts/test_lane_sessions.py`, `tests/scripts/test_reader_compaction.py`
**Changes**:
- `test_run_rendering.py`: at no time are two transcript renderings alive during `list` and `check` (a weak reference to each yielded rendering is dead before the next is made); five transcripts that share a block give one shared item, with the smallest item id as holder; a transcript whose mtime is before `--since` but which holds an in-window row prints no page in `list` or `check`; a missing transcript stays GONE; an old unnamed stored file is no item, and an old one named by an in-window row prints in that row; the two count lines.
- `test_lane_sessions.py`: a subagent file written in the window under an old lane is found; a branch first seen past 256 KiB links its lane; an old fork parent's lane joins with the note; each of these two, and a search that stops at 4 MiB, hands back its note.
- `test_reader_compaction.py`: a reader session with one stale and one live transcript is judged from the live one.
- `test_hillclimb_reads.py`: only what the moved code and the two lines change.

#### 7. Owner line and change note

**Files**: `claude/.claude/scripts/CLAUDE.md`, `docs/changes/` (one note and the generated pages, by the main session)
**Changes**: the transcript-pages owner line names `lib/run_rendering.py` and `run_transcripts.written_before`. The note gives the peak before and after.

### Edge Cases

| Case | Behavior |
|---|---|
| No `--since` | no file counts as old; every file is read whole as today, except `_first_branch` |
| File touched after its last row | opened; same result |
| File grows during `list` | the later pass wins; `check` names a new page as unread; a block that lost its holder prints whole |
| Every transcript of a new run is stale | today's stop "no row of the run's transcripts is in the window", exit 1 |

### Success Criteria

#### Automated Verification:

- [x] **Test-verified**: one rendering at a time, stale files, count lines — `python3 tests/parallel_tests.py test_run_rendering.py`
- [x] **Test-verified**: discovery, readers and the command (the unchanged cases are GREEN before the change) — `python3 tests/parallel_tests.py test_hillclimb_reads.py test_lane_sessions.py test_run_transcripts.py test_reader_compaction.py`
- [x] **Lint-verified**: `bash tests/lint.sh claude/.claude/scripts/lib/run_rendering.py claude/.claude/scripts/tools/hillclimb_reads.py claude/.claude/scripts/lib/run_transcripts.py claude/.claude/scripts/lib/lane_sessions.py claude/.claude/scripts/lib/reader_compaction.py tests/scripts/test_run_rendering.py tests/scripts/test_hillclimb_reads.py tests/scripts/test_lane_sessions.py tests/scripts/test_reader_compaction.py`
- [x] The owner line is present: `rg -q "lib/run_rendering.py" claude/.claude/scripts/CLAUDE.md`
- [x] **Agent-run**: `list` on the fixed window with the Phase 1 code and with this phase's code: the same items with pages, page counts, shared hashes and groups, apart from old unnamed stored files (Q2) and the groups that only they shift. Of the printed lines, only the two count lines in place of the per-item and per-file lines, the item numbers and group lines that those stored files shift, the lane-search notes and the outside-window byte totals differ.
- [x] **Agent-run**: `list` with no argument and `CLAUDE_CODE_SESSION_ID` set to the full 74021271 id, run once with `/usr/bin/time -v` and a 600 s limit: exit 0 under 6 GB; exit code and peak are recorded. A refusal stops this step and is reported. The run it creates stays for Phase 3.

If that run dies on memory, the other branch of ticket AC6 is built in this phase: before discovery, `list` with no `--since` sums by stat the sizes of the current session's own files (its transcripts and their subagent files). Above the limit it stops with exit 1 and names the size and a `--since`: the last write of the newest of them less 24 hours. The limit comes from the measured ratio of bytes to peak. Not built otherwise. A time-out at 600 s gets no code and is reported.

#### Manual Verification:

- [x] **Manual-verified**: in a scratch config folder, a run whose transcript was deleted keeps its GONE line in `list` and `check`; the search-stop notes print in `list` for a lane whose branch is past 4 MiB.

**Size estimate**: 350 lines moved, 260 code lines, 220 test lines.

---

## Phase 3: Waste module and command

Reviewers and coders never open or scan anything under ~/.claude/projects and never run hillclimb_waste.py or hillclimb_reads.py on a real run; synthetic rows only.
Verifier: rerun `hillclimb_waste.py` on the existing runs, one at a time, under the 6 GB cap, only on a run whose stored transcript list names no recall-lane transcript. Do not rerun `list` on 74021271 or the reader run: `list` opens the sealed lane's transcripts and the reader run costs 1.88M tokens. Give an item that needs one of those `needs-manual`, with the change note as evidence, never `done` from the note alone. Runs of this plan that pass the test: 2969aa165e38 and 0622b7786b16 (no path in the list names recall). c09b9ead6943, the no-window run, is not checked and never opened (block 20), so the item that needs it is `needs-manual`. (Ruled by agent-evals-c3, 2026-11-30.)

### Overview

`hillclimb_waste.py <run>` prints each mechanical moment of the run's transcripts with file, rows, times and its own cost.

### Changes Required:

#### 1. The module

**File**: `claude/.claude/scripts/lib/transcript_waste.py` (new)
**Changes**: `transcript_moments(transcript_path, window) -> Scan(moments, opened, unread_lines, unread_steps)`, with no tie to a run.
- `Moment` (NamedTuple): `kind` (a module constant: `REPEAT`, `FAILED`, `POLL`, `OVERSIZED`, `REREAD`, `DELIVERY`, `COMPACT_FILE_REFERENCE`, `NOT_STARTED`, `NO_VERDICT`, `INTERRUPTED`); `harness`; `rows` (1-based, the numbers the pages print); `first_time`, `last_time`; `tool`; `target`; `detail`; `item_chars`; `request_usage` (`USAGE_KEYS` to int, or None when no usage was read).
- `opened` is False, with no moment, for a file last written before the window. `unread_lines` counts lines that did not parse; a torn last line is not counted. `unread_steps` counts the shell steps the parser could not read: `placed_commands(on_unread=...)` and `placed_raw_words` report them.
- The file is streamed line by line. A result's text is kept as a hash and a length only.
- Calls and results come only from rows that pass `makes_own_calls`. Delivery and harness rows are named in the table.
- A row with no time takes the time of the row before it, then the head time, as the pages do (`transcript_pages.py` `_row`). Its line number counts every line, as the pages do.
- The call key is the tool and the canonical JSON of its input without `description` and `timeout`. A result links to its call by tool use id.
- Only a row in the window makes a moment. A read before the window still counts as "opened before a compaction".

| Kind | Rule |
|---|---|
| Repeat | an unbroken run of two or more calls with one key, no error, each result equal to the one before it. X, Y, X is none. Two different calls with one result text are none. A call in a poll is in no repeat. When an Edit or Write of the transcript stands between two of its calls, the detail says `an edit stands between` |
| Failed | an error result (`is_error`), refused or failed. Detail: the kind from the text head (table below) and the row and outcome of the same-key retry, or `no retry`. A chain of same-key failures is one moment |
| Poll | same key three or more times, the result changed at least once, each within 120 s of the last, no Edit or Write between. A sleep step outside such a run is its own poll |
| Oversized | a result of 20,000 characters or more that is not stored (`stored_result.is_stored_result`) |
| Re-read | a file opened before a compaction and again within 20 requests after it, in one transcript. One compaction is a boundary row and the summary row after it, counted once; the 20 requests start after the last of them |
| Delivery | by agent id, over model-visible rows: `user` rows, and `attachment` rows of type `queued_command` (text in `prompt`). Two agent-message texts (`AGENT_MESSAGE`) of one agent with equal text: one toolkit moment; a notification after them is named in its detail and makes no second moment. Any other agent message pairs with the first later notification whose task id is that agent (`NOTIFIED_TASK`) and which comes before that agent's next message: one harness moment for each pair. `queue-operation` rows that hold a copy are named in the detail of that moment and never make one |
| Harness | `compact_file_reference` rows (an `attachment` row whose `attachment` holds `type`, `filename`, `displayPath`), one moment for each compaction; NOT_STARTED, NO_VERDICT and INTERRUPTED results. Each is a moment in place of Failed |

| Text of an error result | Kind |
|---|---|
| starts with `PreToolUse:` | Failed, `hook denial` (toolkit) |
| starts with `Permission for this action was denied by the Claude Code auto mode classifier.` or `Permission for this action has been denied.` | Failed, `classifier denial` |
| starts with `Permission to use ` | Failed, `rule denial` |
| starts with `Exit code <n>` | Failed, `exit <n>` |
| starts with `<tool_use_error>` | Failed, `tool error` |
| starts with `File content (` | Failed, `file too large` |
| starts with `The command was not started` | NOT_STARTED (harness) |
| starts with `INTERRUPT_PREFIX` | INTERRUPTED (harness) |
| starts with `[Tool call interrupted:` | INTERRUPTED (harness) |
| starts with `The server-side auto mode classifier gave no verdict for ` | NO_VERDICT (harness) |
| its first line holds `so the command was not started.` | NOT_STARTED (harness) |
| its first line holds `so auto mode cannot determine the safety of ` | NO_VERDICT (harness) |
| any other | Failed, `other` |

The rows are tried in this order: the "holds" rows read only a text that no "starts with" row matched. An `INTERRUPT_PREFIX` text can also stand in a `user` row with no result block; that text and the INTERRUPTED result of one call, in one row or in adjacent rows, are one moment.

- Cost: the usage of the requests that hold the moment's rows, each request once (`requestId`, then `message.id`, then `uuid`; its largest value; synthetic model rows skipped), and `item_chars`: the sum over the moment's rows of the result text of each listed call and its input (canonical JSON), or for a row that is no call, its message text. Queue rows named in the detail are not summed. A `compact_file_reference` counts `filename` plus `displayPath`.
- `BASH_READERS`: the commands that count as opening a file (`cat`, `head`, `tail`, `sed`, `bat`, `less`, `nl`). Every operand counts, with no look at the disk. Not a file: an option, the value of `-n` or `-c` of `head` and `tail`, and an operand that is a pattern, filter or script; of the listed commands that is the `sed` script (the first operand, or the value of `-e` or `-f`). A command added to the list names its own such operand. `sed -i` opens nothing. A relative path joins the folder its step runs in (`placed_commands`, started at the row's `cwd`). Expansion is judged on the raw word (`placed_raw_words`), so a quoted `'app/[id]/page.tsx'` counts. A word the shell expands is skipped, and so is a relative one whose folder is unknown (None).

#### 2. The command

**File**: `claude/.claude/scripts/tools/hillclimb_waste.py` (new)
**Changes**: `hillclimb_waste.py <run>` loads the run, scans its transcript items in its window and prints:
- section `Toolkit and model`, then section `Harness`, each ordered by item characters, largest first, then by first row;
- one line per moment: `<kind> | <transcript label> | #<row>,#<row> <time>..<time> | <tool>: <target, escaped, at most 120 characters> | <detail> | item ~<n> tokens (chars/4), request <m> input tokens (usage)`, with `request: not read` when there is no usage;
- `moments: <n> (<m> harness-caused)`; `transcripts: <n> read, <m> not opened: last written before the window`; `lines not read: <n>` and `shell steps not read: <n>`, each only when above 0.

Exit 0 when done, also with no moment; 1 when the run, or any transcript of it, cannot be read (named on stderr, the rest still prints); 2 for a usage error.

#### 3. Tests

**Files**: `tests/scripts/test_transcript_waste.py` (new), `tests/scripts/test_hillclimb_waste.py` (new)
**Changes**: rows copy the shape of real ones.
- `test_transcript_waste.py`, one test for each: an identical triple is one moment; a changed result is none, and X, Y, X is none; an Edit between two equal runs is said in the detail; an `api-request-blob` copy of a call makes no repeat; four commands with one error text, and Edits with one success line, are no repeat; a failed call with and without a retry; a poll, and an Edit between that breaks it; a sleep inside a compound command; 20,000 characters is oversized, 19,999 is not, a stored result is not; a re-read after a compaction by Read and by `sed -n`, one of them of a quoted path that holds `[`; a delivery with a notification and queue copies is one harness moment, two equal agent messages are one toolkit moment, and one report with queue copies only is none; a request over several rows counts its usage once; a row outside the window makes no moment; the harness kinds (`compact_file_reference`, NOT_STARTED, NO_VERDICT, INTERRUPTED) are marked, and a PreToolUse denial beside them is not; an `Exit code 1` result and a `PreToolUse:` denial that quote a harness phrase stay toolkit.
- `test_hillclimb_waste.py`: a run prints both sections with file, rows, times and cost.

#### 4. Owner line

**File**: `claude/.claude/scripts/CLAUDE.md`
**Changes**: the mechanical waste moments of a transcript: `lib/transcript_waste.py`, printed by `tools/hillclimb_waste.py`. The change note is shared with Phase 4.

### Expected On The Window

D is the lane 96962f04.
- `free -m`: a9901626 #143 to #211 and D #6341 to #6384, a poll where each gap is within 120 s.
- Re-reads: a2de9eb #129, #141, #147, #154 (compaction #99); a9901626 #113, #119, #142, #178, #210 (#85, #182); those past 20 requests are named.
- Harness: `compact_file_reference` a9901626 #91 to #95 and #188 to #192, a2de9eb #105 to #106, D #6471 and #6475; copies of the reports #6571/#6574 (#6573, #6580, #6582) and #6602/#6605 (#6604, #6618, #6620). Each report is one harness delivery moment (message row, then the notification row #6582 or #6620) whose detail names the queue rows.
- Not mechanical: `verify-prep --help` #6033/#6042 (`is_error` is false inside a chained call); the 88,000-character result, which is the `prompt_snapshot` row #6508.
- One command run three times with the same result: not mechanical. It is `merge_built_page.py --check /home/brandon/dotfiles-hillclimb-reads`, D #5976, #5982, #6319 and #6334 (results #5978, #5984, #6320, #6335): one step of four different chained calls, with four keys and four result texts.

### Success Criteria

#### Automated Verification:

- [x] **Test-verified**: the rules and the command — `python3 tests/parallel_tests.py test_transcript_waste.py test_hillclimb_waste.py`
- [x] **Lint-verified**: `bash tests/lint.sh claude/.claude/scripts/lib/transcript_waste.py claude/.claude/scripts/tools/hillclimb_waste.py tests/scripts/test_transcript_waste.py tests/scripts/test_hillclimb_waste.py`
- [x] The owner line is present: `rg -q "lib/transcript_waste.py" claude/.claude/scripts/CLAUDE.md`
- [x] **Agent-run**: `hillclimb_waste.py` on the no-window run of Phase 2, once, under the literal 6 GB cap with `/usr/bin/time -v`: exit code and peak memory are recorded. A death is reported as a failing criterion. No bound is built in code.
- [x] **Agent-run**: `hillclimb_waste.py 2969aa165e38`, with its `transcripts:` and `lines not read:` lines recorded. Each example under Expected On The Window prints, or the note names why it is not mechanical. A refused run stops and is reported.

#### Manual Verification:

- [x] **Manual-verified**: an unknown run id exits 1 and names it; in a scratch config folder, a run with one transcript deleted exits 1, names it on stderr, and prints the moments of the other.
- [x] **Manual-verified**: on a scratch transcript with two lines that do not parse, the command prints `lines not read: 2`.
- [x] **Manual-verified**: for three printed moments of that run, `hillclimb_reads.py show` of the page prints the same row numbers and times.

**Size estimate**: 480 module lines, 150 command lines, 340 test lines.

---

## Phase 4: Skill step

### Overview

A hillclimb session runs the command before its readers, takes its lines as moments, and the readers look for what it cannot see.

### Changes Required:

#### 1. The skill

**File**: `claude/.claude/skills/hillclimb/SKILL.md`
**Changes**:
- "Read the run" gets a step after step 1: run `python3 ~/.claude/scripts/tools/hillclimb_waste.py <run>`. Each line is a moment; its file, row and target stand for its quote. The main session decides whether a repeat was needed; a question about a line goes to each reader that holds pages of that transcript. The harness lines go apart. When it exits above 0, report its message and go on with the readers.
- The ban on opening transcripts by script names `hillclimb_waste.py` as its one exception.
- Brief: no line changes (block 22 of `03-decisions.md`).
- Line 27 becomes "It prints the run id, every item that has a page or is gone, a count of the rest, and the groups."

#### 2. The text test

**File**: `tests/scripts/test_hillclimb_skill_text.py`
**Changes**: `BRIEF_LINES_BY_KIND` stays; one assertion that the waste step sits between `list` and the reader launch.

#### 3. Change notes

**Files**: `docs/changes/` (one note shared with Phase 3 and the generated pages, by the main session)
**Changes**: the window result of Phase 3; that the new step and the exception had no meter run.

### Success Criteria

#### Automated Verification:

- [x] **Test-verified**: the skill text (the unchanged cases are GREEN before the change) — `python3 tests/parallel_tests.py test_hillclimb_skill_text.py`
- [x] The step is present: `rg -q "hillclimb_waste.py" claude/.claude/skills/hillclimb/SKILL.md`
- [x] **Lint-verified**: `bash tests/lint.sh tests/scripts/test_hillclimb_skill_text.py`
- [x] The test is present: `rg -q "hillclimb_waste.py" tests/scripts/test_hillclimb_skill_text.py`

#### Manual Verification:

- [x] **Manual-verified**: `rg -i -l hillclimb opencode omp` prints nothing, so there is no ported copy to patch (ran 2026-11-30: no match).

**Size estimate**: 25 skill lines, 30 test lines.

---

## Phase 5: Close pass

### Overview

`/close-branch` over the whole branch diff.

### Success Criteria

quality checks green; every reviewer finding fixed, shown wrong, or (an ask that changes a ticket AC) put to the user; the fix-diff gate passed; every acceptance criterion mapped to a test or explicitly retired; concentration counts stated; recap and smoke-test checklist delivered.

#### Automated Verification:

- [x] **Test-verified**: the touched test files pass — `python3 tests/parallel_tests.py test_stored_result.py test_transcript_pages_left_out.py test_transcript_pages.py test_run_rendering.py test_hillclimb_reads.py test_lane_sessions.py test_reader_compaction.py test_transcript_waste.py test_hillclimb_waste.py test_hillclimb_skill_text.py`
- [x] **CI-verified**: the GitHub script-tests run on the final pushed hash is green.
- [x] **Agent-run**: one reader run on the fixed window, after the close-pass fixes, at most 6 readers at once, 8 GB free first, the readers' brief naming this worktree's `hillclimb_reads.py`. A run that fails midway is reported and not restarted. Tokens after are recorded in the shared note of Phases 3 and 4 beside the baseline: 28 Sonnet readers, 2.4M fresh and 15.9M cache-read tokens.
- [x] **Agent-run**: every reviewer finding is fixed, shown wrong, or put to the owner; the fix-diff gate passed; every acceptance criterion maps to a test or is retired; concentration counts are stated; the recap is delivered.

#### Manual Verification:

- [x] N/A: `/verify-branch` runs the branch-end checks.

## Testing Strategy

Module rules are tested in the module, through its public function on row bytes. The commands get wiring tests by subprocess. Real-window proof is the Agent-run items.

## Out of Scope

`moment_price.py`, `page_groups.py` and the rules of `read_run_store.py`; judging whether a repeat was needed; a JSON output; the queue item that will call the counter over many sessions; a version key for runs.

## References

- `00-ticket.md`, `02-research.md`, `03-decisions.md`
- Base commit: 1639bf27942534dccaa357e09952ca6d239eafd1

## Plan Deviations

- Phase 2 (session, 2026-11-30): count lines print only when the count is above 0; next renders its winner for print once more; page_pass gained an include= parameter; claude/.claude/skills/hillclimb/SKILL.md:27 ("every transcript") is stale after list_text and Phase 4 must reword it to "It prints the run id, every item that has a page or is gone, a count of the rest, and the groups." No acceptance criterion changes.
- Phase 3 (session, 2026-11-30): shell path reading is split into lib/bash_opened_paths.py; peak memory was read from a resource-usage wrapper, because /usr/bin/time is not installed; a9901626 #142 is a hook denial that opened nothing and prints as a failed call; a2de9eb #129, #141, #147 and a9901626 #113 are not mechanical (the change note names why). No acceptance criterion changes.
- Phase 4 (ruling by session agent-evals-c3, 2026-11-30, AC13): no reader-brief line is reworded and the rule-meter item is retired; the brief keeps every waste kind. Block 22 of 03-decisions.md holds the ruling. The user allowed only its recording (relayed by agent-evals-c3, 2026-11-30).
