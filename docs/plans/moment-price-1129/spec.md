# moment_price prices several short ranges as one moment

> Ticket: ./00-ticket.md
> Research: ./02-research.md (goal-blind, produced before design began)
> Decisions: ./03-decisions.md (the design-resolution ledger)
> Date: 2026-11-29

## Summary

`moment_price.py price` takes several ranges for one moment, block ranges of an export or `--since`/`--until` pairs of a session, and prints one summed line. It counts a block or request that two ranges share once, reads the ledger once, and stops the whole call when any range is bad. A comma list of block ranges reads as the same ranges given with spaces.

## Phase Status

- [x] Phase 1: The script prices several ranges (risk: low)
- [x] Phase 2: A comma list of block ranges reads as the space list (risk: low)
- [x] Phase 3: Close pass — /close-branch parallel review, one fix, fix-diff gate, recap (risk: high)

## Decisions

1. Command line shape — repeated `--since`/`--until` paired by position, and `<file> <range> [<range> ...]`.
2. Unequal counts — usage error, exit 2, with both counts.
3. Identity of one request — one ledger query with OR-ed windows; each row is in the result once, and merged block ranges are disjoint. Trade-off: the lower bound is tested in SQL and in Python.
4. A window with no rows — stops the whole call, naming that window, with the query for that window alone.
5. Minutes — overlapping ranges merged, seconds added, rounded once; export ranges merge by block number. Trade-off: `1-3 4-6` reads fewer minutes than `1-6`.
6. Label — every range as given, in command-line order, joined by `, `.
7. JSON — the same five keys.
8. Duplicate ranges — accepted, counted once, label shows both.
9. Stop text — unchanged, each with its own range's text.
10. Phase order — script first, then the comma list; the skill line is cut (see Plan Deviations).
11. Subagent requests in flight — no `agent_name` filter.
12. Meter scenario — the arms ran and the skill line was cut.
13. Comma list — each export range argument is split on `,` before it is read.

## Approaches Considered and Not Taken

- Merge the windows, then one query per merged window: a long request over two separate windows is counted twice.
- Price each range alone and add the `Price` objects: a second sum, shared blocks and requests counted twice, minutes rounded per range.
- Drop duplicates by the seven ledger columns: two equal parallel requests become one.
- Drop duplicates by `Call.index` across several queries: the index restarts at 1 in each query.
- A `distinct_calls` helper over per-range lists: one query and disjoint merged ranges leave it nothing to drop.

## Constraints

- One range keeps its line, JSON, SQL text and stop messages byte for byte: `exercised` (existing tests pin the line and most SQL).
- All ranges are validated before the ledger runs.
- A user-only block range still prints `0 calls` with exit 0: `exercised`.
- Export times are HH:MM with no date, so export ranges merge by block number, never by clock time: `exercised` (read).
- The `ledger` test stub ignores the SQL, so gap-row tests run the Python filter: `exercised` (read).
- A row ends at `ts` in milliseconds; the lower bound of a window is inclusive: `exercised`.
- Python 3.10, line length 120, complexity at most 10.
- Never edit a CLAUDE.md, `settings.json` or `orchestration.md`. No full suite on this machine. Review launches pass `--skip-gate full-check`.

## External Contracts

- Ledger CLI through `script_utils.read_ledger`: one `query` call; a busy or missing ledger stops with `not read`. `exercised` by the existing tests.
- `otel_api_request` returns each request row once per query: `exercised` on a live session (13,730 rows, 13,730 distinct ids).
- `/hillclimb` pastes the printed line unchanged and orders by its token total: `declared-only`, so the line format does not change.

## Approach

Both sources build one `Selection` (calls, label, span seconds); `price_calls`, `format_line` and `format_json` are not edited. The interval merge is plain pairs, so it lives in `lib/merged_ranges.py`.

## Dependencies

- External packages: none.
- Internal: `script_utils.read_ledger`, `script_utils.ledger_failure_reason`, `iso_time.utc_millisecond_text`, `iso_time.parse_zoned_iso_timestamp`.

## Current State Analysis

`run_price_verb` (`moment_price.py:265`) takes one range. A repeated `--since`/`--until` today keeps only the last pair without a message. The lower bound of a window exists only in SQL.

## Desired End State

One call with several ranges prints one line whose totals hold each block or request once.

