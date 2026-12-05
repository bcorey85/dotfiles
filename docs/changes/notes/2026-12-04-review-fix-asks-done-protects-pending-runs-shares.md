---
type: "Change"
change_type: "fixed"
title: "Review-fix asks-done protects pending runs, shares parent-held runs, and allows post-launch corrections"
description: "Split review_fix_asks.py by concern; refuse unrelated accepted rulings while a fix run is pending; share one unlaunched fix run across a packet and its held packet in both answer orders; allow post-launch --correct to print a further fix run for changed answers."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-04T22:16:47-06:00"}
seq: 16
kind: "fix"
components: ["script/review-fix"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_review_fix_ask_ruler.py::HeldAskTest.test_an_accepted_carried_ruling_is_refused_while_the_current_packets_run_is_pending"
---

## Change

- Split `claude/.claude/scripts/review/review_fix_asks.py` into `review_fix_asks.py`, `review_fix_correct.py`, and `review_fix_run.py` (all under 600 lines).
- Added per-packet launch tracking (`answered_held_packet`, `asks_launched`, `asks_pending_indexes`, `asks_launched_indexes`) in `lib/review_fix_names.py` and `review/review_fix_state.py`, updated on `clear_asks_launch_pending`.
- Refused `asks-done` when an unrelated packet would overwrite a pending fix run, exiting 2 with `StateRefusalError` naming the pending launch line to run first without appending "Fix the call and run it again." (and did the same for the retry replaced-findings exit 2 refusal).
- Shared one unlaunched fix run between a packet and its own held packet in both answer orders, keeping `fix-findings.md` on the second print, preserving failed held rows across `--correct`, checking `relaunch_args` before restore, and keeping `--packet` retry checks scoped to the named packet.
- Allowed `asks-done --correct` after a packet's fix run has launched, printing one further fix run carrying only the unlaunched changed answer(s) while moving any other packet's findings file aside instead of deleting it.
- Handled post-launch retries and held-only launch lines in `expected_run_lines`, preserved legacy launch fallback in `clear_asks_launch_pending`, included saved restored approval indexes in conflict checks, and updated `review_fix.py` CLI usage text.

## Evidence

judgment

## Result

All 590 tests across `test_review_fix_ask_ruler.py`, `test_review_fix_script.py`, `test_review_asks.py`, `test_review_fix_plan_impacts.py`, `test_review_fixes.py`, and `test_ruled_change_text.py` pass, and `bash tests/lint.sh` passes on all changed files.

## Watch

-

## Back-out

Revert the commit on `fix/review-fix-asks-batch`.
