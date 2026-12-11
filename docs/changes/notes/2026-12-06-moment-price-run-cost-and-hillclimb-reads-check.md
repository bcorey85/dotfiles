---
type: "Change"
change_type: "fixed"
title: "moment_price run-cost and hillclimb_reads check read agy reader usage and steering files"
description: "moment_price.py run-cost and hillclimb_reads.py check now read Antigravity CLI (agy) reader transcripts, compaction checkpoints, and loaded steering files even when CLAUDE_CODE_SESSION_ID is unset. Before, run-cost reported 0 tokens and check reported 0 steering files plus every page as not looked up."
generated: {"by": "antigravity/gemini-4", "at": "2026-12-06T23:44:34-06:00"}
seq: 43
kind: "fix"
components: ["script/moment-price", "script/hillclimb-reads", "script/steering-files"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_moment_price.py::MomentPriceTest.test_run_cost_reads_agy_readers_and_main_when_print_session_is_null"
---

## Change

- `lib/reader_compaction.py`: read print ids from `agy` `GENERIC` tool-result rows, recognize `agy` `CHECKPOINT` rows as compaction boundaries, and support `fallback_sessions` for unscoped print rows (upgrading `NOT_LOOKED_UP` only when a transcript holds the print as `HELD` or `LOST`).
- `lib/steering_files.py`: read loaded steering files from `agy` `USER_INPUT` skill markers (`The path to the skill file is:`) and `PLANNER_RESPONSE` `read_file` calls targeting steering paths (filtering out non-steering docs like proposals/change notes).
- `tools/hillclimb_reads.py`: pass the run's scope sessions as `fallback_sessions` to `reader_compaction.look_up`.
- `tools/moment_price.py`: scope `agy` message ids by file path so multiple reader transcripts do not overwrite each other's step indexes, pass fallback sessions into `reader_files_of_run`, and fall back to explicit run sessions for `main` when `scope.current` is null.

## Evidence

Hillclimb run `c01aa82e781d` on `agy` session `f98582d6-431f-4729-9c98-ed1043644b55` reported 0 tokens in `moment_price.py run-cost` and 0 steering files / 20 unverified reader pages in `hillclimb_reads.py check` (agent-evals #135).

## Result

On `c01aa82e781d`, `moment_price.py run-cost` now reports `21,386,844 tokens` (`readers: 77 calls`, `main: 50 calls`) and `hillclimb_reads.py check` lists all 8 loaded steering files with zero unverified reader pages.

## Watch

None: proved by unit tests and verified on real run `c01aa82e781d`.

## Back-out

Revert the `agy` support in `reader_compaction.py`, `steering_files.py`, `hillclimb_reads.py`, and `moment_price.py`.