## What We're NOT Doing

- An `agent_name` filter, a package, the full suite, and any rule-meter arm before the orchestrating session's go-ahead.

## Acceptance Criteria

- **Criteria file**: `acceptance-criteria.md` beside the plan

## Implementation Plan

## Phase 1: The script prices several ranges

### Overview

Contracts are folded in: this is one slice. Write the tests first and record the failing run.

### Changes Required:

#### 1. The merge module and its tests

**File**: `claude/.claude/scripts/lib/merged_ranges.py`, `tests/scripts/test_merged_ranges.py`
**Changes**: new. `merged_ranges(ranges)` takes `(first, last)` pairs with inclusive ends and returns them sorted, with ranges that share a point joined. It does not change its input. `1-3` and `4-6` share no point and stay separate. Standard library only. Tests: empty, one, disjoint, touching at one point, nested, identical, unsorted, adjacent integers, a chain joined through a third range, datetimes.

#### 2. The script

**File**: `claude/.claude/scripts/tools/moment_price.py`
**Changes**:

- Docstring: usage `price <export.md> <first>-<last> [<first>-<last> ...] [--json]` and `price --session <id> --since <ts> --until <ts> [--since <ts> --until <ts> ...] [--json]`; a shared block, request or minute counts once.
- `--since` and `--until`: `action="append"`, `default=[]`.
- `run_price_verb` checks before any read. Session, in this order: a target, or an empty string in either list, gives today's usage text; unequal counts with either flag given twice or more (2 and 0 included) give the counts text below; an empty list gives today's usage text, so a lone `--since` or a lone `--until` reads as today. The counts text: `price --session <id> --since <ts> --until <ts>, one --until for each --since: got N --since and M --until`. Export: fewer than two targets, or any non-empty since or until, gives today's text. `check` tests `any(...)` of both lists.
- `Window(NamedTuple)`: `since`, `until`, `label` (`<since text>..<until text>` as given). `Selection(NamedTuple)`: `calls`, `label`, `span_seconds`.
- `parse_windows(since_texts, until_texts)`: for each pair in order, parse both and run `window_span_seconds`. All pairs finish before the session id check and the ledger read.
- `ledger_sql(session, windows)`: one window gives today's text with no parentheses; several give `and ((clause) or (clause))`. `SESSION_ID` is checked first; ` order by ts` is last.
- `read_live_rows(session, windows)`: the read half of `read_live_calls`; gives the `LiveRow` list. Its `not read` and bad-row stops carry the query it ran.
- `overlaps(row, window)`: the row ended at or after `since` and started at or before `until`.
- `live_selection`: the calls of the rows that overlap any window, each row once, in row order; a window that no row overlaps raises today's no-rows message with that window's label and the query for that window alone. Span: `window_span_seconds` of each merged `(since, until)`, added.
- `export_selection(export, range_texts)`: `parse_export` once; each range in order through `select_range` and `export_span_seconds`; then the merged block ranges through `calls_in_blocks(calls, first, last)` and `export_span_seconds`, added; a merged range that fails its span check stops with the merged range as `<first>-<last>`. `calls_in_blocks` is new: it is the `chosen = [...]` line of the function that selects one range today. Merged ranges are disjoint, so their calls, in order, hold each block once. Label: `blocks ` once, then the ranges as `<first>-<last>`.

#### 3. Script tests

**File**: `tests/scripts/test_moment_price.py`
**Changes**: existing tests stay unedited, except `test_a_bad_command_line_exits_2`, which gains one row (two ranges plus `--since`). Add:

