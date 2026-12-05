---
type: "Change"
change_type: "changed"
title: "Hillclimb raises an open match that loses work, writes a wrong record, or ships unseen"
description: "When an open same-idea match loses work, writes a wrong record, or ships a defect unseen and is not yet a hotfix, hillclimb marks it with build_queue.py set --hotfix and lists it under Raised."
generated: {"by": "antigravity/gemini-4", "at": "2026-12-04T12:05:09-06:00"}
seq: 5
kind: "user-rule"
components: ["skill/hillclimb"]
evidence: ["rule meter"]
watches: []
asked: "2026-11-29: raise an open match that loses work, writes a wrong record, or ships unseen to hotfix instead of skipping it"
unmeasured: "3 runs per arm on one synthetic run (HC26); competing-on noted the --hotfix command while placing the entry under Skipped."
---

## Change

Added the open-match hotfix rule under `## Queue` in `skills/hillclimb/SKILL.md`: when an open `same idea` match loses work, writes a wrong record, or ships a defect unseen and is not yet a hotfix, mark it with `build_queue.py set <slug> --hotfix "<reason>"` (stating only what the session shows, with any inferred part marked inferred) and list it under `Raised`.

## Evidence

Rule meter HC26, opus, 3 runs per arm (`agent-evals/findings/2026-12-04-hillclimb-hotfix-batch-rules-hc26-to-hc29-metered.md`).

## Result

HC26 complied by detector in 2 of 3 on runs vs 1 of 3 off runs (3 of 3 on vs 1 of 3 off issued the `--hotfix` command on `review-credit-dirty-tree` and 0 of 3 marked fleet-only `claim-row-parallel-lock`).

## Watch

Next hillclimb run meeting an open non-hotfix defect that loses work or writes a wrong record.

## Back-out

Revert the open-match hotfix bullet in `skills/hillclimb/SKILL.md`.
