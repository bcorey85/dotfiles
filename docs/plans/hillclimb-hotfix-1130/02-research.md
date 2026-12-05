---
date: 2026-11-30
git_commit: 3801f8197bca4e8a2c29b304b790d254f9f3e93a
branch: fix/hillclimb-hotfix
topic: hillclimb read-run tools, waste listing and skill text
tags: [hillclimb, hillclimb_reads, hillclimb_waste, read_run_store, transcript_pages, page_groups, transcript_waste, skill-text, tests]
status: complete
---

# Research: hillclimb read-run tools, waste listing and skill text

All paths are repo-relative to `/home/brandon/dotfiles-hillclimb-hotfix`. `S` = `claude/.claude/scripts`.

## Findings

### Q1. Run state in `lib/read_run_store.py`

- Run folder: `script_utils.xdg_state_home() / "hillclimb-reads" / <run id>` (`S/lib/read_run_store.py:44-48`). A run id is 12 hex characters (`RUN_ID_LENGTH = 12`, `RUN_ID_PATTERN`, `:15-16`), made by `new_run_id()` = `uuid4().hex[:12]` (`:39-41`). Text that is not a run id raises `RunStoreError` (`:46-47`). `xdg_state_home` is at `S/lib/script_utils.py:1805`.
- Two files per run: `run.json` (`write_run`, atomic via `write_text_atomically`, `:63-67`; `load_run` `:70-80`) and `reads.jsonl` (`_reads_file`, `:51-52`). Module docstring: `run.json` holds transcripts, groups and frozen shared hashes; `reads.jsonl` one row per page print, per accepted quote and per lost print; no transcript text (`:1-7`).
- `load_run` stops with `RunStoreError` when the file is missing / not a JSON object, or when `items` is not a list, `groups` not a dict, or a group range is not `[item, first, last]` (`:70-96`).
- Row kinds in `reads.jsonl`:
  - `print` (`PRINT_ROW`, `:17`), written by `record_print(run_id, item, page, body, print_id, session)` (`:104-109`): fields `kind, item, page, hash` (= `text_hash(body)`), `print_id`, `session` (CLAUDE_CODE_SESSION_ID or None).
  - `quote` (`QUOTE_ROW`, `:18`), written by `record_quote(run_id, item, page, quote, body)` (`:119-123`): `kind, item, page, page_hash, offset` (= `body.find(quote)`), `length`, `hash` (of the quote). Never the quote text.
  - `lost` (`LOST_ROW`, `:25`), written by `record_lost(run_id, print_row)` (`:112-116`): `kind, item, page, print_id`.
