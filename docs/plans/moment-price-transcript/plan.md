# moment_price prices a live session from its transcripts

`moment_price.py price --session` reads the ledger only, so a machine whose ledger is absent or busy prices no live
moment. The session's own transcripts hold the same token counts. Criteria owner: session (queue item
`moment-price-reads-a-live-session-from-its`).

Measured read-only on 2026-11-30 over three windows: of 5,019 ledger requests 4,979 are in the transcripts, every one
with the same tokens. The 40 others all have `query_source` `compact`. No transcript request is missing from the ledger.

## Scope

- In: `claude/.claude/scripts/tools/moment_price.py`, `tests/scripts/test_moment_price.py`, one change file under
  `docs/changes/`.
- Out: every other file. `transcript_pages.py`, `stored_result.py`, `script_utils.py` and every CLAUDE.md are another
  lane's. How a window is counted stays as it is.

## Phase Status

- [x] Phase 1: price `--session` from the transcripts (risk: low)

## Phase 1: price `--session` from the transcripts

**Files**: `claude/.claude/scripts/tools/moment_price.py`, `tests/scripts/test_moment_price.py`

1. `--session <id>` finds the transcripts with `run_transcripts.every_transcript_of`. When `<id>` is an agent id (bare
   hex, so it passes `SESSION_ID`), it reads the one `agent-<id>.jsonl` below `session_registry.projects_dir()`.
2. No transcript for the id: the existing ledger path runs, unchanged.
3. A transcript that exists and fails to read or parse stops with the file and line, and never falls back to the
   ledger. The last line of a live file, with no newline at its end, can be torn: it is left out when it does not
   parse. Decode as UTF-8 and split rows on `"\n"`, never `splitlines()`: a row can hold U+2028.
4. Each message id is one call, also when several files hold it. Its tokens are those of its last row, and that row's
   `timestamp` is the call's end. A `<synthetic>` row is no call. The call's start is the time of the previous user or
   assistant row of the same file before the id's first row (with no such row, the first row's own time).
5. The calls become the same `LiveRow` values, and `overlaps`, `price_calls`, `format_line` and `format_json` (five
   keys) stay as they are. A window with no transcript call stops with a message that names the window.
6. A `system` row with `subtype` `compact_boundary` whose `timestamp` is inside a window is a compaction. Compactions
   are named, not priced: the label ends `(N compactions not priced)` when N is over 0.
7. Every existing test stays, with no assertion changed. `setUp` sets `CLAUDE_CONFIG_DIR` to a folder in the test's
   temp folder, so a test that uses a real session id never reads this machine's transcripts.
8. Change file (kind fix) with the measurement above.

Size estimate: 80 lines of script, 60 lines of tests.

### Test cases

Two tests, both through the command, with no ledger on `PATH`. Add no other.

- `--session <session id>` on a planted session (a message id on two rows, a `<synthetic>` row, one subagent file):
  prints the line with each call counted once and the subagent's calls summed in.
- `--session <agent id>` prints that subagent's own line.

#### Automated Verification

- [ ] **moment_price tests**: the whole file - `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=4G -p MemorySwapMax=0 python3 tests/parallel_tests.py test_moment_price.py`

#### Manual Verification

- [x] agent-verified: With `ledger` off `PATH`, price one window of session `4eec32e2` (its full id) and one of its subagents: each prints a price line and exits 0. — `env PATH=/usr/bin:/bin python3 claude/.claude/scripts/tools/moment_price.py price --session 4eec32e2-1966-42a2-97f9-7fbdb1197ac3 --since 2026-11-29T10:01:00.000Z --until 2026-11-29T10:02:00.000Z` -> `19 calls · 1 min · 701,430 tokens · claude-opus-5-5 ... · claude-sonnet-5-5 ...` rc=0 (`command -v ledger` empty); `--session a006dfe4b2353ed2b --since 2026-11-29T14:20:00.000Z --until 2026-11-29T14:22:00.000Z` -> `5 calls · 2 min · 195,562 tokens · claude-opus-5-5 50,652 fresh / 139,029 cache read / 5,881 output` rc=0

## Plan Deviations

- Ruling by session agent-evals-06, 2026-11-30: transcript first, the ledger only when no transcript exists for the id.
  Every current test stays, unchanged.
- Ruling by session agent-evals-06, 2026-11-30: a transcript that exists and fails to read stops with file and line and
  never falls back to the ledger.
- Ruling by session agent-evals-06, 2026-11-30: compactions are named, not priced, and the label says so.
- Ruling by session agent-evals-06, 2026-11-30: Phase 1 accepted at the review cap with no further round; the scope is
  widened to `strict_rows` and `TranscriptReadError` in `lib/transcript_lines.py` plus the change note.
- Ruling by session agent-evals-06, 2026-11-30: the branch review's finding that `moment_price.py:309` is a third copy of
  the compaction-boundary test is rejected. Another lane has committed edits in `lib/reader_compaction.py`, so a second
  edit there risks a conflict.
- Ruling by session agent-evals-06, 2026-11-30: after the review cap only a defect that yields a wrong price reopens code.
  The smell gate's one finding is skipped by its ruling of the same day, and not queued: `moment_price.py:240-241` repeats the agent-transcript lookup of
  `code/code_wait.py:119-120`, both of which belong in `session_registry.py`. It changes no price, and both files are
  outside the scope.
