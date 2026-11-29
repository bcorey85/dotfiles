# The unread-overwrite check reads tool results that have no toolUseResult

> Ticket: ./00-ticket.md (queue item unread-overwrite-gate-denies-a-code-fork-write-to)
> Research: ./02-research.md (goal-blind, produced before design began)
> Decisions: ./03-decisions.md (the design-resolution ledger)
> Date: 2026-11-29

<!-- Source precedence: on anything concrete, THIS file wins over the ledger (which records why, not what). A disagreement between them is a spec bug — report it. -->

## Summary

The unread-overwrite check refuses a code fork's Write over a run-folder file it just read, because Claude Code often writes a subagent's successful result line without `toolUseResult`. The check learns to pair such a result line with its Read, Write or Edit call by tool_use id. Every refusal that protects another writer's text stays.

## Phase Status

- [x] Phase 1: Read results with no toolUseResult — contracts folded in, single slice (risk: low)
- [x] Phase 2: Close pass — /close-branch parallel review, one fix, fix-diff gate, recap (risk: high)

## Decisions

"Absent shape": a successful `tool_result` user line with no `toolUseResult` key. "Present shape": a line with the key.

1. D1 When the new reader applies — a `user` record with no `toolUseResult` key, a block with the matching `tool_use_id` and no truthy `is_error`; the call is an assistant record's `tool_use` block named Read, Write or Edit with `input.file_path` equal to the path. Trade-off: `toolUseResult: null` counts as nothing.
2. D2 Finding the result — backward over call lines, then forward for the id; no usable result moves on to the earlier call. Trade-off: parallel results in reverse order give the earlier stamp, which refuses more.
3. D3 Combining shapes — last present-shape hit first, then only calls after that line; a call that resolves wins.
4. D4 Last-writer lookup — the same reader.
5. D5 No readable timestamp — `TranscriptStampError`, only after the line has fully matched.
6. D6 Import cost — `script_utils` loads lazily, at the first in-range call line that also holds `"tool_use"`. Trade-off: a main session pays about 8.5 ms when its pending call line is already in the transcript.
7. D7 Placement — new `lib/transcript_lines.py` for the line search; the pairing rule stays in `unread_overwrite.py`.
8. D8 Input alias `path` — unread; the change note names it.
9. D9 Partial, unchanged and image Reads — any successful Read result counts.
10. Q1 The writer's name in a deny may become right; the verdict stays.
11. Q2 The Owners line — proposed in the final report; no CLAUDE.md edit.
12. Design gap: `makes_own_calls` is not called — the exact record types of decision 1 already decide it.

## Approaches Considered and Not Taken

Three.

- Trust the call line alone: a pending or refused Write counts as seen, and another writer's text is lost.
- Exempt code forks or run-folder files: another session's change is then overwritten, and coder transcripts stay unread.
- Parse the whole transcript into an id map: every line of transcripts up to 139 MB on every Write.

## Constraints

