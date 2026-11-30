---
date: 2026-11-29
git_commit: fa9e6da0e4091e32503ec9d3926a2034e984c4b4
branch: fix/moment-price-ranges
topic: moment_price.py price script, its time-range handling, tests, skill text and change records
tags: [moment_price, hillclimb, tools, tests]
status: complete
---

# Research: moment_price.py price script

Paths below are relative to `/home/brandon/dotfiles-moment-price-ranges`. `moment_price.py` is `claude/.claude/scripts/tools/moment_price.py` (318 lines).

## Findings

### 1. Data flow
- The script reads no Claude transcripts (`.jsonl`). It has two sources, both parsed into one list of `Call` records (docstring `moment_price.py:8-10`): a session export markdown file (`parse_export`, :92) or ledger rows of table `otel_api_request` (`read_live_calls`, :152).
- `main(argv)` (:303) builds the parser (`build_moment_parser`, :292), parses, picks `run_price_verb` or `run_check_verb`, and wraps the run in try/except for `UsageError` and `StopError`.
- `run_price_verb` (:265):
  - Session branch (`args.session` set): `parse_timestamp` on `--since` and `--until`; `label = f"{args.since}..{args.until}"`; `window_span_seconds`; `read_live_calls`.
  - Export branch: `target` is `[export, range_text]`; `select_range(parse_export(export), range_text, export)`; `label = block_label(calls)` (`blocks <first>-<last>`, :261); `export_span_seconds`.
  - Both: `price_calls(calls, label, span_seconds)` (:216, "the only sum"), then `print(format_json(price) if args.json else format_line(price))` (:282).
- `run_check_verb` (:285) parses the export and prints `ok: <n> blocks`.
- Types: `Call` NamedTuple (index, seconds, model, fresh, cache_read, output, is_call; :47), `LiveRow` (call, start_seconds; :58), `Price` (label, calls, minutes, per_model; :64).

### 2. Time-range arguments
- Verb-level argparse (:292-300): positional `verb` (choices `price`, `check`), positional `target` (`nargs="*"`), options `--session`, `--since`, `--until` (plain strings, no `type=`), `--json` (store_true).
- Combination rules are checked by hand, not argparse, and raise `UsageError` (`parser.error`, exit 2): session mode needs `--since` and `--until` and no target (:267-268); export mode needs exactly 2 targets and no `--since`/`--until` (:275-276); `check` needs exactly 1 target and no session/since/until/json (:286-287).
- Block range `<first>-<last>` or `<n>`: `RANGE = (\d+)(?:-(\d+))?` (:29), `fullmatch` in `select_range` (:114). Failures raise `StopError`:
  - no match: `{text!r}: expected a block range <first>-<last> or <n>` (:118)
  - reversed: `the first block is after the last; expected <first>-<last> with first <= last` (:122)
  - first or last block absent from the file: `block N is not in the file (the range ...)` (:127). Blocks strictly between need not exist; only the two ends are checked.
  - a range across midnight (last block time earlier than first) stops in `export_span_seconds` (:198-204). Block time is HH:MM only (`BLOCK_HEADER`, :25).
- Timestamps: `parse_timestamp` (:131) calls `iso_time.parse_zoned_iso_timestamp`; on `IsoTimestampError` raises `StopError` `expected an ISO timestamp such as 2026-11-22T14:55:42.777Z`. Missing `--since`/`--until` in session mode is the `UsageError` above.
- Reversed window: `window_span_seconds` (:207) raises `--since is after --until; expected since <= until` when negative. Equal values pass.
- Session id: `SESSION_ID = [0-9a-f-]+` (:28) checked in `ledger_sql` (:142), `StopError` otherwise, before the ledger runs.
- `ledger_sql` (:140): `since` is formatted with `round_up=True`; the query end is `until + REQUEST_SLACK` (1 hour, :35); filter `session = '<id>' and ts >= since and ts <= until+slack order by ts`; columns `LEDGER_COLUMNS` (:30).

