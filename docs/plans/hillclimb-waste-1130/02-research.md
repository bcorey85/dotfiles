---
date: 2026-11-30
git_commit: 1639bf27942534dccaa357e09952ca6d239eafd1
branch: fix/hillclimb-waste
topic: hillclimb transcript reads, page rendering, stored results, run state, skill text, and transcript call classification
tags: [hillclimb, transcript_pages, hillclimb_reads, read_run_store, page_groups, run_transcripts, memory cap]
status: complete
---

# Research: hillclimb transcript reads and page rendering

Paths are under `claude/.claude/scripts/` unless they start with `tests/`, `scripts/`, `docs/` or `claude/.claude/skills/`.

## Findings

### 1. From a transcript row to a printed page (`lib/transcript_pages.py`)

- Entry point `render_transcript(raw, window, shared_hashes, stored_text)` (`lib/transcript_pages.py:296`). It builds a `_Renderer`, calls `renderer.read(raw)`, joins the stream twice (once with a fixed-width "0"*5 page slot, to compute `page_spans`, then with real page numbers), and returns a `Rendering` (`:296-310`).
- `_Renderer.read` splits raw bytes on `\n`; a last line with no trailing newline is `unfinished` (`:354-361`). `head_time` is the first usable timestamp of the file (`:359`, `_first_timestamp` `:696`).
- `_row` (`:382`) parses each line with `transcript_lines.parse_object`, collects `stored_names(record)` into `named_stored` for every row, in the window or out (`:385-386`), picks a row time (own timestamp, else previous row's, else head time, `:387-391`), and tests `Window.holds`. A row outside the window is counted as left out `"outside window"` and not printed (`:392-394`).
- `_rendered_row` (`:400`) prints the header `#<line> <time or -> <kind><flags>` (`:404`; flags `[meta]`, `[compact-summary]`, `[sidechain]`, `model=...` from `_flags` `:741`). Kinds in `LEFT_OUT_TRANSPORT_KINDS` (`:34-36`) print the header only and are counted. A row whose line bytes hash equal to an earlier row prints `[repeat row: ...]` (`:408-410`, `_row_pointer` `:424`).
- `_body` (`:431`) dispatches: `user`/`assistant` (`script_utils.CONVERSATION_RECORD_TYPES`, `lib/script_utils.py:56`) to `_conversation`; `attachment` to `_attachment`; `system`/`queue-operation` (`TEXT_FIELD_KINDS` `:31`) to `_printed_strings` with minimum 0; `PRINTING_TRANSPORT_KINDS` (`:32-33`) to `_printed_strings` with minimum `TRANSPORT_STRING_MIN` (60); anything else prints `_json(record)` as a block.
- `_conversation` (`:486`): counts `message.usage` as left out `"usage"` (`:492-494`), prints `message.content` (string as text block; list through `_content_item`), then `_tool_use_result(record)`, then `_unprinted_fields` for other row keys (`:495-506`).
- `_content_item` (`:536`): `text`, `thinking` (signature counted left out), `tool_use` (`[tool_use <name>]`, one `key: value` line per input key, `:560-568`), `tool_result` (`[tool_result]` or `[tool_result is_error]`, `:570-579`; each part through `_tool_result_part` `:581`), `image` (size note), else JSON.
- Tool result and `toolUseResult` (`_tool_use_result`, `:599-610`): first `_print_stored_files(record)` (`:593`), which looks up every name from `stored_names(record)` through `self.stored_text(name)`. If the record has no `toolUseResult` key, return. `has_plain_text` is true when some `tool_result` text is non-blank and lacks `PERSISTED_TAG` (`:604`). If no stored file is missing and (some name exists or `has_plain_text`), `toolUseResult` is not printed and its JSON size is counted left out as `"toolUseResult copy"` (`:605-608`). Otherwise prints `[toolUseResult]` and the JSON of `toolUseResult` as a block (`:609-610`).
- `_emit_block` (`:660`): text under `REPEAT_MIN_CHARS` (400) prints as is; at 400+ it prints once and later copies print `[repeat: ... first printed on page NNNNN]`; a digest in `shared_hashes` prints `[shared block: ... item shared:<ref>]` (`:661-684`). Every emitted text goes through `escape_text` (`:363-369`).
- Paging: `page_spans(text)` (`:89`) cuts at `PAGE_CHARS=24000` and `PAGE_BYTES=27000`, after the last newline that fits. `Rendering.bodies()` (`:267`) slices the text into page bodies once (`body_cache`). `Rendering.row_span(page_index)` (`:273`) gives first and last row line numbers on a page.
- Print: `tools/hillclimb_reads.py` `page_text` (`:371`) writes `=== run <id> · <label> · <agent_type> · page N of M · print <print id> [· rows #a-#b] ===`, on page 1 the `left out:` lines, the body, then a footer (`:371-384`).

### 2. Stored tool-result files (names, matching, missing file)

- Name patterns (`lib/transcript_pages.py:48-49`): `PERSISTED_TAG = "<persisted-output>"`; `STORED_NAME = re.compile(r"tool-results/([^\s\"'<>]+)")`.
- `stored_names(record)` (`:132-143`): (a) if `record["toolUseResult"]` is a dict with a str `persistedOutputPath`, `STORED_NAME.findall` over it; (b) for each `tool_result` text (`_result_texts` `:146`, str content or `text` items), if `PERSISTED_TAG in text`, `STORED_NAME.findall(text)` over the whole text. Names are filtered by `is_inside_tool_results` (`:126`: not absolute, no `..` part) and de-duplicated in order.
- Look-up on disk: `tools/hillclimb_reads.py` `stored_reader(session)` (`:148`) returns `read(name)`, which calls `run_transcripts.stored_file_paths(session, name)` (`lib/run_transcripts.py:103`: for each `<projects>/*/<session>/tool-results/` folder, `folder/name` if it is a file and resolves inside the folder; an `OSError` skips) and `read_stored_text` (`:163`, UTF-8 with surrogateescape, None on `OSError`). Distinct texts are joined with `"\n[same name in another project folder]\n"` (`:159`).
- Present: prints `[stored result <name>]` and the text as a `stored result` block, undecodable-escaped (`:612-619`).
- Missing: prints `[stored result <name> is not in the tool-results folders of this session]` (`:615`) and returns False; `toolUseResult` then prints (`:605`, `:609-610`).
- Stored files that no row names: `hillclimb_reads.add_unnamed_stored` (`:239`) adds an item `stored:<project>/<session>/<name>` of kind `stored result` for each `run["stored_files"]` entry whose (session, name) is not in any rendering's `named_stored` (`:239-257`). `run_transcripts.stored_results(session)` (`:93`) lists every file under `tool-results` recursively.

### 3. Row types and keys (what the repo defines or reads)

Rows that `lib/transcript_pages.py` names:
- Conversation: `user`, `assistant` (`lib/script_utils.py:56`). Keys read: `message.role/content/usage/model`, `timestamp`, `isSidechain`, `isMeta`, `isCompactSummary`, `toolUseResult`, `cwd`, `version`, `gitBranch`, `userType`, `entrypoint`, `slug` (`lib/transcript_pages.py:37-39`); `wireToolInputs`, `planContent` (`FULL_LENGTH_FIELDS` `:24`); content blocks `text`, `thinking` (with `signature`), `tool_use` (`name`, `input`, `id`), `tool_result` (`tool_use_id`, `content`, `is_error`), `image` (`:536-558`).
- `attachment` with `attachment`, `rendered`, `renderedInHumanTurn` (`:41`, `:621-645`).
- Printed text kinds: `system`, `queue-operation` (`:31`). Printed transport kinds: `api-request`, `api-request-blob`, `api-request-shape`, `last-prompt`, `ai-title`, `custom-title`, `file-history-snapshot`, `file-history-delta` (`:32-33`). Left-out kinds (header only, counted): `data-flow-records`, `data-flow-incomplete`, `session-owner`, `atis-latch`, `mode`, `permission-mode`, `agent-name`, `agent-setting`, `cost-state`, `derived-from`, `tools-used` (`:34-36`). Any other kind prints as JSON (`:441`).
- `compact_boundary` is a `system` row subtype; `isCompactSummary` a user-row flag (`lib/reader_compaction.py:20-22`).
- `derived-from` rows: `{"type": "derived-from", "sessions": [{"id", "via": "subprocess"|"fork"}]}` (`lib/run_transcripts.py:24-26, 191-198`). `custom-title` with `customTitle` and `agent-setting` with `agentSetting` (`lib/run_transcripts.py:182-185`), read from the head (first `HEAD_BYTES = 256 KiB`, before the first user/assistant row, `:21`, `:129-148`).
- Meta files: `<agent>.meta.json` beside a subagent transcript; keys read: `agentType` (`lib/run_transcripts.py:84-90`), `parentAgentId`, `finished` (`lib/loop_transcript.py:439-452`). File name helpers: `script_utils.SUBAGENT_META_SUFFIX = ".meta.json"` (`lib/script_utils.py:1172`), `subagent_meta_name`, `subagent_transcript_name`, `subagent_id_from_meta_name` (`:1165-1190`).
- `api-request-blob`: other scripts treat it as a repeat of earlier blocks (`script_utils.makes_own_calls`, `lib/script_utils.py:1346`; `docs/changes/notes/2026-10-30-the-hand-back-gate-counts-each-logged-row-once.md:20`). Tests build it by copying a record with `type` replaced (`tests/scripts/test_fork_close_pass.py:213-214`, `test_unread_overwrite.py:549`, fixtures `tests/scripts/fixtures/interrupt_*_transcript.jsonl`).
- `prompt_snapshot`, `deferred_tools_record`, `forked-skill`: zero matches in `claude/`, `scripts/`, `tests/`, `zsh/` (outside `docs/plans/`). `api-request-shape` appears only at `lib/transcript_pages.py:32`.
- Skill bodies and CLAUDE.md text: no code path singles them out; they print as the text of the row that carries them (e.g. `isMeta` user rows, `attachment` rendered text), flagged only by `[meta]` (`:745`). Skill calls in other scripts: `LoopTranscript.skill_calls`, `skill_forks` (`lib/loop_transcript.py:149-150, 199-200`).
- Marker files: none for transcripts. Run-state marker words: print mark `print <16 hex>` (`lib/read_run_store.py:27-32`), `compact_boundary`, `isCompactSummary` (`lib/reader_compaction.py:20-22`).
- Readers of the shapes: `lib/transcript_pages.py` (all), `lib/run_transcripts.py` (head rows, meta), `lib/loop_transcript.py` (tool calls/results, meta), `lib/reader_compaction.py` (tool_result rows holding the print mark), `lib/user_prompts.py:23,43`, `lib/cut_off_turn.py:62,113`, `lib/code_context.py:29`, `gates/batch_reads_nudge.py:65,75`.

### 4. `hillclimb_reads.py` `list` and `check`

`list` (`tools/hillclimb_reads.py:509`):
1. No `--run`: `new_run(args)` (`:466`). `start_scope` (`:94`): explicit ids (must match `[A-Za-z0-9_-]+`) or `CLAUDE_CODE_SESSION_ID`. Every start session must have a transcript (`:469-471`). `--since`/`--until` parsed by `parse_bound` (`:56`, `iso_time.parse_zoned_iso_timestamp`; no offset = stop). A `--since` later than the window end is a stop (`:474-476`). Run dict at `:477-479`.
2. `discover(run)` (`:108`): `HeadCache()`; `resolve_sessions` (`:79`): explicit ids, or current + `lane_sessions.lane_sessions(current, heads, until_epoch)`; then `run_transcripts.collect_run_files(sessions, heads, run["since_epoch"])` (`lib/run_transcripts.py:315`).
3. If the current session is among the transcripts and `--until` is absent, `until` is set to now (millisecond UTC text) and `until_recorded` is True (`:481-486`).
4. `add_discovered` (`:123`) adds a `transcript_entry` (`:72`: item `transcript:<path below projects>`, path, session, agent_type, top_level) for each new transcript, and `apply_file_facts` (`:130`) stores stored files, bench count/bytes, other files.
5. `settle(run, freeze_shared=True)` (`:315`): `render_settled` (`:302`): `set_labels` (file name, or item id when two share a name), `render_run` (every transcript via `render_entry` `:196`, which reads the file bytes and calls `render_transcript(raw, Window(since, until), frozenset(shared_hashes), stored_reader(session))`), `add_shared_items` (blocks held by at least 5 transcripts, `SHARED_MIN_TRANSCRIPTS`, become `shared:<ref>` items, `:224-236`), `add_unnamed_stored`, then a second `render_run` when either added items. Then `assign_groups` (`:276`): shared items first, then top-level transcripts in run order, then the rest in start order (`start_key` `:260`), each item as `page_groups.ItemPages(item, kind, per-page char lengths)`; `page_groups.add_groups` packs them.
6. `require_pages` (`:491`) stops a new run with no page (before any write). `write_run` then `emit(list_text(...))` (`:521-525`).
7. `--run <id>`: no sessions/since/until allowed (`:511-512`); `load_run`, `discover`, `add_discovered`, `settle(freeze_shared=False)`; existing groups never change.

Window and `--since`: the window (`since_epoch`, `until_epoch`) is applied twice. Discovery: `since_epoch` only sets the mtime cutoff for subprocess children (`run_transcripts.cutoff_epoch` `:283`, `subprocess_children` `:250`). Rendering: every row is tested with `Window.holds` (`lib/transcript_pages.py:236-243`); a row with no known time is inside only for an open window. `--until` also bounds lane sessions (`lane_sessions.lane_sessions(..., until_epoch)`).

Page and group ranges: `page_spans` for pages (24000 chars / 27000 bytes, `:19-20`); `page_groups` for groups (`MAX_GROUP_PAGES = 8`, `MAX_GROUP_CHARS = 180000`, `lib/page_groups.py:10-11`): `_packs` (`:71`) starts a new group when adding a page would break either limit; `_ranges_of` (`:85`) merges consecutive pages of one item into `[item, first, last]`; `_next_name` (`:96`) numbers groups per kind prefix (`shared`, `t`, `s`, `:12-14`). Already covered pages are skipped (`covered_pages` `:27`).

`check` (`:843`): `load_run`; `discover`; `new_transcript_entries`; `new_items_with_rows` (`:709`, renders each new transcript, keeps those with a page, collects names its rows name); `apply_file_facts`; `render_settled(freeze_shared=False, named_by_new)`; `look_up_readers` (`:767`, `reader_compaction.look_up`, appends `lost` rows for compacted prints); `judge_items` (`:800`) per item: new since list, GONE, unread pages (`unread_pages` `:744`: `NO_GROUP` for a page past `covered_pages`, else `read_run_store.unread_reason`); `check_text` (`:828`) prints `INCOMPLETE: read X of Y transcripts, a of b pages`, notes, problem lines, and `bench children not read: ...`, or the done line `... every read page quoted`. Exit 1 when problems (`:862-864`), else 0.

### 5. `list` output for empty items and non-transcripts; storage and ownership

- No row in the window: `item_line` (`:448-461`): `<n>. <session> <label> <agent_type> no row in the window <chars> chars 0 pages group -` (span text `no row in the window` when `first_time` is None and no pages). Such a transcript is not in the `transcripts: N` count (`counts_as_transcript` `:788`: has a page, or no rendering).
- File gone or unreadable: `... GONE` (`:452-453`).
- Non-transcript files: `file that is not a transcript: <path>, <size> bytes` for each `run["other_files"]` pair (`:439`; from `run_transcripts.other_files` `:118`: any file in the session folder that is not `.jsonl` and not under `tool-results`). Also `bench children not read: N, B bytes` (`:438`), `note: ...` lines, `group <name>: <pages> pages, items <n>` (`:441-444`), and `left out: <kind>: <rows> rows, <bytes> bytes` totals (`:437`).
- Storage: `run.json` and `reads.jsonl` under `script_utils.xdg_state_home()/hillclimb-reads/<run id>/` (`lib/read_run_store.py:44-52`). `run.json` keys set in `new_run`/`list`: `run_id, scope, items, groups, shared_hashes, until, since_epoch, until_epoch, until_recorded, stored_files, bench, other_files`; each item has `label` after `set_labels`. `write_run` is atomic (`:63-67`). `reads.jsonl` rows: `print` (`item,page,hash,print_id,session`), `quote` (`item,page,page_hash,offset,length,hash`), `lost` (`item,page,print_id`) (`:104-123`). No transcript text is stored (docstring `:1-7`).
- Later runs read them: `load_run` (shape check `:83-96`), `read_log_rows` (`:126`), `index_rows`, `unread_reason` (`:187`), `live_prints`, `counted_prints`, `is_printed`.
- Owners (`claude/.claude/scripts/CLAUDE.md`, "A transcript as uncut text pages" line): `lib/transcript_pages.py` (render, pages, quote check, escape, hash), `tools/hillclimb_reads.py` (verbs), `lib/read_run_store.py` (state, print/quote/lost rows), `lib/page_groups.py` (group ranges), `lib/reader_compaction.py` (compaction look-up), `lib/run_transcripts.py` (transcripts, workers, bench, stored results, other files), `lib/lane_sessions.py` (lane sessions: `lane_entries` orchestrator entries plus `herdr-worktree` calls in the transcript, `LaneScan(sessions, branches_without_session, notes)`, `:45-66`).

### 6. Memory held and memory cap

- `hillclimb_reads.render_run` (`:171`) and `render_transcripts` (`:208`) build a `Rendering` for every transcript of the run in one dict; `list`, `check`, `show_repeat/find_ref_text` (`:676`, `render_run(run)`) hold them all at once; `next`, `show`, `quote` render only the group's members or the one item (`:610`, `:639`).
- Per transcript, `render_entry` reads the whole file with `read_bytes()` (`:202`). `_Renderer` keeps: `parts` (every emitted string), `expanded` (per row), `segments`/`pending` (joined text chunks of `CHUNK_JOIN_CHARS = 200000`, used for substring lookups, `:46`, `:686-693`), `seen_texts` (set of every short text), `row_texts` (the whole expanded text of every row with a body, `:422`), `spans`, `seen_rows` (`:343`). `render_transcript` makes `text = renderer.joined(...)` twice (draft and final, `:300-306`) and `blocks` slices of it (`:307`). `Rendering.bodies()` makes a third copy as page slices (`:270`). `Rendering.blocks` holds `row_texts` (`:308`).
- `page_groups.add_groups` and `assign_groups` use only per-page character counts (`:286`).
- Cap on a script run: `scripts/.local/lib/agent-script-cap.zsh` (sourced by `zsh/.zshenv`): when `CLAUDECODE` is set and the shell is non-interactive with `claude` as parent, it moves the shell into a transient systemd scope with `MemoryMax` = `AGENT_SCRIPT_MEMORY_MAX` or `6G` (`default_cap=6G`), `MemorySwapMax=0`, `OOMPolicy=continue`, `oom_score_adj` 500; over the cap the script dies with exit 137; /dev/shm and tmpfs writes count; fail open with one stderr line (header comments `:1-9`, `:35-36`, `:56-70`).
- Test-run cap: `lib/memory_cap_scope.py` `MEMORY_MAX = "8G"`, `TEST_SLICE = "tests.slice"`, `CAPPED_PREFIX` = `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=8G -p MemorySwapMax=0` (`:51-56` of the file as read: `MEMORY_MAX` line 52, prefix words 54-56).

### 7. Hillclimb skill and reader brief (`claude/.claude/skills/hillclimb/SKILL.md`)

- Order of steps, `## Read the run` (`:25-32`): (1) `hillclimb_reads.py list` (with session ids when given); (2) one `general-purpose` agent, `model: sonnet`, per group, up to 6 at a time, prompt is the reader brief with run id and group; (3) `hillclimb_reads.py check <run>`, a new reader per group with unread pages, `list --run` for new items or group `none`, `check` again; (4) done when `check` exits 0. Before the readers: only `list` (and loading the `toolkit-writing` skill, `:20`). After: `## Find the moments` (`:79`), `## Read the environment` (`:105`), `## Place each fix` (`:112`), `## Before you report` (`:137`, `build_queue.py prior`), `## Queue` (`:141`), `## Report` (`:180`).
- Reader brief (fenced block, `:36-77`): `next <run> <group>` loop with `--quote -` (at least 40 characters stated in brief, `:39`; the script enforces `QUOTE_MIN_CHARS = 30`, `lib/transcript_pages.py:25`). Waste kinds in the brief (`:49-61`): same-result rerun; searches for what was already given; large result read for one line; unused agent result, duplicate agents, unchanged report copy; review or fix round that changed nothing or only wording; poll/sleep/wait on finished work; blocked/failed call resent unchanged; wrong owner; model/context mismatch; needless stop for the user/ruling; user correction/repeated instruction/unclear message. Defect kinds (`:63-70`). Return line format (`:74`): `<waste or defect> | <transcript file> | page <n> #<row> <time>..<time> | <function, file, test or command> | <what went wrong, and what it cost> | "<short exact quote>"`.
- Main-list waste kinds (`:83-95`, 11 bullets); the main list has additional kinds ("a no-op", "a hook block, a retry, a failed approach", etc.).
- Call-log information per transcript: the skill text does not describe a per-transcript call log. It names the run output ("prints the run id, every transcript and the groups", `:27`) and, for pricing, `moment_price.py price` with `--session`, `--since`, `--until` (`:160-164`).
- Consumers/tests: `tests/scripts/test_hillclimb_skill_text.py` maps each main-list waste bullet to brief lines (`BRIEF_LINES_BY_KIND` `:21-39`; `MAIN_LIST_ONLY = ()`, the no-op kind maps to it) and asserts the sorted lists are equal (`:60-67`); it requires exactly one ```` ````text ```` brief (`:55-56`).
- Other places the skill's tools appear: `CLAUDE.md` (scripts) owners line for pages/reads; `scripts/` docs `docs/changes/` notes (not read).

### 8. Existing classifiers/comparators of tool calls and results

- `lib/script_utils.py`: `transcript_record(line)` (`:1327`), `tool_use_calls(line)` (`:1338`, `(name, input)` pairs, short-circuits on `'"tool_use"'` in the line), `makes_own_calls(record)` (`:1346`), `record_blocks(record, block_type)` (`:1352`), `block_input` (`:1362`), `record_tool_calls` (`:1368`), `bash_commands(path)` (`:1374`), `CONVERSATION_RECORD_TYPES` (`:56`).
- `lib/loop_transcript.py`: `LoopTranscript` keeps `kinds` (dispatch `tool_use_id` to subagent_type), `results` (`tool_use_id` to tool_result text via `text_of`), `notifications`, `skill_calls`, `skill_forks`, `handback_*`, `finding_calls`, `metrics_calls`, `scope_calls` (`:137-162`); `own_tool_calls(path)` (`:426`); `written_paths(path, since, succeeded_only)` (`:468`) pairing `tool_use` ids with `is_error` results via `call_paths_by_id` (`:497`) and `refused_call_ids` (`:490`); `recorded_after(line, since)` reads `timestamp` through `transcript_time.epoch_of_timestamp` (`:511`); `block_texts`, `record_content`, `record_texts`, `is_interrupt` (`:534-565`); `agent_meta`, `subagent_entries`, `children_named_by_meta`, `finished_by_meta`, `agent_finished` (`:409-462`). `AGENT_ID`, `ASYNC_LAUNCH`, `NOTIFICATION` regexes at `:21-42`.
- `lib/unread_overwrite.py:138-150` matches `tool_use_id` to a result without `is_error` (uses `transcript_lines.field_needle("tool_use_id", call_id)`); `lib/cut_off_turn.py:174` reads `tool_use_id` of result blocks.
- `lib/run_transcripts.py`: classifies transcripts (top-level, nested with `agentType`, worker, bench child); no tool-call classification.
- `tools/`: `moment_price.py` (cost per block or ledger row, see below); `lanes.py`, `lane_status.py`, `memory_sample.py` not read.
- `telemetry/log_agent_usage.py` `usage_row` (`:54`): from a hook payload `tool_response`: `usage.total_tokens`, else `totalTokens`, `total_tokens`, `usage.output_tokens`; `totalToolUseCount`/`tool_uses`; `totalDurationMs`/`duration_ms`; `reportChars`; `noResult` regex; `respKeys`.
- Token cost per row/call: `lib/code_context.py:19` `USAGE_KEYS` and `reply_tokens(record)` (`:25-41`) sum `input_tokens + cache_creation_input_tokens + cache_read_input_tokens` of an assistant main-session record (skips sidechain and `<synthetic>` model, `:11`). `review/review_loop_calls.py:18` `TOKEN_FIELDS` (four usage fields) and `token_total(payload)` (`:48`) sum the reply payload's `usage`; `record_call` writes `calls.jsonl` rows `{n, role, agent, model, session, wall, rc, tokens, via}` (`:61-65`, `record_main_dispatch` `:68`). `tools/moment_price.py`: `Call(index, seconds, model, fresh, cache_read, output, is_call)` (`:50`); `parse_export` (`:109`) from an export `## Block <N> · <HH:MM> · <who> · <fresh> / <cache read> / <output>` (`BLOCK_HEADER` `:28`); `read_live_rows`/`live_call` (`:196`, `:258`) from ledger columns `ts, model, input_tokens, cache_creation_tokens, cache_read_tokens, output_tokens, duration_ms` (`:33`); `price_calls(calls, label, span_seconds)` is the only sum (`:297`); `export_span_seconds`, `window_span_seconds` (`:279-294`); `format_line`/`format_json` (`:328-340`). `transcript_pages.Rendering.left_out["usage"]` counts the size of `usage` JSON in bytes, not tokens (`:492-494`).
- `transcript_pages` itself classifies by row: it holds no tool-call pairing: a `tool_use` id and a `tool_result` `tool_use_id` are counted under `"ids"` left out (`_strings` `ID_KEY` `:50`, `_count_dropped` `:476`).

### 9. Attribution of rows to harness or model

- `transcript_pages._flags` (`:741-754`): `[meta]` (`isMeta`), `[compact-summary]`, `[sidechain]`, and `model=<message.model>` on the row header. Row kind in the header (`user`, `assistant`, `system`, `attachment`, ...).
- `left_out` counts by kind (`usage`, `signature`, `ids`, `row field copy`, `short row field`, `toolUseResult copy`, `attachment copy`, `row metadata`, `non-text fields`, `outside window`, plus transport kinds), as `[rows, bytes]` (`:375-380`; printed `left out: <kind>: <rows> rows, <bytes> bytes`, `tools/hillclimb_reads.py:357-359`).
- Location fields reported: `#<line>` row number, page number, `rows #a-#b` per page (`Rendering.row_span` `:273`), `ref <12 hex>` of repeated blocks and rows, `first printed on page N`, and the `item` id. `reads.jsonl` rows carry `item`, `page`, hashes, `offset`, `length`.
- Other attribution: `lib/user_prompts.py:23,43` (a human user prompt is a `user` row that is not `isMeta`, `isSidechain` or `isCompactSummary`); `lib/cut_off_turn.py:113` (`isMeta` user rows with no tool result); `gates/batch_reads_nudge.py:65,75`; `lib/code_context.py:29` (main-session assistant rows only).
- Cost field: `moment_price` prices by model and token counts (item 8); `transcript_pages` reports bytes/characters only.

### 10. Tests

- `tests/scripts/test_transcript_pages.py` (712 lines): helpers `rows_bytes`, `line_of`, `user`, `assistant`, `result_row`, `stored_files`, `stamp_at` (`:19-50`); `PERSISTED` template string (`:15-16`). Builds rows as dicts, `json.dumps`, one per line, calls `pages.render_transcript(rows_bytes(...), stored_text=stored_files({...}))`. Classes: `PageTests`, `EscapeTests`, `ConversationTests`, `ImageTests`, `HarnessCopyTests` (`:242`), `ImageAndPartExtrasTests`, `AttachmentTests`, `RowFieldTests`, `RowMetadataTests`, `TextRowTests`, `RowRuleTests`, `TimeAndWindowTests`, `RowSpanTests`.
- `tests/scripts/test_hillclimb_reads.py` (1042 lines): `load_script_module`, `stamp_at`, `session_id`, `user_row`, `assistant_row`, `result_row`, `call_row`, `lane_row`, `append_row`, `child_rows` (`:30-82`); `HillclimbReadsCase` builds a `tempfile.TemporaryDirectory` with `CLAUDE_CONFIG_DIR` and `XDG_STATE_HOME` env (`:85-94`), writes `projects/-proj/<session>.jsonl`, subagent files under `<session>/subagents/`, stored files under `<session>/tool-results/`, and runs the script as a subprocess (`self.run_script`).
- `tests/scripts/test_read_run_store.py` (154 lines), `tests/scripts/test_page_groups.py` (67 lines), `tests/scripts/test_hillclimb_skill_text.py` (68 lines, item 7).
- Stored-output mark (`<persisted-output>`): tests in `test_transcript_pages.py` cover a persisted result with the file present (`:255-261`), missing (`:263-268`), none with `toolUseResult` (`:270-273`), found and missing together (`:275-281`), `persistedOutputPath` (`:283-287`), unsafe names `../escape.txt`, `/etc/passwd`, `a/../../up.txt`, `.` never looked up (`:289-312`), nested name (`:314-318`). `test_hillclimb_reads.py` uses it at `:716` (stored result of a transcript new since the list) and `:974` (stored file that appears after list). No test found in which a result's text merely quotes `<persisted-output>`/`tool-results/` as ordinary text (the code treats any `tool_result` text with `PERSISTED_TAG` as naming stored files, `lib/transcript_pages.py:140-141`).
- Scripts-test runner: `python3 tests/parallel_tests.py <test file name>` (`docs/toolkit-script-rules.md`, Tests section).

### 11. Errors, failures and requirements

- `hillclimb_reads.py`: `StopError` (exit 1, message on stderr as `hillclimb_reads.py: <message>`, `:46`, `:926-929`), `UsageError` via `parser.error` (exit 2, `:50`, `:924-925`), `RunStoreError` also exit 1. `DONE = 0`, `STOPPED = 1` (`:42-43`). `emit` returns False and silences stdout on write failure (`:324-337`); `print_and_record` records a print only after the flush works (`:406-416`). `check` exits 1 with `INCOMPLETE:` text (`:862-864`).
- `docs/toolkit-script-rules.md`: one grammar and loud failure (stop on unparsed input, print file/line/expected form, exit non-zero); a `check` command per format; read real inputs first and list all shapes; callers searched before changing output/exit code/arguments; hook fixtures from real events; ledger optional; snake_case names; `bash tests/lint.sh <changed .py files>` must pass; tests in `tests/scripts/test_<script>.py`, run with `python3 tests/parallel_tests.py <file>`; add a test that fails without the change; report "parsed N of M" over real inputs; do not add a verb/route/state field to a script over 1000 lines; report diff size when over twice the design estimate; search `lib/` before writing a helper.
- `claude/.claude/scripts/CLAUDE.md`: one owner per fact; search first; steps pass JSON, never parse another script's text output, add a JSON field instead; a new status is a named constant in its owner; never swallow a hook exception; gates say fail-open or fail-closed; atomic state write via `write_text_atomically`, once per run; tests under `tests/scripts/` with paths from `tests/scripts/toolkit_paths.py`. Its owners list names `lib/transcript_pages.py`, `tools/hillclimb_reads.py`, `lib/read_run_store.py`, `lib/page_groups.py`, `lib/reader_compaction.py`, `lib/run_transcripts.py`, `lib/lane_sessions.py`, and `lib/tree_sitter_xml.py`, `lib/transcript_lines.py` use is by import.
- Repo `CLAUDE.md`: "No rationale in agent/skill bodies"; toolkit-edit propagation sweep for edits under `claude/.claude/agents|skills`; scripts quality check is the script's own test file plus `bash tests/lint.sh`.
- Size: `tools/hillclimb_reads.py` is 933 lines, `lib/transcript_pages.py` 764 (the 1000-line rule applies to scripts).

## Dormant scaffolding

- `lib/transcript_pages.py:42-43` `IDS_KIND`, `NON_TEXT_KIND` are used; `LEFT_OUT_TRANSPORT_KINDS` entries `data-flow-incomplete`, `session-owner`, `atis-latch`, `cost-state`, `tools-used` have no other reference in `claude/`, `scripts/` or `tests/` apart from this tuple (`rg` over those folders found no writer; unverified for `data-flow-records`, which tests use at `tests/scripts/test_unread_overwrite.py:615`).
- `transcript_pages.Rendering.blocks`/`row_texts` read by `hillclimb_reads.find_ref_text` (`:676`) only.
- `prompt_snapshot`, `deferred_tools_record`, `forked-skill`: no definition or reader in the searched folders.
- `tools/hillclimb_reads.py` `HELP_NOTE` printed only in help (`:35`, `:890`).
- `lib/transcript_pages.py:22` `SHARED_MIN_TRANSCRIPTS` read only by `hillclimb_reads.add_shared_items` (`:231`).

## Code References

- `claude/.claude/scripts/lib/transcript_pages.py:296` — `render_transcript`
- `claude/.claude/scripts/lib/transcript_pages.py:132` — `stored_names`
- `claude/.claude/scripts/lib/transcript_pages.py:599` — `_tool_use_result`
- `claude/.claude/scripts/lib/transcript_pages.py:612` — `_stored_file` (missing-file line at `:615`)
- `claude/.claude/scripts/lib/transcript_pages.py:660` — `_emit_block`
- `claude/.claude/scripts/lib/transcript_pages.py:108` — `check_quote`
- `claude/.claude/scripts/tools/hillclimb_reads.py:509` — `cmd_list`
- `claude/.claude/scripts/tools/hillclimb_reads.py:843` — `cmd_check`
- `claude/.claude/scripts/tools/hillclimb_reads.py:196` — `render_entry`
- `claude/.claude/scripts/tools/hillclimb_reads.py:419` — `list_text`
- `claude/.claude/scripts/lib/run_transcripts.py:315` — `collect_run_files`
- `claude/.claude/scripts/lib/run_transcripts.py:103` — `stored_file_paths`
- `claude/.claude/scripts/lib/page_groups.py:45` — `add_groups`
- `claude/.claude/scripts/lib/read_run_store.py:187` — `unread_reason`
- `claude/.claude/scripts/lib/lane_sessions.py:45` — `lane_sessions`
- `claude/.claude/scripts/lib/reader_compaction.py:24` — `look_up`
- `claude/.claude/skills/hillclimb/SKILL.md:25-77` — read-the-run steps and reader brief
- `scripts/.local/lib/agent-script-cap.zsh:25-36` — default 6G cap
- `claude/.claude/scripts/lib/memory_cap_scope.py:52-56` — test-run cap

## Patterns Found

- State holds ids, hashes, offsets and sizes, never transcript text (`lib/read_run_store.py:1-7`).
- A print is recorded only after stdout flush; a page counts read only with a print and a quote whose offset, length and hash still match the page as it renders now (`lib/read_run_store.py:187-212`).
- Groups never change once written; new pages go to new groups (`lib/page_groups.py:1-7`).
- `list` and `check` share `render_settled` so the page text they hash is the same (`tools/hillclimb_reads.py:302-312`).
- Repeats print once; later copies print a pointer with `ref` and page number; `show <run> <ref>` prints the whole block (`:660-684`, `tools/hillclimb_reads.py:659`).
- Transcript readers elsewhere use `transcript_record`/`record_blocks` over user and assistant rows and skip `api-request-blob` (`script_utils.makes_own_calls`).
- Tests build transcripts as dicts written one JSON per line and run the script as a subprocess with `CLAUDE_CONFIG_DIR` and `XDG_STATE_HOME` set to a temp dir.

## Reuse Inventory

- `escape_text(text, undecodable=False) → str` — `lib/transcript_pages.py:53` — escape control chars and lone surrogates.
- `text_hash(text) → hex` — `lib/transcript_pages.py:69`; `utf8_size(text) → int` — `:74`; `ref_of(digest) → str` — `:79`; `shared_item_id(digest) → str` — `:84`.
- `page_spans(text) → [(start, end)]` — `lib/transcript_pages.py:89`.
- `check_quote(body, quote) → None | reason` — `lib/transcript_pages.py:108`.
- `is_inside_tool_results(name) → bool` — `lib/transcript_pages.py:126`; `stored_names(record) → [str]` — `:132`.
- `plain_rendering(text, undecodable=False) → Rendering` — `lib/transcript_pages.py:284`; `Window(since, until).holds(epoch)` — `:231-243`; `Rendering.bodies()`, `.row_span(i)` — `:267`, `:273`.
- `render_transcript(raw, window, shared_hashes, stored_text) → Rendering` — `lib/transcript_pages.py:296`.
- `transcript_lines.parse_object(line) → dict|None` — `lib/transcript_lines.py:44`; `mapped_file`, `field_needle`, `line_start`, `line_around`, `records_backward`, `records_forward` — `:14-71`.
- `script_utils.transcript_record(line)`, `tool_use_calls(line)`, `makes_own_calls(record)`, `record_blocks(record, type)`, `block_input(block)`, `record_tool_calls(record)`, `bash_commands(path)` — `lib/script_utils.py:1327-1374`.
- `loop_transcript.own_tool_calls(path)`, `written_paths(path, since, succeeded_only)`, `refused_call_ids(line)`, `call_paths_by_id(line)`, `recorded_after(line, since)`, `block_texts(content)`, `record_texts(record)`, `agent_meta(path)`, `subagent_entries(folder)`, `children_named_by_meta(...)`, `agent_finished(path)` — `lib/loop_transcript.py:426-566`.
- `run_transcripts.collect_run_files(session_ids, heads, since_epoch)`, `every_transcript_of(id)`, `stored_results(id)`, `stored_file_paths(id, name)`, `other_files(id)`, `head_rows(file)`, `HeadCache`, `workers_and_bench(...)`, `first_row_epoch(file)`, `cutoff_epoch(...)`, `derived_parents(row, via)`, `whole_file_fork_parents(path)`, `nested_agent_type(path)` — `lib/run_transcripts.py:70-334`.
- `lane_sessions.lane_sessions(session_id, heads, until_epoch) → LaneScan` — `lib/lane_sessions.py:45`.
- `page_groups.add_groups(groups, items)`, `covered_pages(groups)`, `group_of_page(groups, item, page)`, `ItemPages` — `lib/page_groups.py:19-54`.
- `read_run_store.new_run_id`, `run_dir`, `write_run`, `load_run`, `new_print_id`, `print_mark`, `record_print`, `record_quote`, `record_lost`, `read_log_rows`, `index_rows`, `unlost_prints`, `live_prints`, `counted_prints`, `unread_reason`, `is_printed` — `lib/read_run_store.py:30-233`.
- `reader_compaction.look_up(prints)`, `not_looked_up_line(n)` — `lib/reader_compaction.py:24`, `:116`.
- `moment_price.price_calls`, `parse_export`, `live_selection`, `format_line`, `format_json` — `tools/moment_price.py:297, 109, 220, 328, 337`.
- `code_context.reply_tokens(record)` — `lib/code_context.py:25`; `review_loop_calls.token_total(payload)` — `review/review_loop_calls.py:48`.
- `transcript_time.epoch_of_timestamp(text)`; `iso_time.parse_zoned_iso_timestamp`, `utc_millisecond_text` — `lib/transcript_time.py`, `lib/iso_time.py`; `api_error_stop.record_epoch(record)` — `lib/api_error_stop.py`.
- `script_utils.write_text_atomically`, `read_json_object`, `append_jsonl`, `xdg_state_home` — `lib/script_utils.py`.
- Test helpers: `rows_bytes`, `line_of`, `user`, `assistant`, `result_row`, `stored_files`, `stamp_at`, `PERSISTED` — `tests/scripts/test_transcript_pages.py:15-50`; `user_row`, `assistant_row`, `result_row`, `call_row`, `lane_row`, `append_row`, `child_rows`, `HillclimbReadsCase` — `tests/scripts/test_hillclimb_reads.py:46-94`; `toolkit_paths.LIB_DIR`, `CLAUDE_DIR`.