| Test | Assertion |
| --- | --- |
| `test_two_short_block_ranges_far_apart_sum_only_those_two` | `RETRO 1-2 16-17` prints `blocks 1-2, 16-17 · 4 calls · 5 min · 130,460 tokens · opus 6,200 fresh / 79,800 cache read / 1,000 output · sonnet 400 fresh / 43,000 cache read / 60 output` |
| `test_two_short_windows_far_apart_sum_only_those_two` | rows in window 1, the gap and window 2; only the two windows' rows count |
| `test_a_request_that_overlaps_two_disjoint_windows_is_counted_once` | one row over both; 1 call |
| `test_a_request_in_two_overlapping_windows_is_counted_once` | calls and tokens once |
| `test_a_request_in_two_touching_windows_is_counted_once` | first until equals second since |
| `test_overlapping_block_ranges_count_a_block_once` | `RETRO 1-3 2-4` has the `1-4` totals and minutes; label `blocks 1-3, 2-4` |
| `test_identical_ranges_count_once_and_the_label_shows_both` | export and live subtests |
| `test_adjacent_block_ranges_read_fewer_minutes_than_one_range` | `1-2 3-4` and `1-4`: same tokens, fewer minutes |
| `test_minutes_of_several_windows_round_once` | four 20 second windows print 1 min |
| `test_ranges_on_two_days_with_the_same_clock_times_add_their_minutes` | inline export; two 10 min ranges print 20 |
| `test_a_bad_range_among_good_ones_stops_the_call` | bad text, reversed, missing block, across midnight: exit 1, empty stdout, that range named |
| `test_a_bad_window_among_good_ones_stops_before_the_ledger_runs` | bad timestamp and reversed second window; no `query.txt` |
| `test_a_window_with_no_rows_among_good_ones_stops_the_call` | names that window; the check query holds only its times |
| `test_unequal_since_and_until_counts_exit_2` | 2/1, 1/2, 2/0 and 0/2; stderr holds both counts |
| `test_a_lone_since_or_until_keeps_its_usage_text` | 1/0 and 0/1; today's text |
| `test_an_empty_since_or_until_among_good_ones_exits_2` | empty since and empty until: exit 2 |
| `test_a_user_only_range_among_good_ones_adds_no_calls` | exit 0; calls and tokens of the other range |
| `test_ranges_in_any_order_sum_the_same` | `16-17 1-2`: same totals and JSON `models`; label in given order |
| `test_json_of_several_ranges_has_the_same_five_keys` | exact key list |
| `test_several_windows_are_read_with_one_query` | the stub logs each call: one call, two OR-ed clauses |
| `test_one_window_keeps_the_query_text` | full SQL equal to today's |
| `test_one_window_with_no_rows_keeps_its_message` | full stderr equal to today's |

#### 4. Change file

**File**: `docs/changes/` (the note that `build_changes.py new` prints, and the pages it rebuilds)
**Changes**: `python3 ~/agent-evals/bin/build_changes.py new "moment_price sums several short ranges of one repeated moment" --by claude-code/claude-opus-5-5 --root /home/brandon/dotfiles-moment-price-ranges/docs/changes`. `kind: fix`, test `tests/scripts/test_moment_price.py::MomentPriceTest::test_two_short_windows_far_apart_sum_only_those_two`, components `script/moment-price` and `script/merged-ranges`. Rebuild with the same `--root`. Result holds the failed-before, passes-after run.

Size estimate: about 20 lines of helper, +75/-35 in the script, about 270 test lines. More than twice that: stop and report.

### Success Criteria

Two short ranges far apart print one line that sums only those two. A block or request in several ranges counts once. Any bad range, or a window with no rows, stops the call with its own message and no line. One range reads as it did.

#### Automated Verification:

- [x] **Run-verified**: two block ranges print one line — `python3 claude/.claude/scripts/tools/moment_price.py price tests/scripts/fixtures/moment_price_retro_session.md 1-2 16-17`
- [x] **Test-verified**: the merge module and the script's old and new tests pass — `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=8G -p MemorySwapMax=0 python3 tests/parallel_tests.py test_merged_ranges.py test_moment_price.py`
- [x] **Lint-verified**: no findings — `bash tests/lint.sh claude/.claude/scripts/tools/moment_price.py claude/.claude/scripts/lib/merged_ranges.py tests/scripts/test_moment_price.py tests/scripts/test_merged_ranges.py`
- [x] **Agent-run**: the change log is valid — `python3 ~/agent-evals/bin/build_changes.py --check --root /home/brandon/dotfiles-moment-price-ranges/docs/changes`

#### Manual Verification:

- [x] **Manual-verified**: run `price --session` on a real recent session with two windows minutes apart; calls and tokens equal the two single-window calls when no request overlaps both.

## Phase 2: A comma list of block ranges reads as the space list

### Overview

All 4 off runs of the rule-meter fixtures wrote `5-6,14-15` and hit the range error.

### Changes Required:

#### 1. The script