### 3. Selecting records in a range; subagents
- Export: `select_range` keeps calls whose `index` is `first <= index <= last` (:123). `parse_export` requires strictly increasing block numbers (:107) and a first line matching `SESSION_LINE` (:99).
- Ledger: all rows with `ts` in the query window are read; `read_live_calls` keeps those whose start (`ts - duration_ms`, from `live_call`, :195) is `<= until` (:169-170). Comment (:32-34) states that a row is stamped when the request ended and the query keeps every request whose span overlaps the window. No rows after filtering stops with a message (:171-173).
- Subagent attribution: the script has no subagent logic and no session/agent-transcript reading. In exports a subagent block is just a header whose `who` is `<name> (<model>)`; `WHO_WITH_MODEL = .*\((.+)\)` (:27) takes the parenthesised text as the model (:86-87), else `who` is the model. The fixture header says "Subagent blocks name their agent" (`tests/scripts/fixtures/moment_price_retro_session.md:3-4`). The ledger query filters on the single `session` column (`SESSION_COLUMN`, :36); no other column is read for attribution.

### 4. Token counts and formatting; lib imports
- Imports from `lib/` (via `sys.path` insert of `../lib`, :19): `iso_time` (`parse_zoned_iso_timestamp`, `utc_millisecond_text`, `IsoTimestampError`) and `script_utils` (`read_ledger`, `LedgerUnreadError`, `ledger_failure_reason`).
- Export block header: `## Block <N> · <HH:MM> · <who> · <fresh> / <cache read> / <output>`; numbers may carry commas (`replace(",", "")`, :88). User blocks carry no tokens and `is_call=False` (a user block with tokens, or a non-user block without, stops; :80-85).
- Ledger row: `fresh = input_tokens + cache_creation_tokens`, `cache_read = cache_read_tokens`, `output = output_tokens` (:194). Non-integer tokens or duration stop (:183-193).
- `price_calls`: `minutes = round(span_seconds / 60)` (Python round, :218); per-model sums of fresh/cache_read/output over `is_call` calls; `calls` = count of `is_call` (:228).
- Span: export = last block's time minus first's, user blocks included; ledger = `until - since`, not the rows (test `test_live_minutes_are_the_window_not_the_rows`, tests :312).
- Line (`format_line`, :247): `label · N calls · M min · T tokens` then per model `<model> F fresh / C cache read / O output`, joined by ` · `, `:,` thousands separators; models sorted by `model_order` (total tokens desc, then name; :232). `total_tokens` (:238) sums all three types of all models. `format_json` (:256): keys `label, calls, minutes, tokens, models`, indent 2.

### 5. Output, exit codes, callers
- Success: exit 0; stdout carries the line (or JSON, or `ok: N blocks`).
- `StopError`: stderr `moment_price <verb>: <message>`, return 1 (:311-313), nothing on stdout. Stop sources include: unreadable file (:97), bad session line (:100), bad block header/time/order (:75, :78, :109), bad range, block missing, midnight, bad timestamp, reversed window, bad session id, ledger unreadable (`not read: the otel_api_request rows of session <id> (...); read them with: ledger query "<sql>"`, :161/:164), no rows (:172), malformed ledger row (:180-193).
- `UsageError`: `parser.error` prints usage to stderr, exit 2. argparse's own errors (bad verb, unknown option) also exit 2.
- Docstring: "Exit codes: 0 done, 1 a stop, 2 a bad command line" (:10).
- Callers in the tree: `claude/.claude/skills/hillclimb/SKILL.md:45-46` (the only skill/agent/hook/settings reference); `tests/scripts/test_moment_price.py`. `check` has no caller beyond tests and the note (evidence line of the change note). No hit in `claude/.claude/settings.json` or `claude/.claude/agents`.

### 6. Hillclimb skill, price step
`claude/.claude/skills/hillclimb/SKILL.md:43-47`:
- "Price each moment with one call, and paste the line it prints, unchanged, on that candidate's line in the report:"
- Export file: `python3 ~/.claude/scripts/tools/moment_price.py price <file> <first>-<last>` (:45)
- Live session: `python3 ~/.claude/scripts/tools/moment_price.py price --session <id> --since <first block ts> --until <last block ts>`, "with the times `mcp__ledger__session` prints" (:46)
- "The script stops with a reason: paste `unpriced: <reason>` in place of the line." (:47)
Lines 29-39 above it list the candidate moment kinds; each moment "carries its block index or turn and a short quote" (:41).

