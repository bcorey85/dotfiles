---
type: "Change"
change_type: "added"
title: "Auto-close open agent-evals queue items when a dotfiles lane lands"
description: "land_lane.py and merge_gate.py close open agent-evals queue items named by the landed lane's change notes or ticket."
generated: {"by": "antigravity/gemini", "at": "2026-12-04T00:00:00-06:00"}
seq: 22
kind: "fix"
components: ["script/merge-gate", "script/land-lane"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_land_queue_close.py::LandQueueCloseTest::test_closes_open_items_from_change_note_list_and_lane_ticket_skipping_closed"
---

## Change

Added `claude/.claude/scripts/lib/land_queue_close.py` and called it from `land_lane.py` and `merge_gate.py` right after the push to `<remote>/<base>` and pull of the main checkout succeed. It collects queue slugs from both `queue:` frontmatter (single string or list) on added/modified change notes in the landed diff and `Source: ~/agent-evals/queue/<slug>.md` lines in any lane ticket (`00-ticket.md`), skips already-closed items, and runs `build_queue.py set <slug> --status done --outcome "dotfiles <base> <short> (<note_stem>)"`. Failures print a warning with the exact rerun command and never fail the already-pushed landing.

## Evidence

Multiple queue items whose fixes had already landed on dotfiles master remained open in `agent-evals/queue/` because landing a lane never closed its queue items.

## Result

Landing a dotfiles lane through either `merge_gate.py` or `land_lane.py` automatically closes its open agent-evals queue items with the landed commit hash and change-note stem.

## Watch

-

## Back-out

Revert the commit in `land_lane.py`, `merge_gate.py`, and remove `lib/land_queue_close.py`.
