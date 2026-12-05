---
type: "Change"
change_type: "fixed"
title: "moment_price prices exact rows or call ids, marks whole-window prices, and reports run cost"
description: "Live-session pricing accepts exact transcript rows or call ids so unrelated calls in the same window add nothing, window-only prices label themselves (whole window), and run-cost prints the run's own reader and main-session tokens."
generated: {"by": "antigravity/gemini-4", "at": "2026-12-04T11:57:00-06:00"}
seq: 2
kind: "fix"
components: ["script/moment-price", "skill/hillclimb"]
evidence: ["tests"]
watches: []
test: "tests/scripts/test_moment_price.py::MomentPriceTest::test_rows_and_call_ids_price_only_selected_calls_not_others_in_window"
---

## Change

`tools/moment_price.py` adds `--rows <spec>` (with optional `--file <name>`) and `--call <id>` to `price --session <id>`, mapping transcript row numbers, `message.id`, and `tool_use`/`tool_result` ids to their exact assistant calls so other calls in the same window add nothing. Window-only `--since`/`--until` labels append `(whole window)`. A new `run-cost <run-id>` verb reads `run.json` and `reads.jsonl` to print one line with the run's own reader and main-session tokens by model (`hillclimb_reads.py` records `started_epoch` on new runs). `skills/hillclimb/SKILL.md` directs callers to prefer `--rows`/`--call` and print `run-cost` in the report.

## Evidence

Unit tests in `tests/scripts/test_moment_price.py` covering `--rows` (including `tool_result` row mapping), `--call`, `(whole window)` labels, and `run-cost`.

## Result

All 77 tests in `tests/scripts/test_moment_price.py` pass and `tests/lint.sh` is clean.

## Watch

Next hillclimb run: moment prices cite rows/calls instead of whole windows, and the report includes the `run <id> cost` line.

## Back-out

Revert the `moment_price.py` and `hillclimb_reads.py` commit.