**File**: `claude/.claude/scripts/tools/moment_price.py`
**Changes**: each range argument of an export is split on `,`, and each part is read, in order, by `select_range` as a range given alone. So `5-6,14-15` and `5-6 14-15` give the same line and the same JSON, and the two forms mix. A part that is empty, has a space, or is bad in any way that a lone range is bad stops the call with that part's own message. `select_range`, its messages and the single-range bytes do not change. The docstring usage names the comma form. `--since`/`--until` do not change.

#### 2. Script tests

**File**: `tests/scripts/test_moment_price.py`
**Changes**: existing tests stay unedited. Add:

| Test | Assertion |
| --- | --- |
| `test_a_comma_list_prints_the_line_of_the_space_list` | `RETRO 1-2,16-17` has the stdout of `RETRO 1-2 16-17`, with and without `--json`; a mix (`1-2,16-17 5`) equals its space form |
| `test_a_bad_part_of_a_comma_list_stops_the_call` | bad text, an empty part (`1-2,,16-17`, and a trailing comma), reversed, and missing block, each beside good parts: exit 1, empty stdout, stderr names the part and not the whole list |

#### 3. Change file

**File**: `docs/changes/` (the note that `build_changes.py new` prints, and the pages it rebuilds)
**Changes**: `python3 ~/agent-evals/bin/build_changes.py new "moment_price reads a comma list of block ranges" --by claude-code/claude-opus-5-5 --root /home/brandon/dotfiles-moment-price-ranges/docs/changes`. `kind: fix`, test `tests/scripts/test_moment_price.py::MomentPriceTest::test_a_comma_list_prints_the_line_of_the_space_list`, component `script/moment-price`. Rebuild with the same `--root`. Result holds the failed-before, passes-after run.

Size estimate: about 5 script lines and 40 test lines.

### Success Criteria

A comma list and the space list print the same line. One bad part stops the call with its message and no line.

#### Automated Verification:

- [x] **Run-verified**: the comma list prints one line — `python3 claude/.claude/scripts/tools/moment_price.py price tests/scripts/fixtures/moment_price_retro_session.md 1-2,16-17`
- [x] **Test-verified**: the old and new script tests pass — `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=8G -p MemorySwapMax=0 python3 tests/parallel_tests.py test_moment_price.py`
- [x] **Lint-verified**: no findings — `bash tests/lint.sh claude/.claude/scripts/tools/moment_price.py tests/scripts/test_moment_price.py`
- [x] **Agent-run**: the change log is valid — `python3 ~/agent-evals/bin/build_changes.py --check --root /home/brandon/dotfiles-moment-price-ranges/docs/changes`

#### Manual Verification:

- N/A (the tests run the script as a user does)

## Phase 3: Close pass

### Overview

`/close-branch` with base `origin/weekend-toolkit-fixes-v3`. Review launches pass `--skip-gate full-check`; every fix dispatch is scoped to this branch's files.

### Success Criteria

- [x] Quality checks green on the touched test files and lint; the GitHub script-tests run on the pushed hash is green
- [x] Every reviewer finding fixed, shown wrong, or put to the orchestrating session
- [x] The fix-diff gate passed — overridden, not passed (agent-evals-c3-owner, 2026-11-29): gate 2 NEEDS CHANGES, its one test string fixed and not re-gated
- [x] Every acceptance criterion mapped to a test or explicitly retired
- [x] Concentration counts stated
- [x] Recap and smoke-test checklist delivered

#### Automated Verification:

- [x] **Agent-run**: `/close-branch` reports no open finding — overridden, not passed (agent-evals-c3-owner, 2026-11-29): gate 2 NEEDS CHANGES, its one test string fixed and not re-gated

#### Manual Verification:

- N/A (close pass)

## Testing Strategy

The script is tested as a subprocess with a stub `ledger` on PATH. The merge module is tested directly.

## Plan Deviations

- 2026-11-29, agent-evals-c3-owner ruling (criteria owner session): the Done when sentence "The hillclimb skill's price step says to pass one range per turn for a repeated moment." is cut, so the skill-line phase is dropped and that part of AC1 is overridden. Basis: finding `2026-11-29-hillclimb-repeated-moment-line-shows-no-off-arm` (smoke only, n=16, no off-arm violation, path confound open). The same ruling adds the comma-list phase (AC15, AC16).
