---
type: "Change"
change_type: "changed"
title: "Hillclimb records a sighting on each open match that clears the bar"
description: "Hillclimb runs build_queue.py sighting on open matches that clear the bar and lists them under Raised, adding each new sighting's measured cost into queue order."
generated: {"by": "antigravity/gemini-4", "at": "2026-12-04T12:05:10-06:00"}
seq: 8
kind: "user-rule"
components: ["skill/hillclimb", "script/build-queue"]
evidence: ["tests", "rule meter"]
watches: []
asked: "2026-11-30: record each repeated hillclimb sighting and its price on open queue items so recurring waste rises in the queue"
unmeasured: "3 runs per arm on one synthetic run (HC28); supportive-on/off both saw residual sighting wording in Queue/Report."
---

## Change

Added `build_queue.py sighting <slug> --run <id> --price '<line>'` in `agent-evals` (idempotent per run id, pushes to `bench-base` like `set`, summed into `measured_waste_tokens`) and updated `skills/hillclimb/SKILL.md` under `## Queue` and `## Report` so hillclimb records a sighting on every open `same idea` match that clears the bar (with no work text on the work machine) and lists it under `Raised`.

## Evidence

Unit tests in `agent-evals/bin/test_build_queue.py::SessionCostAndSightingsTest` (421/421 tests pass) and rule meter HC28, opus, 3 runs per arm (`agent-evals/findings/2026-12-04-hillclimb-hotfix-batch-rules-hc26-to-hc29-metered.md`).

## Result

HC28 complied in 1 of 3 on runs vs 0 of 3 off runs (`neutral` separated cleanly on vs off; `supportive` recorded sightings on both open matches due to the supportive suffix and residual wording in the off arm).

## Watch

Next hillclimb run hitting an open match: sighting is appended once per run id and raises the item's summed measured cost.

## Back-out

Revert the sighting bullet in `skills/hillclimb/SKILL.md` and the `sighting` subcommand in `agent-evals/bin/build_queue.py`.