### 7. Option declaration in `tools/` scripts
Python scripts using argparse (via `rg`): `moment_price.py:292-300` (flat: verb with choices, `target` nargs="*", options); `suite_receipt.py:210-227` (`add_help=False`, `add_subparsers(dest="verb")`, per-verb positionals, `--exit type=int`, `--base default="master"`); `settings_hook.py:31-39` (verb choices, `--if dest="condition"`, `--async dest="run_async"`, `type=int`); `mutation_lock.py:308-325` (`description=__doc__.splitlines()[0]`, subparsers `required=True`, `type=script_utils.positive_int`); `lanes.py:27-56` (subparsers required, `nargs="?"`, `store_true`); `land_lane.py:251-255` (`add_help=False`); `criteria_dry_run.py:225-229` (`type=pathlib.Path`, `action="append"`). Scripts that take `sys.argv` without argparse (per `rg` on `sys.argv`): `session_pane.py`, `queue_ticket.py`, `questions_check.py`, `plan_review_shards.py`, `plan_review_reports.py`, `capture_packets.py`, `lane_status.py`, `pull_keep_index.py` (the first seven call `main(sys.argv)`; `pull_keep_index.py:922` calls `main(sys.argv[1:])`). Shell scripts in the folder: `rule-anchors.sh`, `resolve-task-dir.sh`, `claude-doctor.sh`, `repo-name`, `notify`, `hook-python`, `branch-base` (not read). `moment_price.py` is the only one that raises its own UsageError and passes it to `parser.error`; `lanes.py:94` calls `parser.error` directly; `main` returns the exit code and `sys.exit(main(sys.argv[1:]))` (:318) as in `land_lane.py:288`, `suite_receipt.py:255`, `settings_hook.py:203`.

### 8. Test patterns (`tests/scripts/test_moment_price.py`)
- Header: `from toolkit_paths import LIB_DIR, TOOLS_DIR` (:10); `sys.path.insert(0, str(LIB_DIR))`; `import script_utils` (:12-13). `SCRIPT = pathlib.Path(os.environ.get("MOMENT_PRICE_PATH") or TOOLS_DIR / "moment_price.py")` (:15). `toolkit_paths.TOOLS_DIR` is at `tests/scripts/toolkit_paths.py:23` (`SCRIPTS_DIR / "tools"`).
- Fixtures: `tests/scripts/fixtures/moment_price_retro_session.md` and `..._orders.md` (`RETRO`, `ORDERS`, :16-18); inline constants `SESSION_LINE`, `SINCE`/`UNTIL`, `LIVE_HEADER`, `LIVE_ROWS`, `ONE_BLOCK_*`, `THREE_REQUEST_*` (:19-41).
- `MomentPriceTest.setUp` (:44): temp dir; env copies `os.environ` with `PATH` = temp dir + `/usr/bin:/bin`, `CARGO_HOME` to a nonexistent dir, and `script_utils.LEDGER_BACKOFF_ENV = "0"`.
- Helpers: `run_script(*args)` (:51, `subprocess.run([sys.executable, SCRIPT, ...], capture_output, text, timeout=60)`); `export(text)` (:55); `plant_ledger(body)` (:60, writes an executable `ledger` shell stub into the temp dir on PATH); `live_args(session)` (:65); `plant_rows(rows)` (:220).
- Style: asserts on `(returncode, stdout)` tuples and stderr substrings; `subTest` over case dicts (`test_a_bad_command_line_exits_2`, :148-166, all exit 2 with `usage:`); tests cover export parsing, range stops, window rounding, slack, overlap, malformed rows, missing/failing ledger, quote-bearing session id (test names from :68 to :399).
- Related: `tests/scripts/test_iso_time.py` (named in the change note).

### 9. docs/changes records
- Note: `docs/changes/notes/2026-11-24-hillclimb-prices-each-moment-with-a-script-that.md` (type Change, `change_type: added`, `seq: 1`, components `skill/hillclimb`, `script/moment-price`, impact 47 -> 89 % of retro reports pricing at least 75% of candidate lines). Sections Change, Evidence, Result, Watch (None), Back-out. It describes `price <export> <first>-<last>`, `price --session ... --since --until` (requests whose span overlaps the window), `check`, `--json`, the ledger-unreadable stop, `lib/iso_time.py`.
- `docs/changes/changelog.md:41` and `:1545` each have a bullet linking that note, and `docs/changes/what-worked.md:32` has one.
- No other entry in `docs/changes` mentions `moment_price` (repo-wide `rg`).

