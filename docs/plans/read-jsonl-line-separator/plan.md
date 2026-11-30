# read_jsonl keeps a row that holds a Unicode line separator

`script_utils.read_jsonl` splits with `str.splitlines()`, which also splits on U+2028, U+2029 and U+0085. Claude Code
writes those raw inside a JSON string, so such a row breaks into pieces that do not parse and are skipped in silence.
Criteria owner: session (queue item `read-jsonl-splits-a-row-on-a-unicode-line`).

Measured on 2026-11-30 at e454d6b66: of 55,238 transcripts under `~/.claude/projects/`, 42 hold a raw separator, and
`read_jsonl` loses rows in all 42, 78 rows in total.

## Scope

- In: `read_jsonl` in `claude/.claude/scripts/lib/script_utils.py`, one test in
  `tests/scripts/test_capture_packets.py`, one change file under `docs/changes/`.
- Out: every other file and every other function. No other reader changes.

## Phase Status

- [x] Phase 1: split rows on the newline only (risk: low)

## Phase 1: split rows on the newline only

**Files**: `claude/.claude/scripts/lib/script_utils.py`, `tests/scripts/test_capture_packets.py`

1. `read_jsonl` splits the text on `"\n"` in place of `splitlines()`. Nothing else in its behavior changes: a missing
   file gives no rows, and a torn or non-object line is skipped. `read_text` already turns `\r\n` and `\r` into `\n`.
   No comment.
2. The main session writes the change file (kind fix). The coder does not.

Size estimate: 1 line of script, 15 lines of tests.

### Readers that stay

All four read files whose own writers use `json.dumps` with ASCII escapes, so no raw separator can be in them:
`tools/suite_receipt.py` `latest_suite_receipt`, `review/handback_store.py` `phase_ask_rows_of_file`,
`review/accepted_failures.py` `read_rows`, `lib/read_run_store.py` `read_log_rows`. `tools/moment_price.py` splits
tab-separated ledger output, not JSON lines. `lib/script_utils.py` `transcript_tail_lines` already splits on `"\n"`.

### Test cases

One test, through `capture_packets.main` with `tree`. Add no other, and change no existing test.

- A transcript row whose `SubagentHandback` message holds a raw U+2028 (written with `ensure_ascii=False`): the command
  exits 0 and writes the coder report's file. It fails without the change.

#### Automated Verification

- [x] **capture_packets tests**: the whole file - `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=4G -p MemorySwapMax=0 python3 tests/parallel_tests.py test_capture_packets.py`
- [x] **script_utils tests**: the whole file - `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=4G -p MemorySwapMax=0 python3 tests/parallel_tests.py test_script_utils.py`

#### Manual Verification

- [x] agent-verified: On every real transcript that holds a raw separator, `read_jsonl` returns every row: 0 rows lost. — a census of 55,250 transcripts, 44 of them with a separator -> 0 files with lost rows, 0 rows lost (42 files and 78 rows before the change)

## Plan Deviations

- Ruling by session agent-evals-06, 2026-11-30: `read_jsonl` in `lib/script_utils.py` is edited although the
  `fix/hillclimb-waste` lane adds a function elsewhere in that file.
- Ruling by session agent-evals-06, 2026-11-30: AC3 narrows to the list of the other readers, with no change to the
  four JSON-lines readers, because their writers escape every separator.