- No edit to any CLAUDE.md file, `settings.json` or `orchestration.md`. The proposed Owners line goes in the report.
- No full suite on this machine (the user's ruling, 2026-11-28). The gate is the GitHub script-tests run on the pushed hash. Every test command below runs with this prefix: `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=8G -p MemorySwapMax=0`.
- Python 3.10. No new dependency.
- All 42 existing tests in `tests/scripts/test_unread_overwrite.py` and all 36 in `test_fork_write_scope.py` stay unmodified. New tests and builders are added beside them.
- The comparison with the mtime does not change (`unread_overwrite.py:187`, `:209`). The stamp is the result line's, never the call's. The latest matching result line decides, not the largest stamp.
- `unread_overwrite.py` imports no toolkit module but `transcript_time` and `transcript_lines` at load; `script_utils` and `session_registry` stay lazy.
- Real absent-shape lines (exercised, all 28,725 subagent transcripts): 43,827 Read, Write and Edit results; 0 with `is_error`, 0 without a timestamp, 0 with a second `tool_result`. A call line holds the path twice: `message.content[].input.file_path` and `wireToolInputs`. A result block's first key is `tool_use_id`. JSON separators are compact.
- A Bash edit in the absent shape carries no `bashEditDiff`: a fork's own `sed -i` is still refused until it reads the file. Unchanged.

## External Contracts

- Claude Code transcript (exercised): the `tool_use` id is unique per transcript and equals the result's `tool_use_id`; a result line follows its call line. If broken, the check refuses more or, with a reused id, could take another call's result.
- Claude Code transcript (exercised): `api-request-blob` and `data-flow-records` lines repeat the bytes. Counting one gives a false allow.
- Claude Code transcript (exercised): a refused call's line has a string `toolUseResult` and `is_error: true`. Counting one gives a false allow.
- `unread_overwrite_reason(file_path, hook)` (exercised by the hook tests): returns deny text or None, raises OSError or `TranscriptStampError`. Unchanged; the gate fails open on a raise.
- `last_result_stamp(transcript, file_path, kinds)` keeps its signature; both callers use it.

## Approach

`transcript_lines` finds and parses lines by bytes and knows nothing of tools. `unread_overwrite` keeps two readers: the present-shape reader (`result_stamp`, unchanged in meaning) and the new pairing reader. `last_result_stamp` runs the first, then the second on the lines after the first one's hit.

## Dependencies

None to install.

### Reuse Map

| Unit | Location | Use |
|---|---|---|
| `record_blocks`, `block_input` | `lib/script_utils.py:1316`, `:1326` | content blocks of a call or result record |
| `epoch_of_timestamp` | `lib/transcript_time.py:8` | stamp, through the one stamp helper |
| `result_stamp`, `is_file_attachment_of`, `is_bash_edit_of` | `lib/unread_overwrite.py:52`, `:30`, `:41` | present shape |
| `line_around` | `lib/unread_overwrite.py:91` | moves to `transcript_lines` |
| `result_line`, `stamp`, `transcript`, `run_raw`, `run_hook`, `subagent_transcript`, `name_session` | `tests/scripts/test_unread_overwrite.py` | tests |
| `LIB_DIR` | `tests/scripts/toolkit_paths.py` | new test file |

New units: `transcript_lines.py` (no lib module does byte search in a transcript; `mmap` is used only in `unread_overwrite.py`). Its record parse repeats the lines of `script_utils.transcript_record` (:1291), because that import costs the 8.5 ms this hook avoids and `script_utils` imports no toolkit module at load. The pairing helpers are new: no existing unit pairs a call with its result by file path.

## Implementation Plan

### Acceptance Criteria

- **Criteria file**: `acceptance-criteria.md` beside the plan

## Phase 1: Read results with no toolUseResult

### Overview

A code fork, or any subagent, that read a file after it last changed may Write it, whichever shape its transcript has. A deny names a live writer whose result line has the absent shape.

### Changes Required:

#### 1. Line search

**File**: `claude/.claude/scripts/lib/transcript_lines.py` (new)
**Changes**: standard library only.
- `mapped_file(file_name)`: context manager that yields the file's read-only mmap, or `b""` for an empty file. An OSError passes through.
- `line_around(mapped, hit) -> bytes`: moved unchanged.
- `FoundRecord`: namedtuple `(end, record)`; `end` is the offset of the line's end, `record` its JSON object.
- `records_backward(mapped, needle, start=0, also=b"")`: yields a `FoundRecord`, last line first, for each line at or after offset `start` that holds `needle` and `also`. One per line, however often the line holds the needle. A line that is not a JSON object is skipped; `also` is tested before the parse.
- `records_forward(mapped, needle, start=0)`: the same, first line first.

#### 2. The check

**File**: `claude/.claude/scripts/lib/unread_overwrite.py`
**Changes**: the module docstring names the two shapes and the imports. `line_around` is removed here.
- `CALL_KINDS = {"Read": "read", "Write": "write", "Edit": "write"}`.
- `stamp_of(line_object, file_path, transcript) -> float`: the try block of `result_stamp` (:73-78), same error text. `result_stamp` calls it and changes in no other way.
- `recorded_result(mapped, file_path, kinds, transcript)`: `(line end, stamp)` of the last present-shape result, else None. Needle and rules as today.
- `matching_call_ids(record, file_path, kinds) -> list[str]`: ids of the assistant record's `tool_use` blocks whose name is in `CALL_KINDS` with a kind in `kinds` and whose `input.file_path` equals `file_path`; last block first; non-string ids left out. Any other record type gives `[]` before `script_utils` is imported.
- `is_success_of(record, call_id) -> bool`: D1's test of a result record: `type` is `user`, no `toolUseResult` key, a `tool_result` block with that id and no truthy `is_error`.
- `paired_result(mapped, start, file_path, kinds, transcript) -> float | None`: for each call record from `records_backward(mapped, b'"file_path":' + <path>, start, also=b'"tool_use"')`, for each id, the first success found by `records_forward(mapped, b'"tool_use_id":' + <id>, <call line end>)` gives its stamp. A non-success record does not end the forward search; an id with no success goes on to the next id or call.
- `last_result_stamp(transcript, file_path, kinds)`: opens through `mapped_file`, takes `recorded_result`, then `paired_result` from its line end (from 0 when None). The paired stamp wins when not None.

#### 3. Hook tests

**File**: `tests/scripts/test_unread_overwrite.py`
**Changes**: module builders `call_line(call_id, name, file_path, offset_seconds)` and `bare_result_line(call_id, offset_seconds, **extra)`, copied from the real key shape (`wireToolInputs` included, compact separators); `bare_call(name, file_path, offset_seconds, call_id)` returns both lines. All through the hook subprocess except two: the import test, and the vanishing-transcript test, which patches `last_result_stamp`. FAILS = fails on the current code. PIN = passes today and must keep passing.

The ticket's criterion:
- `test_a_code_fork_write_to_a_run_folder_file_it_read_after_its_own_write_is_allowed` (FAILS): code-fork payload, run-folder file, absent-shape Write at -1 then absent-shape Read at +30, so only the Read can pass it. Subtests: payload with `agent_id` and a subagent transcript, payload with `transcript_path` only. Empty stdout and stderr, exit 0.

Allowed, FAILS each:
- `test_a_bare_read_result_alone_lets_the_write_through`: absent Write at -30, Read at +30.
- `test_a_bare_write_or_edit_result_lets_the_write_through`: subtests Write, Edit at the mtime.
- `test_the_bare_result_stamp_decides_not_the_call_stamp`: call -30, result 0 allowed; the reverse (call +30, result -30) is refused.
- `test_a_pending_call_does_not_hide_an_earlier_bare_read`: Read +30, then the Write's own call line with no result.
- `test_a_bare_read_after_a_stale_recorded_read_lets_the_write_through`.
- `test_a_refused_write_does_not_hide_an_earlier_bare_read`: the refused line has the real string `toolUseResult` and `is_error: true`.
- `test_a_repeat_line_between_call_and_result_does_not_hide_the_result`: an `api-request-blob` line with the id comes first.
- `test_a_second_call_on_one_line_is_paired_by_its_own_id`: two blocks, two paths; a result for the other path's id is refused, one for this path's id is allowed.
- `test_a_bare_read_of_a_non_ascii_path_lets_the_write_through`.

Refused, PIN each:
- `test_a_file_changed_after_the_bare_read_is_refused_and_names_its_writer`: own bare Read -30, another live session's present-shape Write at +10.
- `test_a_stale_recorded_read_after_a_bare_read_is_refused`: present line last, at -30, bare Read +30 before it.
- `test_a_bare_call_with_no_successful_result_is_refused`: subtests no result, `is_error: true`, `toolUseResult` a string without `is_error`, `toolUseResult: null`, `is_error: true` with a bad timestamp (empty stderr).
- `test_repeat_lines_are_not_results`: subtests for `api-request-blob` and `data-flow-records` as the result record, and as the call record, each with a timestamp.
- `test_a_bare_result_of_another_tool_or_path_is_refused`: subtests Bash, NotebookEdit, another path.
- `test_a_bare_read_is_not_named_as_the_writer`.
- `test_a_main_session_with_a_recorded_read_does_not_load_script_utils`: a child Python process calls `unread_overwrite_reason` and prints whether `script_utils` is in `sys.modules`.

Writer lookup and timestamps, FAILS each:
- `test_a_bare_write_or_edit_names_its_writer`: subtests Write, Edit by a live subagent.
- `test_a_bare_result_with_an_unreadable_timestamp_is_reported`: subtests missing, number, unparseable; own transcript gives the stderr crash line and no deny.
- `test_a_bare_writer_line_with_an_unreadable_timestamp_keeps_the_deny`: the deny holds `writer could not be looked up (TranscriptStampError`.

#### 4. Line search tests

**File**: `tests/scripts/test_transcript_lines.py` (new)
**Changes**: backward order; forward order; `start` excludes earlier lines in both; a line holding the needle twice comes once; `also` skips a line; a torn line, invalid UTF-8 and a JSON list are skipped; a last line with no newline is found; `end` is the line's end; an empty file yields nothing.

#### 5. Change note

**Files**: `docs/changes/` (one new note and the generated pages)
**Changes**: the main session writes it, kind `fix`, with the ticket's criterion test as its `test`. It names the unread alias `path` (D8), the Bash edit limit and the timings.

### Edge Cases

| Case | Behavior |
|---|---|
| Pending Write's own call line, flushed or not | never counts, never ends the search |
| Parallel results on one path in reverse order | earlier stamp; refuses more |
| Call before the last present-shape line, result after it | missed; refuses |
| Missing, empty or non-regular target; no `transcript_path` | allowed, transcript not read (unchanged) |
| Empty transcript | nothing seen; deny |
| Transcript vanishes in the writer lookup | skipped (unchanged) |
| Symlink or relative spelling in a call | does not count (byte-exact, as today) |

### Success Criteria

#### Automated Verification:

- [ ] **Test-verified**: the hook tests pass, old and new (GREEN before the change: 42 existing tests) — `python3 tests/parallel_tests.py test_unread_overwrite.py`
- [ ] **Test-verified**: the line search tests pass (RED before the change: unknown file) — `python3 tests/parallel_tests.py test_transcript_lines.py`
- [ ] **Test-verified**: the Write gate around the check is unchanged (GREEN before the change) — `python3 tests/parallel_tests.py test_fork_write_scope.py test_import_guard.py`
- [ ] **Lint-verified**: lint passes — `bash tests/lint.sh claude/.claude/scripts/lib/transcript_lines.py claude/.claude/scripts/lib/unread_overwrite.py tests/scripts/test_unread_overwrite.py tests/scripts/test_transcript_lines.py`
- [ ] **Agent-run**: each FAILS test is run against the old `unread_overwrite.py` and fails (for a mixed test, at least one subtest); the list is recorded.
- [ ] **Agent-run**: a sweep runs the reader at each of the 34 unread-overwrite denials found in the local subagent transcripts, each transcript cut just before the denial; expect a stamp for 27 and none for 7 (5 coder, 2 code-fork), and report any other count with its cause. A sweep over the absent-shape results reports parsed N of M; expect only the 6 `path`-alias lines unread.
- [ ] **Agent-run**: hook medians before and after, interleaved: new file, existing file with a recorded read, a subagent transcript, and a deny over the largest transcript (before: 16.2 ms, 16.5 ms, not measured, 467 ms, from the 2026-11-26 note). An allowed Write more than 15 ms slower, or a deny over 1 s, stops for a report.
- [ ] **CI-verified**: the GitHub script-tests run on the pushed hash is green.

#### Manual Verification:

- [ ] N/A: the tests run the real hook by subprocess.

**Size estimate**: about 120 source lines added (60 `transcript_lines.py`, 60 in `unread_overwrite.py`) and 25 removed; about 330 test lines (260 hook, 70 line search). More than twice that stops for a report before review.

---

## Phase 2: Close pass

### Overview

`/close-branch` over the whole branch diff.

### Success Criteria

#### Automated Verification:

- [x] **Test-verified**: the touched test files pass — `python3 tests/parallel_tests.py test_unread_overwrite.py test_transcript_lines.py test_fork_write_scope.py` — evidence: 116 tests OK in 3 files: test_unread_overwrite 70, test_transcript_lines 10, test_fork_write_scope 36
- [x] **Lint-verified**: lint passes on the changed scripts — `bash tests/lint.sh claude/.claude/scripts/lib/transcript_lines.py claude/.claude/scripts/lib/unread_overwrite.py tests/scripts/test_unread_overwrite.py tests/scripts/test_transcript_lines.py` — evidence: tests/lint.sh clean on transcript_lines, unread_overwrite, the two test files
- [ ] **CI-verified**: the GitHub script-tests run on the final pushed hash is green.
- [x] **Agent-run**: every reviewer finding is fixed, shown wrong, or put to the owner; the fix-diff gate passed; every acceptance criterion maps to a test or is retired; concentration counts are stated; the recap is delivered. — evidence: close pass 2026-11-29: 4 reviewers; 7 findings: 5 fixed, 1 shown wrong (the single parse breaks a loader, decision 13), 1 handed to the orchestrating session (another lane's code, decision 14); fix-diff gate passed, 3 doc findings fixed; all 10 acceptance criteria map to a test, none MISSING; concentration: lib 494 added lines (trigger 100), branch 945 (trigger 300), Diff split docs 41% tests 39% code 21%; recap delivered

#### Manual Verification:

- [ ] N/A: `/verify-branch` runs the branch-end checks.

## Out of Scope

Input alias `path`; absent-shape Bash edits; path spelling; moving block helpers out of `script_utils`; any change to the gate, agents, skills or the fork's tools.

## Refactor Candidates

`script_utils.py` (1,885 lines) holds the transcript record helpers; a light module for them would remove the lazy import here. Not part of this plan.

## Testing Strategy

The real hook runs by subprocess on transcripts built in the real line shape. The new tests mock only two things: the vanishing-transcript test patches `last_result_stamp`, and the `also` test patches `parse_object`.

## Plan Deviations

Phase 2, 2026-11-29, ruling by this lane session (no criterion changes): two close-pass fixes were taken back, as decisions 13 and 14 of 03-decisions.md say.