- Print id: 16 hex (`PRINT_ID_LENGTH`, `:26`), `new_print_id()` (`:99-101`); header words `print <id>` from `print_mark` (`:30-32`), read back by `PRINT_MARK` (`:27`).
- Readers: `read_log_rows` (`:126-147`, raises `RunStoreError` on a non-JSON-object line; missing file gives `[]`), `index_rows` by (item, page) (`:150-155`), `lost_print_ids` (`:158-160`), `unlost_prints` (`:163-167`), `live_prints` (`:170-184`), `unread_reason` (`:187-212`), `counted_prints` (`:215-227`), `is_printed` (`:230-233`), `_quote_holds` (`:236-241`).
- Unread-reason constants: `NOT_PRINTED "not printed"`, `NO_QUOTE "no quote"`, `CHANGED "changed since it was read"`, `LOST "its reader compacted after it"`, `NO_TRANSCRIPT "no transcript holds its print"`, `NO_GROUP "it is in no group"` (`:19-24`).
- `unread_reason` logic (`:187-212`): no print row -> NOT_PRINTED; no print with the current body hash -> CHANGED; no live print (no `lost` row, not in `not_held`) -> NO_TRANSCRIPT if prints would be live without `not_held`, else LOST; a live print followed by a quote of the current body hash whose offset/length/hash still hold (`counted_prints`, a quote counts only if its position is after the print's) -> None (read); live print with no quote after it -> NO_QUOTE; else CHANGED.
- `run.json` keys written by `hillclimb_reads.new_run`: `run_id, scope, items, groups, shared_hashes, until, since_epoch, until_epoch, until_recorded, stored_files` (`S/tools/hillclimb_reads.py:299-301`), plus `bench` and `other_files` from `apply_file_facts` (`:129-135`).

### Q2. Pages and groups

- `lib/transcript_pages.py` (pure): `render_transcript(raw, window, shared_hashes, stored_text)` (`S/lib/transcript_pages.py:251-265`) builds one text stream and `Rendering` (`:205-236`); `page_spans(text)` (`:91-107`) cuts pages.
- Page limits: `PAGE_CHARS = 24000`, `PAGE_BYTES = 27000` (`:22-23`). A page is at most 24000 characters and 27000 UTF-8 bytes; cut after the last newline that fits, else at the limit (`:91-107`). Spans join to the whole text.
- Body vs print: `Rendering.bodies()` = `text[start:end]` per span (`:222-226`). Header, left-out lines and footer are added only in `hillclimb_reads.page_text` (`S/tools/hillclimb_reads.py:178-192`).
- Header (`:182-187`): `=== run <run> · <label> · <agent_type> · page <n> of <total> · print <print_id>` then `· rows #<first>-#<last>` when the page has rows, closed by ` ===`. On page 1 (`index == 0`) `left out: <kind>: <rows> rows, <bytes> bytes` lines follow the header (`:188-189`, `left_out_lines` `:173-175`). Body follows, a newline is added if the body lacks one (`:190-192`), then the footer line, then newline.
- Footers: `next_footer` (`:202-203`): `=== next: hillclimb_reads.py next <run> <group> --quote - (<quote_wanted>) ===`. `show_footer` (`:206-212`): `=== to count this page read: hillclimb_reads.py quote <run> <label> <page> --quote - (<quote_wanted>)` plus `; next page: ... show <run> <label> <page+1>` when not last, closed ` ===`. `show_repeat` footer (`:521-524`): `=== part <p> of <n> of ref <ref>; this print makes no page read` (+ `; next part: ...`) ` ===`.
- `quote_wanted(body)` (`:195-199`): body shorter than `QUOTE_MIN_CHARS` -> "the whole body of this page"; else "an exact quote of at least 30 characters from the body of this page". `QUOTE_MIN_CHARS = 30` (`S/lib/transcript_pages.py:28`).
- Text escaping before output: `emit` -> `transcript_pages.escape_text` (`S/tools/hillclimb_reads.py:140-153`). Image data prints as media type and size; rows of `LEFT_OUT_TRANSPORT_KINDS` / `LEFT_OUT_ATTACHMENTS` are counted in `left_out` (`transcript_pages.py:3-6, 37-40`). A repeated block of >= `REPEAT_MIN_CHARS = 400` prints as a pointer (`:24`); `SHARED_MIN_TRANSCRIPTS = 5` (`:25`). Page-number slots in pointers have fixed width `PAGE_SLOT_WIDTH = 5` (`:29`, `:251-265`).
- `lib/page_groups.py` (pure): `MAX_GROUP_PAGES = 8`, `MAX_GROUP_CHARS = 180000` (`S/lib/page_groups.py:10-11`), whichever is reached first (`_fits_one_group` `:57-59`). Kinds `shared`, `t` (top-level), `s` (other), in that order (`:12-15`); group names are kind prefix + number (`_next_name` `:96-99`). `add_groups(groups, items)` keeps existing groups unchanged and packs uncovered pages into new groups (`:45-54`); `_packs` (`:71-82`), `_ranges_of` (`:85-93`). `covered_pages` (`:27-33`), `group_of_page` (`:36-42`, `NO_GROUP_NAME = "none"` `:16`). Item pages input: `ItemPages(item, kind, page_chars)` (`:19-24`).

### Q3. `cmd_next` (`S/tools/hillclimb_reads.py:457-486`)

- Loads the run; unknown group -> `StopError` (exit 1) (`:458-460`). Reads the quote through `read_quote` (`:370-377`; `-` reads stdin less one trailing newline; None when not given). Reads log rows, looks up readers (`reader_verdicts` `:389-393`, `reader_compaction.look_up`), computes `not_held` (print ids whose verdict is `NO_TRANSCRIPT_HOLDS`, `:396-398`), builds the group's `GroupPage`s (`group_pages` `:423-439`).
- Loop (`:466-485`): re-read rows; `next_target` (`:442-454`) returns the first page in group order whose `unread_reason` is `NO_QUOTE` (a printed page waiting for a quote), else the first page with any other reason; None when all read.
  - None -> prints `group <g> is done: every page was printed and quoted` via `emit_result`; return DONE (0), or STOPPED (1) if stdout write failed (`:469-470`, `:156-161`).
  - Target not printed (`is_printed` false, `:473`): a supplied quote -> `StopError("no printed page waits for a quote; run `next` without --quote first")` (exit 1); else `print_and_record` and return its code (0 on success, 1 if stdout failed, nothing recorded) (`:473-477`, `:215-225`).
  - Target printed: `transcript_pages.check_quote(body, quote)` (`:478`). On a problem, prints the page again with the prefix `NEEDS A QUOTE for page <n> of <label>: <problem>. The page again:\n` as a new print (new print id, new `print` row recorded), and returns STOPPED (1) regardless of the print's result (`:479-484`).
  - Quote valid: `record_quote` (`:485`), quote set to None, loop continues to the next target; so a good quote for page N followed by an unprinted page N+1 prints N+1 in the same call and returns 0 (`:485-486`).
- A page counts as read when a `print` row with the current body hash has no `lost` row and is not in `not_held`, and a later-positioned `quote` row of the current body hash whose offset/length/hash still hold exists (`read_run_store.unread_reason`/`counted_prints`, `S/lib/read_run_store.py:187-227`). A print is recorded only after stdout flushed (`print_and_record` `:215-225`).
- Exit codes: `DONE = 0`, `STOPPED = 1` (`:41-42`); `main` returns the verb's code, `StopError`/`RunStoreError` print `hillclimb_reads.py: <message>` on stderr and return 1 (`:786-796`); `UsageError` goes through `parser.error` (exit 2) (`:49-50, 791-792`).
- Test coverage of the walk: `tests/scripts/test_hillclimb_reads.py:410-423` (`test_next_needs_quote_then_done`: quotes `""`, `"short"`, a not-on-page text and a header line each return 1 with the page printed again; stdin quote then returns 0 with "is done").

### Q4. Quote validation

- One function: `transcript_pages.check_quote(body, quote)` (`S/lib/transcript_pages.py:110-125`). `body` is the page body, i.e. `rendering.bodies()[index]` (`S/tools/hillclimb_reads.py:471, 549, 556-558`), excluding header, left-out lines and footer.
  - `quote is None` -> "no quote given".
  - body shorter than 30 chars: valid only when quote equals the body or the body less its final newline; else "the page body is N characters, so the quote must be the whole body".
  - empty quote -> "no quote given".
  - quote shorter than 30 -> "the quote is N characters; at least 30 are needed".
  - quote not a substring of body -> "the quote is not an exact substring of the page body (headers and footers are not body)".
  - else None.
- Used by `cmd_next` (`:478`) and `cmd_quote` (`:557-559`, refusal -> `StopError("quote refused for page <n>: <problem>")`). The recorded quote row stores offset (first `body.find`), length and hash (`read_run_store.py:119-123`); `_quote_holds` re-hashes `body[offset:offset+length]` (`:236-241`).
- The skill reader brief asks for "at least 40 characters" (`claude/.claude/skills/hillclimb/SKILL.md:40`); `QUOTE_MIN_CHARS` is 30, and footers print 30 (`quote_wanted`).

### Q5. Verbs, `check`, exit codes

- Verbs (`VERBS`, `S/tools/hillclimb_reads.py:783`; parser `:756-780`): `list [sessions...] [--since] [--until] [--run]`, `next <run> <group> [--quote]`, `show <run> <target> [rest...]`, `quote <run> <transcript> <page:int> --quote (required)`, `check <run>`.
- `list` (`cmd_list` `:331-347`): `--run` with sessions/--since/--until -> `UsageError` (exit 2). `--run`: reloads, rediscovers, adds new items, `settle(freeze_shared=False)`. Else `new_run` (validates ids with `SESSION_ID_PATTERN` `[A-Za-z0-9_-]+`, `:39, 93-104`; no id uses `CLAUDE_CODE_SESSION_ID` plus lane sessions via `lane_sessions.lane_sessions`; session with no transcript, `--since` after window end -> StopError), `settle(freeze_shared=True)`, `require_pages` (stops with no state written when no row holds text, `:313-328`), writes `run.json`, prints `list_text` (`:242-269`): `run <id>`, optional `--until` line, `transcripts: N`, one line per item (`item_line` `:272-283`: `<n>. <session> <label> <agent_type> <first>..<last> <chars> chars <pages> pages group <names|->`, or `... GONE`), left-out totals, `bench children not read: N, B bytes`, count lines, `note:` lines, `group <name>: <pages> pages, items <n>`.
- `show` (`cmd_show` `:497-508`): `<run> <transcript> <page>` prints one page and records a print; with a target that names no transcript, `show_repeat` prints a ref in parts (`:511-525`; footer says it makes no page read; entry item `ref:<ref>`, kind `repeat`). Bad page argument -> `UsageError`.
- `quote` (`cmd_quote` `:545-561`): page must be printed as it renders now (else StopError "was not printed as it renders now; `show` it first"); `check_quote` refusal -> StopError; success records quote and prints `quote accepted for page <n> of <label>`.
- `check` (`cmd_check` `:702-732`): loads run; rediscovers (`discover`), finds new transcripts (`new_transcript_entries`, `new_items_with_rows`), applies file facts, `look_up_readers` (appends one `lost` row for each unlost print whose verdict is `LOST`, `:623-633`), re-renders each known item one at a time (`run_rendering.page_pass`) and judges each page by `unread_reason`, with `NO_GROUP` for pages beyond the group-covered range (`page_reason` `:592-597`). Items gone from disk give a problem line `<label> (<agent_type>): gone from the disk since it was listed` (`:655-657`). New items give `<label> (<agent_type>): new since the run's list; `list --run <id>` adds it` (`new_line` `:735-738`). Also "the run has no page to read" when no problems and zero total pages (`:725-726`).
  - Failure output (`check_text` `:687-699`): `INCOMPLETE: read R of T transcripts, P of N pages`, then `note:` lines (discovery notes, and the not-looked-up line from `reader_compaction.not_looked_up_line`), then problem lines (`unread_line` `:741-751`: `<label> (<agent_type>): unread pages a,b (group g): <reason>; ...`), then `bench children not read: N, B bytes`. Exit 1.
  - Success output: `read R of T transcripts, P of N pages, every read page quoted`, notes, bench line. Exit 0 (when stdout write works).
  - `check` has side effects: appends `lost` rows (`:623-633`) and does not write `run.json` (apply_file_facts mutates the in-memory dict only).
- Exit codes: 0 `DONE`; 1 `STOPPED` (StopError, RunStoreError, `check` with problems, `next` needing a quote, stdout unwritable); 2 argparse/`UsageError` (module docstring `:13-14`, `main` `:786-796`).

### Q6. `tools/hillclimb_waste.py` over `lib/transcript_waste.py`

- CLI: `hillclimb_waste.py <run>` (`S/tools/hillclimb_waste.py:101-117`). Loads the run through `read_run_store.load_run`; `RunStoreError` -> stderr, exit 1. `scan_run` (`:65-85`) goes over `run_rendering.transcript_entries(run)`, calls `transcript_waste.transcript_moments(Path(entry["path"]), run_rendering.run_window(run))` per transcript; `OSError` adds a `label: error` to `unreadable`; counts `unread_lines`, `unread_steps`, opened / not opened.
- Output (`waste_report_lines` `:88-98`): heading `Toolkit and model`, its lines; heading `Harness`, its lines; `moments: N (H harness-caused)`; `transcripts: R read, N not opened: last written before the window`; `lines not read: N` and `shell steps not read: N` only when non-zero. Escaped with `transcript_pages.escape_text`. Unreadable transcripts print `hillclimb_waste.py: cannot read ...` on stderr and exit is 1 after printing everything; else 0 (`:112-117`). Bad command line: argparse exit 2.
- Moment line (`moment_line` `:32-45`): `<kind> | <label> | #<first row>,#<last row> <first_time>..<last_time> | <tool: target or target> | <detail> | item ~<chars//4> tokens (chars/4), request <sum of usage values> input tokens (usage)` or `request: not read`. Target is one-lined to `TARGET_CHARS = 120`. Within a section sorted by largest `item_chars` first, then first row (`section_lines` `:48-51`). Harness section = moments with `harness` True.
- Kinds (`S/lib/transcript_waste.py:24-34`) and details (`_Reader`, `:450-539`):
  - `repeat` (`:457`): `<n> calls, one result` (plus `between` text). Runs: `repeat_runs`/`_equal_runs` (`:212-229`) — two or more neighbouring calls of one key (`call_key`: tool + canonical JSON input without `description`, `timeout`, `:109-112`) and one result hash, no error, not sleep, not polled; Edit/Write calls do not break a run of another call; write calls make their own runs.
  - `poll` (`:450, 453`): `<n> calls, the result changed` (`poll_runs` `:181-201`: one key, >= `POLL_MIN_CALLS = 3`, each within `POLL_GAP_SECONDS = 120`, no write between, > 1 distinct result) and `a sleep step`.
  - `failed` (`:461`): `<count><error label>; <retry text>` from `failed_chains` (`:232-251`) and `_retry_text` (`:254-260`: `no retry`, `retry at #<row> has no result`, `retry at #<row> failed|succeeded`). Error labels from `classify_error` (`:85-106`): `exit <n>`, `hook denial`, `classifier denial`, `rule denial`, `tool error`, `file too large`, `other` (all `FAILED`).
  - Harness kinds `not started`, `no verdict`, `interrupted` (`HARNESS_RESULT_KINDS` `:34`), emitted with `harness=True` (`:464`).
  - `oversized` (`:466`): `<n> characters, not stored`; threshold `OVERSIZED_CHARS = 20000` and not a stored result (`:390`, uses `stored_result.is_stored_result`).
  - `re-read` (`:471`): `opened before the compaction at #<row>, <n> requests after it: <reopened>`, within `REREAD_REQUESTS = 20` (`:38`; bound check in `_Reader`).
  - `delivery` (`:516` not harness: `the same report <n> times` with notification rows; `:527` harness: `a report and its notification`).
  - `compact file reference` (`:539`, harness): `<n> files listed again after a compaction`.
- `Moment` fields (`:48-60`): `kind, harness, rows, first_time, last_time, tool, target, detail, item_chars, request_usage`. `Scan` (`:63-70`): `moments, opened, unread_lines, unread_steps`. `transcript_moments(transcript_path, window)` at `:596`.
- Test: `tests/scripts/test_hillclimb_waste.py` (see Q10).

### Q7. `claude/.claude/skills/hillclimb/SKILL.md` (194 lines)

- Frontmatter `name, description, disable-model-invocation: true, allowed-tools` (`:1-6`). Sections in order: Input (`:16`), Read the run (`:25`), Reader brief (a ````text fence `:35-78`), Find the moments (`:80`), Read the environment (`:106`), Place each fix (`:113`, with a Moment/Fix table `:117-131` and the cut rule `:133-136`), Before you report (`:138`), Queue (`:142`), Report (`:181`).
- Read the run (`:27-33`): step 1 `hillclimb_reads.py list`; step 2 `hillclimb_waste.py <run>` ("Each line is a moment... Keep the harness lines apart. When it exits above 0, report its message and go on"); step 3 one `general-purpose` agent, `model: sonnet`, per group, up to 6 at a time, brief whole; step 4 `check`, new readers for unread groups, `list --run` for new items; step 5 done when `check` exits 0, incomplete if still 1 after one round. Line 33: never open a transcript yourself except via `hillclimb_waste.py`; ask the reader with `SendMessage`.
- Reader brief (`:37-77`): reads one group with `next <run> <group>`; "exact quote ... as one unbroken string of at least 40 characters" (`:40`) with a stdin heredoc `QUOTE_END` form (`:42-44`); `Waste, where tokens, calls or time bought nothing:` list of 11 bullets (`:50-62`); `Defects, where the work is wrong or its report is:` list of 6 bullets (`:64-71`); return format line `<waste or defect> | <transcript file> | page <n> #<row> <time>..<time> | <function, file, test or command> | <what went wrong, and what it cost> | "<short exact quote>"` (`:75`); end line `group <group>: done` or `group <group>: stopped at page <n>: <reason>` (`:77`).
- Find the moments (`:80-104`): take every moment readers returned; "Waste of any sort comes first" list of 11 bullets (`:86-96`); then other moments (defects first, then 3 bullets `:100-102`); each moment carries file, row, short quote (`:104`).
- Read the environment (`:106-111`): two bullets: checks (`settings.json` hooks, `scripts/gates/`, toolkit tests); "The toolkit steering files the session loaded: the global CLAUDE.md, `rules/*.md`, the toolkit skills and agents that ran. Count their lines. In any file over 150 lines, list the lines a check or a reviewer rule could hold, and the no-ops." (`:111`).
- Queue item template (`:167-177`): `python3 ~/agent-evals/bin/build_queue.py new "<title...>" --by <model>/main --kind <chore|method|live-edit> --source <path> --components <ids> --description "<one sentence...>" --body - <<'EOF'` with body `## Context\n<the moment and what it cost>\n\n## Done when\n<the check that fails before and passes after>`. Preceded by `prior` run (`:140`), selection rules (`:146-159`), pricing (`:161-165`). Line 179: work-machine rule.
- Report (`:181-194`): first line = first line `check` printed; waste check: one line per waste kind in `## Find the moments` (`:185`); log sections `Queued` (at most 7; ordering), `Raised`, `Skipped`, `Project repo` (`:189-192`); environment findings cite file and line (`:194`).
- Text stated in more than one place:
  - Waste kinds: the main list (`:86-96`) and the reader brief waste list (`:50-62`). Three lines are verbatim in both: wrong-owner (`:59` and `:93`), needless stop (`:61` and `:95`), user correction (`:62` and `:96`); the model-or-context line differs slightly (`:60` vs `:94`). `tests/scripts/test_hillclimb_skill_text.py:15-47` maps each main-list kind to its brief lines and fails on a new kind.
  - Report line `:185` refers to the kinds in `## Find the moments`.
  - "Never open a transcript"/hillclimb_waste exception: `:28` and `:33`.
  - "Quote" length: `at least 40 characters` (`:40`) vs `QUOTE_MIN_CHARS = 30` in code (Q4).
  - The 150-line threshold: `:111`; also `LINE_LIMIT = 150` in `S/gates/claudemd_linecount.py:14`.
  - The queue-item fields (`Context`, `Done when`) here and in `NEW_ITEM_BODY` in `~/agent-evals/bin/build_queue.py:306` (see Q11).
  - Row-time pricing instruction `:164` and the brief's return format `:75` (both name row times).

### Q8. Locating and counting steering files

- The skill gives no locating mechanism: `:111` says to count the lines of the global CLAUDE.md, `rules/*.md`, and the toolkit skills and agents that ran. It does not name a script for it. Step 33 forbids the main session to open transcripts directly.
- No helper in `claude/.claude/scripts` or `claude/.claude/skills` matched `InstructionsLoaded`, `nested_memory`, or "loaded files" (searched with the exclude glob).
- How transcripts record loaded files: `transcript_pages.py` renders `attachment` rows through `_attachment` (`S/lib/transcript_pages.py:576-599`); `LEFT_OUT_ATTACHMENTS = ("prompt_snapshot", "deferred_tools_record")` are only counted (`:40, 686-695`). `~/agent-evals/bin/work_live_census.py:2760` treats attachment types `nested_memory`, `instructions`, `session_context`, `output_style_instructions` as "instructions" (outside this repo).
- Existing line counters:
  - `line_count(file_path)` -> count of newline bytes, 0 on unreadable (`S/gates/claudemd_linecount.py:18-28`); `LINE_LIMIT = 150` (`:14`); hook warns on edited CLAUDE.md > 150 (`:31-43`).
  - `~/agent-evals/bin/rule_meter_instructions.py`: an `InstructionsLoaded` hook log (`settings_for_run` `:~50-58`, `instructions_log_path`, `loaded_paths(log)` `:62`, `check_instructions(tree, log_path)`), for meter runs, not for hillclimb runs.
  - `claude/.claude/scripts/tools/claude-doctor.sh:186-202` scans `rules/*.md` and counts files with `wc -l` of `ls`.
  - `script_utils.one_line` (`S/lib/script_utils.py:1036`) trims text; not a counter.

### Q9. `lib/run_transcripts.py`, `lib/lane_sessions.py`, stored results

- `run_transcripts.py` (351 lines) exports: constants `HEAD_BYTES, TOP_LEVEL, UNKNOWN_AGENT_TYPE, DERIVED_FROM, SUBPROCESS, FORK, TOOL_RESULTS, WORKER_TITLE_START = "child of "` (`:21-29`); NamedTuples `Transcript(path, session_id, agent_type, top_level)` (`:32`), `StoredResult(path, session_id, project, name)` (`:41`), `Child(session_id, path, parents, title, setting)` (`:50`); dataclass `RunFiles(transcripts, stored, other_files, bench_count, bench_bytes)` (`:60`); functions `every_transcript_of(session_id)` (`:70`), `nested_agent_type` (`:84`), `stored_results(session_id)` (`:93`), `stored_file_paths(session_id, name)` (`:103`), `other_files` (`:118`), `head_rows` (`:129`), `HeadCache.rows` (`:151-157`), `read_child` (`:167`), `child_of_rows` (`:175`), `derived_parents` (`:191`), `fork_parents` (`:201`), `whole_file_fork_parents` (`:209`), `title_bracket` (`:217`), `worker_agent_type` (`:223`), `is_worker` (`:229`), `file_size_or_zero` (`:234`), `file_mtime_or_zero` (`:242`), `written_before(file, epoch)` (`:250`), `subprocess_children` (`:260`), `top_level_files` (`:273`), `first_row_epoch` (`:278`), `cutoff_epoch` (`:293`), `workers_and_bench(session_ids, heads, since_epoch)` (`:306`, workers found transitively; bench = subprocess children that are not workers), `collect_run_files(session_ids, heads, since_epoch)` (`:325-344`), `_unique` (`:347`). Workers: subprocess child whose `custom-title` starts `child of ` (docstring `:6-8`).
- `lane_sessions.py` (330 lines): `lane_sessions(session_id, heads, until_epoch=None, since_epoch=None)` -> `LaneScan` (`:47`; fields at `:40`, `.sessions`, `.notes`, `.branches_without_session` used by `hillclimb_reads.resolve_sessions` `:78-90`); `LaneBranchError` (`:30`), `LaneCall` (`:34`), `call_branch(arguments, row_number)` (`:198`), internal `_HeadTable` (`:232`). Constants `LAUNCHER = "herdr-worktree"`, `BRANCH_SEARCH_BYTES = 4 MiB` (`:24, 27`). Sources: lane entries whose `orchestrator` is the session (`lane_entries.all_entries`), and `herdr-worktree` calls in the session's transcript (docstring `:1-14`).
- Stored results: `lib/stored_result.py` (101 lines): `PERSISTED_TAG`, `ARTIFACT_LINE`, `STORED_NAME`, `STORED_HEADER` (`:7-10`); `is_inside_tool_results(name)` (`:13`), `stored_name_of_text(text)` (`:19`), `is_stored_text(text)` (`:41`), `persisted_output_path(record)` (`:46`), `is_stored_result(record, text)` (`:55`), `stored_names(record)` (`:62`), `result_texts(record)` (`:77`), `result_part_text(part)` (`:85`), `block_result_texts(content)` (`:94`).
- Importers of `stored_result` in `claude/.claude` Python: `lib/transcript_waste.py` (oversized check `:390`), `lib/transcript_pages.py` (named stored files; renders stored text through the `stored_text(name)` callback). Run-level reading of stored files: `run_rendering.stored_reader(session)` (`S/lib/run_rendering.py:101`) and `read_stored_text(stored_path)` (`:116`); `run_transcripts.stored_results`/`stored_file_paths` list the files; `hillclimb_reads.apply_file_facts` saves them as `run["stored_files"]` (`:129-135`).
- Other `run_rendering.py` functions: `summarize` (`:48`), `is_stale` (`:59`), `counts_as_transcript` (`:64`), `transcript_entries` (`:70`), `run_window` (`:74`), `counted_transcripts` (`:78`), `set_labels` (`:83`), `entry_label` (`:92`), `render_transcript_entry` (`:124`), `iter_transcripts` (`:138`), `shared_text` (`:149`), `render_one` (`:166`), `iter_others` (`:177`), `hash_pass` (`:185`), `add_shared_items` (`:198`), `add_unnamed_stored` (`:209`), `page_pass` (`:222`), `settle` (`:240`), `assign_groups` (`:271`), `item_groups` (`:286`).
- Waste-side reading of tool results: `transcript_waste._result_text` (`:577`), `_result_hash_source` (`:583`) (result text kept as hash and length).

### Q10. Tests

- Files (all under `tests/scripts/`): `test_hillclimb_reads.py` (1053 lines), `test_hillclimb_waste.py` (141), `test_hillclimb_skill_text.py` (75), `test_read_run_store.py` (154), `test_transcript_waste.py` (386), `test_transcript_pages.py`, `test_transcript_pages_left_out.py`, `test_page_groups.py`, `test_run_rendering.py`, `test_run_transcripts.py`, `test_lane_sessions.py`, `test_stored_result.py`, `test_reader_compaction.py`.
- Script path: `SCRIPT = pathlib.Path(os.environ.get("HILLCLIMB_READS_PATH") or TOOLS_DIR / "hillclimb_reads.py")` (`test_hillclimb_reads.py:13`); `HILLCLIMB_WASTE_PATH` for waste (`test_hillclimb_waste.py:13`). `TOOLS_DIR`, `LIB_DIR`, `CLAUDE_DIR` come from `tests/scripts/toolkit_paths.py:11-24` (`CLAUDE_DIR` honours `TOOLKIT_CLAUDE_DIR`). The skill-text test reads `toolkit_paths.CLAUDE_DIR / "skills" / "hillclimb" / "SKILL.md"` (`test_hillclimb_skill_text.py:13`).
- Reads fixtures (`test_hillclimb_reads.py`): constants `SESSION`, `OTHER`, `LANE_ONE`, `LANE_TWO`, `BENCH`, `LONG_LINE`, `CHANGED_LINE`, `SUB_LINE`, `EARLY`, `PERSISTED` (`:14-28`); helpers `load_script_module` (`:31`), `stamp_at` (`:38`), `session_id` (`:42`), `user_row` (`:47`), `assistant_row` (`:51`), `result_row` (`:56`), `call_row` (`:62`), `lane_row` (`:67`), `append_row` (`:72`), `child_rows` (`:77`). `HillclimbReadsCase.setUp` (`:86-95`) makes a temp dir with `config/projects/-proj` and `state`, env `CLAUDE_CONFIG_DIR` and `XDG_STATE_HOME`, pops `CLAUDE_CODE_SESSION_ID`; methods `write` (`:97`), `run_script` (subprocess, 60 s timeout, `:104`), `start` (`:108`), `run_dir`, `state_rows`, `project_files`, `page_total`, `big_rows` (`:129`), `read_all_pages` (`:132`). Tests drive the real command through subprocess and assert returncode, stdout, stderr and `reads.jsonl` rows. Tests for check: `test_check_walk` (`:516`), `test_check_with_several_groups_names_the_group_not_read` (`:945`), `test_a_page_in_no_group_is_unread_with_that_reason` (`:919`); for quote reprints: `test_next_needs_quote_then_done` (`:410`), `test_quote_is_refused_before_a_print_and_for_a_bad_quote` (`:435`), `test_a_page_rewritten_then_reprinted_needs_a_new_quote` (`:928`), `test_next_footer_asks_for_the_whole_body_of_a_short_page` (`:881`), `test_help_states_what_a_read_shows` (`:1035`), `test_state_holds_hashes_and_offsets_never_text` (`:1019`).
- Waste fixtures (`test_hillclimb_waste.py`): `row(kind, second, content)` (`:19`), `call_rows(call_id, second, command, usage)` (`:24`), `make_run(files, since_epoch)` (writes `run.json` under `state/hillclimb-reads/0123456789ab`, `:44-50`), `run_script(run_id)` (`:52-54`); `RUN_ID = "0123456789ab"` (`:14`). First test builds repeat and compact-file-reference rows and asserts lines (`:56-`).
- Skill-text test (`test_hillclimb_skill_text.py`): `BRIEF_FENCE` splits the skill at the ```` ````text ```` fence and asserts exactly 3 parts (`:14, 54-56`); `bullets_after(text, heading_start)` (`:46-51`); `BRIEF_LINES_BY_KIND` maps each main-list kind to brief lines (`:19-44`); tests `test_every_main_waste_kind_has_a_line_here`, `test_the_reader_brief_lists_exactly_the_mapped_waste_kinds`, `test_the_waste_step_sits_between_list_and_the_reader_launch` (`:58-72`; asserts order of `hillclimb_reads.py list`, `hillclimb_waste.py`, `Launch one `general-purpose``). The file is listed in `tests/changed_scope.py:30` (`PROMPT_READING_TESTS`).
- Another skill-text test: `tests/scripts/test_code_skill_text.py`.

### Q11. `~/agent-evals/CLAUDE.md` on queue items; other templates

- Queue items: `build_queue.py new` writes under `queue/` (open work item); claim with `build_queue.py claim <slug>`, close with `set <slug> --status done --outcome <finding stem>` or `--status dropped --outcome "<reason>"`; "When you decide on an action and do not finish it in the session, add it with `build_queue.py new`" (`~/agent-evals/CLAUDE.md`, sections "Never sit idle" and the OKF list). Hotfix items: `build_queue.py set <slug> --hotfix "<reason>"` only for a defect that loses work, writes a wrong record, or ships unseen. `python3 bin/build_queue.py prior "<idea>"` before offering or queueing an idea; read every `same idea` and `built` match.
- "Done when" (section "Tests are not free"): "A queue item's "Done when" names a check that shows the result. It never asks for a new test by default."; test bar: only for a bug a person will likely hit in normal use that loses work, writes a wrong record, crashes or ships a defect unseen, and that no existing test catches.
- "Every queued addition names in its body what it lets the toolkit delete, or says "nothing"." ("Deletion is a priority"). "A cut needs a work-log count" (same section).
- Triage (section "Triage every toolkit defect report"): fix now / batch / skip rules; "Judge it by normal daily work: one or two sessions, one ticket each."
- Queue body default: `NEW_ITEM_BODY = "## Context\n\n## Done when\n\n"` (`~/agent-evals/bin/build_queue.py:306`); `--body` help "the item's markdown body (## Context, ## Done when); with --description it writes a filled item" (`:1155`). `claude/.claude/scripts/lib/queue_ticket_text.py:13` has `TICKET_CRITERIA_HEADING = "## Done when"`; `lib/plan_format.py:1229-1232, 1401-1402` reads `Done when` as criteria heading (prose paragraphs allowed there).
- Templates elsewhere in the toolkit: the only `build_queue.py new` text under `claude/.claude` are `claude/.claude/CLAUDE.md:22` (prose instruction, no body template) and the hillclimb SKILL.md `:167-177`. Other uses of "Done when" in skills are step-end checks, not queue templates: `claude/.claude/skills/toolkit-writing/SKILL.md:24, 35`, `skills/debug/SKILL.md:26, 41`, `skills/drive/SKILL.md:15`.

### Q12. Rules binding edits

From `docs/toolkit-script-rules.md` (files under `claude/.claude/scripts/` and `skills/*/scripts/`):
- snake_case file/function names, `bash tests/lint.sh <changed .py files>` must pass before hand-over.
- Read the real inputs first; one grammar with loud failures (stop with file, line, expected form, exit non-zero); give each format a `check`.
- Before changing a script's output, exit code or arguments, search the toolkit for every caller (skills, agents, hooks, other scripts, `settings.json`).
- Size: add code for a defect only when a session hit it or it fires on every run; search `lib/` and other scripts for a helper before writing one; no new verb/route/state field in a script over 1000 lines; report real diff size if over 2x an estimate.
- Tests: in `tests/scripts/test_<script>.py`, script path from one env var defaulting to the tree's script; run a changed test file with `python3 tests/parallel_tests.py <test file name>`, never `python3 -m unittest` alone; test bar as in Q11; test the command a caller runs, not a private helper or message wording; before hand-over run the tests the Quality check names (one script change = its own test file).

From `claude/.claude/scripts/CLAUDE.md` (owners; each fact has one owner):
- `lib/transcript_pages.py` owns page text, escape and hash; `tools/hillclimb_reads.py` over `lib/read_run_store.py` (run state, print and `lost` rows) owns which pages were printed and quoted; `lib/page_groups.py` page ranges of groups (8 pages or 180,000 characters); `lib/reader_compaction.py`; `lib/run_transcripts.py` (and `run_transcripts.written_before`); `lib/run_rendering.py`; `lib/lane_sessions.py` (CLAUDE.md `scripts` line 52).
- `lib/transcript_waste.py` owns the waste moments, printed by `tools/hillclimb_waste.py`; `lib/bash_opened_paths.py` (`bash_opened_paths`) owns files opened by reader steps of a Bash command (line 53).
- `lib/stored_result.py` owns stored-result tests; never test the `<persisted-output>` tag or header another way.
- Data between steps: steps pass JSON; never regex over another script's output; a new status/result is a named constant in its owner.
- State writes in one atomic step (`write_text_atomically`), once per run; tests under `tests/scripts/` with paths from `tests/scripts/toolkit_paths.py`.
- Search first: `rg` the fact's name before adding a parser, rule, status, store or classifier.

From repo `CLAUDE.md`:
- "No rationale in agent/skill bodies": every line under `claude/.claude/agents/` and `claude/.claude/skills/` states the rule, no measurements, counts, dates, "retired because"; no persuasion, no restating what a capable model does unprompted, no second phrasing of a rule already stated in the same file.
- Toolkit-edit propagation sweep before claiming done on a change to an agent/skill under `claude/.claude/`: (1) `grep -r` the changed tag/field/section name across the repo and update every consumer; (2) patch the ported copy in `opencode/.config/opencode/agents/` or state it is skipped; (3) check inheriting variants. No `hillclimb` match exists under `opencode/` (searched with the exclude glob).
- Quality check: run the changed script's test file plus `bash tests/lint.sh` on changed files; full suite only when asked or when shared `lib/` behavior changes or several scripts are touched. Land with `merge_gate.py`.
- Consumers of the hillclimb names found by `rg -l hillclimb`: `tests/scripts/test_hillclimb_{waste,skill_text,reads}.py`, `tests/scripts/test_run_rendering.py`, `tests/changed_scope.py`, `claude/.claude/scripts/CLAUDE.md`, `claude/.claude/scripts/tools/moment_price.py`, `claude/.claude/scripts/lib/{run_rendering,reader_compaction,read_run_store,page_groups}.py`, `docs/improvement-loop.md`, `docs/changes/{changelog,fixes-by-script,what-worked,ruled-out}.md` and `docs/changes/notes/*hillclimb*`.
- Global CLAUDE.md `claude/.claude/CLAUDE.md:22` (queue instruction) and `~/agent-evals/CLAUDE.md` also bind queue-item text.

## Dormant scaffolding

- `read_run_store.print_mark` / `PRINT_MARK` (`S/lib/read_run_store.py:27, 30-32`): `print_mark` used by `page_text` (`S/tools/hillclimb_reads.py:183`); `PRINT_MARK` is read by `reader_compaction` (not opened here; not verified).
- `read_run_store.print` rows' `session` field is written (`:104-109`) and not read in `read_run_store.py` or `hillclimb_reads.py`.
- `run.json` field `scope["current"]` and `until_recorded` are read (`hillclimb_reads.py:303-308, 246`); `run["other_files"]` read in `count_lines` (`:236`).
- Module-level `HELP_NOTE`, `SESSION_ENV`, `SCRIPT`, `DONE`, `STOPPED` in `hillclimb_reads.py` are all used inside the file.
- `show_repeat` records a print row for item `ref:<ref>` (`:520, 525`); no `quote` verb path accepts it (quote needs a transcript), and `check` never looks up `ref:` items.
- `transcript_waste.Scan` has the default `unread_steps = 0` (`:70`); `hillclimb_waste` reads it (`:79`).
- SKILL.md `Report` line `:185` names "the waste kinds in `## Find the moments`", with no script producing the per-kind line.

## Code References

- `claude/.claude/scripts/tools/hillclimb_reads.py:457-486` — `cmd_next`
- `claude/.claude/scripts/tools/hillclimb_reads.py:545-561` — `cmd_quote`
- `claude/.claude/scripts/tools/hillclimb_reads.py:702-732` — `cmd_check`
- `claude/.claude/scripts/tools/hillclimb_reads.py:687-699` — `check_text` (INCOMPLETE / done lines)
- `claude/.claude/scripts/tools/hillclimb_reads.py:178-212` — `page_text`, footers
- `claude/.claude/scripts/tools/hillclimb_reads.py:756-796` — parser, VERBS, `main`
- `claude/.claude/scripts/lib/read_run_store.py:187-227` — `unread_reason`, `counted_prints`
- `claude/.claude/scripts/lib/transcript_pages.py:22-31, 91-125` — page/quote limits, `page_spans`, `check_quote`
- `claude/.claude/scripts/lib/page_groups.py:10-11, 45-54` — group limits, `add_groups`
- `claude/.claude/scripts/tools/hillclimb_waste.py:32-98` — moment line and report
- `claude/.claude/scripts/lib/transcript_waste.py:24-45, 450-539` — kinds, thresholds, moment emission
- `claude/.claude/skills/hillclimb/SKILL.md:35-78, 80-104, 106-111, 167-177, 181-194` — brief, moments, environment, queue template, report
- `tests/scripts/test_hillclimb_skill_text.py:19-72` — skill-text mapping and tests
- `tests/scripts/test_hillclimb_reads.py:85-142` — fixture class
- `tests/scripts/test_hillclimb_waste.py:19-54` — waste fixtures
- `~/agent-evals/bin/build_queue.py:306` — `NEW_ITEM_BODY`

## Patterns Found

- State holds hashes, offsets, ids; never transcript text (`read_run_store.py:1-7`; test `test_state_holds_hashes_and_offsets_never_text`).
- Print is recorded only after stdout flush succeeded (`print_and_record`).
- A page is read only by print row + later valid quote row; `lost` rows are appended by `check` (`look_up_readers`) and read by `unread_reason`.
- Loud stops: `StopError`/`RunStoreError` -> stderr `hillclimb_reads.py: <msg>`, exit 1; usage -> exit 2.
- Pure lib modules (`transcript_pages`, `page_groups`) with the command (`tools/`) doing file and stdout work.
- Tests run the script by subprocess with a temp `CLAUDE_CONFIG_DIR` and `XDG_STATE_HOME`; script path from an env var.
- Skill text is checked by a test that parses bullets after fixed heading text and a ````text fence.
- Waste lines are sorted by item size desc then first row; harness-caused moments are in their own section.

## Reuse Inventory

- `check_quote(body, quote) -> None|str` — `S/lib/transcript_pages.py:110` — the one quote test.
- `escape_text(text, undecodable=False) -> str` — `S/lib/transcript_pages.py:55` — control-character escape.
- `text_hash(text) -> hex` — `:71`; `utf8_size(text) -> int` — `:76`; `ref_of(digest) -> str` — `:81`; `shared_item_id(digest)` — `:86`.
- `page_spans(text) -> [(start,end)]` — `:91`; `plain_rendering(text, undecodable=False) -> Rendering` — `:239`; `render_transcript(raw, window, shared_hashes, stored_text) -> Rendering` — `:251`; `Rendering.bodies()`, `Rendering.row_span(i)` — `:222, 228`; `Window.holds(epoch)` — `:191`.
- `new_run_id()`, `run_dir(run_id)`, `write_run`, `load_run`, `new_print_id`, `print_mark`, `record_print`, `record_lost`, `record_quote`, `read_log_rows`, `index_rows`, `lost_print_ids`, `unlost_prints`, `live_prints`, `unread_reason`, `counted_prints`, `is_printed` — `S/lib/read_run_store.py:39-233`.
- `covered_pages(groups)`, `group_of_page(groups, item, page)`, `add_groups(groups, items)` — `S/lib/page_groups.py:27, 36, 45`.
- `transcript_moments(transcript_path, window) -> Scan` — `S/lib/transcript_waste.py:596`; `classify_error(text) -> ErrorKind` — `:85`; `call_key(name, tool_input)` — `:109`; `call_target(tool_input)` — `:115`; `poll_runs`, `repeat_runs`, `failed_chains` — `:181, 212, 232`.
- `moment_line(label, moment)`, `section_lines(title, labelled)`, `scan_run(run) -> RunScan`, `waste_report_lines(scanned)` — `S/tools/hillclimb_waste.py:32, 48, 65, 88`.
- In `hillclimb_reads.py`: `parse_bound` `:55`, `item_id_of` `:64`, `transcript_entry` `:71`, `resolve_sessions` `:78`, `start_scope` `:93`, `discover` `:107`, `emit` `:140`, `emit_result` `:156`, `left_out_lines` `:173`, `page_text` `:178`, `quote_wanted` `:195`, `count_lines` `:228`, `list_text` `:242`, `item_line` `:272`, `find_item` `:350`, `require_item` `:363`, `read_quote` `:370`, `require_rendering` `:380`, `reader_verdicts` `:389`, `not_held_ids` `:396`, `group_pages` `:423`, `next_target` `:442`, `unread_pages` `:600`, `look_up_readers` `:623`, `unread_line` `:741`.
- `run_transcripts`: `collect_run_files`, `workers_and_bench`, `every_transcript_of`, `stored_results`, `stored_file_paths`, `other_files`, `written_before`, `HeadCache`, `is_worker`, `worker_agent_type` — `S/lib/run_transcripts.py:325, 306, 70, 93, 103, 118, 250, 151, 229, 223`.
- `lane_sessions.lane_sessions(session_id, heads, until_epoch, since_epoch) -> LaneScan` — `S/lib/lane_sessions.py:47`.
- `stored_result`: `is_stored_result(record, text)`, `is_stored_text(text)`, `stored_name_of_text(text)`, `stored_names(record)`, `persisted_output_path(record)`, `is_inside_tool_results(name)`, `result_texts(record)`, `block_result_texts(content)`, `result_part_text(part)` — `S/lib/stored_result.py:55, 41, 19, 62, 46, 13, 77, 94, 85`.
- `run_rendering`: `entry_label`, `render_one`, `iter_transcripts`, `page_pass`, `settle`, `summarize`, `transcript_entries`, `run_window`, `counted_transcripts`, `item_groups`, `stored_reader`, `read_stored_text` — `S/lib/run_rendering.py:92, 166, 138, 222, 240, 48, 70, 74, 78, 286, 101, 116`.
- `script_utils`: `xdg_state_home` `:1805`, `write_text_atomically` `:1760`, `append_jsonl` `:1780`, `read_json_object` `:1229`, `one_line` `:1036`, `canonical_json` `:175` (all `S/lib/script_utils.py`).
- `line_count(file_path)` — `S/gates/claudemd_linecount.py:18`.
- `loaded_paths(log)`, `check_instructions(tree, log_path)`, `settings_for_run(tree, stream_path)` — `~/agent-evals/bin/rule_meter_instructions.py` (outside this repo).
- Test helpers: `user_row, assistant_row, result_row, call_row, lane_row, append_row, child_rows, stamp_at, session_id, load_script_module` — `tests/scripts/test_hillclimb_reads.py:31-82`; `row, call_rows` — `tests/scripts/test_hillclimb_waste.py:19, 24`; `bullets_after` — `tests/scripts/test_hillclimb_skill_text.py:46`; path constants — `tests/scripts/toolkit_paths.py:11-24`.