### 10. Ports and copies
- `rg` for `moment_price|hillclimb` under `opencode/`, `claude/.claude/agents`, `settings.json` returned no file; `rg --files` for `hillclimb` under `claude/.claude/skills/hillclimb` and `opencode` lists only `claude/.claude/skills/hillclimb/SKILL.md`. No opencode port or other copy of the skill or script exists in the tree (opencode auto-loads `~/.claude/skills/`, per `CLAUDE.md`). Test paths: `toolkit_paths.OPENCODE_AGENTS_DIR` (`tests/scripts/toolkit_paths.py:15`).

## Dormant scaffolding
- `check` verb: callers only in tests and docs; no skill/hook calls it.
- `Call.index` for ledger rows: it is the row number (`live_call`, :194), never read for ledger calls (only export block-order checks, range selection and `block_label` use it).
- `LiveRow.start_seconds` read only at :170.
- `--json` has no caller in the skill (SKILL.md uses plain line).

## Code References
- `claude/.claude/scripts/tools/moment_price.py:23-36` — regexes, forms, ledger columns, slack
- `:71-111` — `parse_header`, `parse_export`
- `:114-128` — `select_range`
- `:131-137` — `parse_timestamp`
- `:140-174` — `ledger_sql`, `read_live_calls`
- `:177-195` — `live_call`
- `:198-213` — span helpers
- `:216-258` — price/format
- `:265-318` — verbs, parser, main
- `claude/.claude/skills/hillclimb/SKILL.md:43-47` — price step
- `claude/.claude/scripts/lib/iso_time.py:9,18,29,37` — `IsoTimestampError`, `parse_iso_timestamp`, `parse_zoned_iso_timestamp`, `utc_millisecond_text`
- `claude/.claude/scripts/lib/script_utils.py:893,906,942` — `LedgerUnreadError`, `ledger_failure_reason`, `read_ledger`
- `tests/scripts/test_moment_price.py`, `tests/scripts/toolkit_paths.py`, `tests/scripts/fixtures/moment_price_retro_session*.md`

## Patterns Found
- One list-of-record type, one sum function, loud `StopError` (exit 1) vs `UsageError` (exit 2).
- Grammar errors name file, line and expected form (`BLOCK_FORM`, `SESSION_FORM`).
- Ledger read through `script_utils.read_ledger`; unreadable ledger prints the command to run.
- Tests run the script as a subprocess with a stub `ledger` on PATH.

## Reuse Inventory
- `parse_header(line, number, source) → Call` — `moment_price.py:71`
- `parse_export(path) → list[Call]` — :92
- `select_range(calls, text, source) → list[Call]` — :114
- `parse_timestamp(text) → datetime` — :131
- `ledger_sql(session, since, until) → str` — :140
- `read_live_calls(session, since, until, label) → list[Call]` — :152
- `live_call(number, row, command) → LiveRow` — :177
- `export_span_seconds(calls, label) → float`, `window_span_seconds(since, until, label) → float` — :198, :207
- `price_calls(calls, label, span_seconds) → Price` — :216
- `model_order(item)`, `total_tokens(price)`, `format_line(price)`, `format_json(price)`, `block_label(chosen)` — :232, :238, :247, :256, :261
- `iso_time.parse_zoned_iso_timestamp(text)`, `iso_time.parse_iso_timestamp(text)`, `iso_time.utc_millisecond_text(moment, round_up=False)` — `lib/iso_time.py:29,18,37`
- `script_utils.read_ledger(args, wait_seconds=...)`, `ledger_failure_reason(done)`, `script_utils.positive_int` (used `mutation_lock.py:319`) — `lib/script_utils.py:942,906`
- Test helpers: `run_script`, `export`, `plant_ledger`, `live_args`, `plant_rows` — `tests/scripts/test_moment_price.py:51,55,60,65,220`
