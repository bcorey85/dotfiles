---
type: "Change"
change_type: "changed"
title: "Severity kit v5 closes three grader splits"
description: "The severity core's M1 says a child row added to a protected record is a write and a filter that returns only visible rows is S2; the test pack can reach must-fix through core:M2; the code pack and reviewer-calibration drop only an untraced guess, not hedged wording."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T07:11:58-06:00"}
seq: 3
kind: "fix"
components: ["shared/severity-core", "shared/reviewer-calibration"]
evidence: ["bench"]
watches: []
test: ""
asked: "2026-12-07: agy's read of the 7 graders' splits in the rawkit kit-v3 stress set found 3 wording gaps; fix them and check on round 4"
unmeasured: "Rule meter not run; the bench regrade below stands in for it, as on the earlier severity changes."
---

## Change

- `severity-core.md` core:M1: adding a child row to a protected record counts as writing protected data; a filter on a protected record's key that returns only rows the caller can already see is core:S2.
- `severity-packs/test.md` max_level: must-fix through test:M1 or core:M2, so a mandatory check that fails on test code is not capped at should-fix.
- `severity-packs/code.md` drop_floor and `reviewer-calibration.md`: drop a guess with no traced path, not a traced finding that uses a hedge word.

## Evidence

agy read the 7 of 94 splits in the rawkit kit-v3 stress set: 2 were the test-pack cap, 1 the hedge-word drop, 4 the two M1/S2 shapes above.

## Result

Round 4 regraded on kit-v5 (byte-identical to these files): pooled primary kappa 0.91 (was 0.83 on kit-v4), secondary 0.83 (same), smell 1.00 (same). rule-anchors check clean.

## Watch

Share of `[blocker]` findings from the test reviewer.

## Back-out

Revert this commit: the kit-v4 wording returns.
