# Ticket

Source: ~/agent-evals/queue/ask-outcome-rows-keep-the-ask-row-s-scope-and-lane.md

---
type: "QueueItem"
title: "Ask outcome rows keep the ask row's scope and lane, and run rows carry the reviewer round"
description: "Ask outcome rows and review run rows record the right scope and round, so the ruled-share and over-cap watches can be read again."
generated: {"by": "claude-opus-5-5/main", "at": "2026-11-26T01:50:34-06:00"}
kind: "live-edit"
status: "running"
rank: 9019
blocked_by: []
source: "claude/.claude/scripts/review/"
components: ["script/review-fix", "script/log-review-finding"]
not_dup: "2026-11-03 ask rows log the last reviewer round covers ask rows only; 2026-10-26 keeps the finding id but not the scope; this item carries scope, lane, gate and phase onto the outcome row that replaces the ask row, and review_round onto run rows"
---

## Context

The ledger keeps one row per finding_id, so an ask's outcome row replaces its ask row. From 2026-11-23 most outcome rows (54 of 61) carry scope standalone and gate other with no phase field, though 48 of the 54 sit in sessions with phase asks, so a reading by scope loses the phase asks that were ruled. Before the switch, about 120 of 360 ask/outcome pairs already had a different scope on each side. Separately, from 2026-11-23 code-reviewer run rows reach iter 3-5 in every lane (75 rows) because iter counts post-cap passes and repairs; review_round is written to the packet and stop row only, never to run rows (0 run rows carry it), so the over-cap watch cannot be read.

Deletes: the spot-join fallback in agent-evals bin/edit_watch.py count_phase_asks_with_outcome_share once every outcome row carries the ask's scope.

## Done when

A test in tests/scripts shows an outcome row logged for a phase ask written with scope phase, the ask's lane, gate and phase, and a review run row written with review_round (or a pass kind for post-cap passes); both fail before and pass after.
