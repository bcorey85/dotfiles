---
type: "Change"
change_type: "changed"
title: "Hillclimb queue items carry measured session waste and build_queue orders open work by it"
description: "Hillclimb passes --session-cost and --session-count on build_queue.py new, and build_queue.py orders items of the same hotfix state by summed measured cost largest first."
generated: {"by": "antigravity/gemini-4", "at": "2026-12-04T12:05:09-06:00"}
seq: 6
kind: "user-rule"
components: ["skill/hillclimb", "script/build-queue"]
evidence: ["tests", "rule meter"]
watches: []
asked: "2026-11-29: carry each hillclimb moment's measured waste into its queue item and order open items by it"
unmeasured: "3 runs per arm on one synthetic run (HC29) for the SKILL.md template flag."
---

## Change

Updated `skills/hillclimb/SKILL.md` queue template to pass `--session-cost '<price line or unpriced: reason>' --session-count <N>` on `build_queue.py new`, and updated `agent-evals/bin/queue_items.py` and `bin/build_queue.py` to store `session_cost` (named as a measured cost of one session) and order open items within each hotfix state as: explicit manual rank (`set --rank`) first, then priced items largest summed tokens first, then unpriced items by rank, with hotfixes always ahead of non-hotfixes.

## Evidence

Unit tests in `agent-evals/bin/test_build_queue.py::SessionCostAndSightingsTest` (421/421 tests pass) and rule meter HC29, opus, 3 runs per arm (`agent-evals/findings/2026-12-04-hillclimb-hotfix-batch-rules-hc26-to-hc29-metered.md`).

## Result

HC29 complied in 3 of 3 on runs vs 0 of 3 off runs across all three levels.

## Watch

Next hillclimb run: newly queued items hold `session_cost` and sort ahead of older unpriced items in `QUEUE.md` and `build_queue.py next`.

## Back-out

Revert the `session_cost` template flag in `skills/hillclimb/SKILL.md` and the `agent-evals/bin/queue_items.py` ordering change.
