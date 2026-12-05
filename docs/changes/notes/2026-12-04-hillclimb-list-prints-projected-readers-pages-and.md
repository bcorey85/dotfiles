---
type: "Change"
change_type: "changed"
title: "Hillclimb list prints projected readers, pages and tokens before readers start"
description: "hillclimb_reads.py list prints projected readers, pages, Sonnet tokens and main turns before any reader starts, using the per-page rate measured from run 11da15ff8f47."
generated: {"by": "antigravity/gemini-4", "at": "2026-12-04T16:25:56-06:00"}
seq: 9
kind: "fix"
components: ["script/hillclimb-reads", "skill/hillclimb"]
evidence: ["judgment"]
watches: []
test: ""
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`tools/hillclimb_reads.py` prints a `projected cost:` line in `list` output right after `transcripts: <N>` with the reader count (one per group), total pages, projected Sonnet reader tokens (`fresh / cache read / output`), and projected main-session turns (`2 * readers`).

Per-page rate taken from run `11da15ff8f47`'s measured reader totals (`moment_price.py run-cost 11da15ff8f47`, 993 pages across 146 Sonnet readers / 1,455 calls: 11,115,168 fresh, 87,281,686 cache read, 580,252 output = 98,977,106 total):

- `READER_FRESH_PER_PAGE = 11_194` (11,115,168 / 993)
- `READER_CACHE_READ_PER_PAGE = 87_897` (87,281,686 / 993)
- `READER_OUTPUT_PER_PAGE = 584` (580,252 / 993)
- Total: `99,675` Sonnet tokens/page (`11,194 + 87,897 + 584`), plus `MAIN_TURNS_PER_READER = 2` main turns per reader.

`skills/hillclimb/SKILL.md` is unchanged: the skill says nothing more than `list` prints, and a run still starts with no question to the user.

## Evidence

Run `11da15ff8f47` measured totals from `moment_price.py run-cost 11da15ff8f47` and `run.json` (993 pages, 134 groups, 146 readers). No new test was added because the line is informational and does not meet the tests-are-not-free bar.

## Result

All 103 existing tests in `test_hillclimb_reads.py` (93), `test_run_rendering.py` (9) and `test_hillclimb_skill_text.py` (1) pass, `tests/lint.sh` and `tests/duplicate_code.py` pass, and a live `list` on a real 13-page session prints `projected cost: 2 readers, 13 pages, ~1,295,775 Sonnet tokens (145,522 fresh / 1,142,661 cache read / 7,592 output), ~4 main turns`.

## Watch

Next hillclimb run: verify the `projected cost:` line appears in `list` output before readers launch and tracks actual `moment_price.py run-cost` reader totals.

## Back-out

Revert the `projected_cost_line` change in `claude/.claude/scripts/tools/hillclimb_reads.py` and remove this change note.
