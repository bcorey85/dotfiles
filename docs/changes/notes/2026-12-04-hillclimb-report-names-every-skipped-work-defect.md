---
type: "Change"
change_type: "changed"
title: "Hillclimb report names every skipped work defect and the three costliest skipped waste moments"
description: "Under Skipped after the counts, hillclimb lists each skipped defect in the work and the three costliest skipped waste moments with their price lines while keeping the rest as counts."
generated: {"by": "antigravity/gemini-4", "at": "2026-12-04T12:05:10-06:00"}
seq: 7
kind: "user-rule"
components: ["skill/hillclimb"]
evidence: ["rule meter"]
watches: []
asked: "2026-11-30: narrow the skipped-counts-only ruling so skipped work defects and the three costliest skipped waste moments show in the report"
unmeasured: "3 runs per arm on one synthetic run (HC27); detector regex cut off at a Skipped sub-heading (0/3 vs 0/3) and hand-read was 2/3 vs 2/3 because the Queue pricing line remained in the off arm."
---

## Change

Updated the `Skipped` bullet in `## Report` and the pricing rule in `## Queue` of `skills/hillclimb/SKILL.md`: after the reason counts, list one line per skipped defect in the work (file, row, quote, skip reason) and one line per each of the three costliest skipped waste moments (moment, skip reason, open match queue file if any, and price line; price only these three), keeping every other skipped moment as a count.

## Evidence

Rule meter HC27, opus, 3 runs per arm (`agent-evals/findings/2026-12-04-hillclimb-hotfix-batch-rules-hc26-to-hc29-metered.md`).

## Result

HC27 scored 0 of 3 on vs 0 of 3 off by detector (sub-heading cutoff bug in `_section_body`) and 2 of 3 on vs 2 of 3 off by hand (both supportive and neutral runs produced the skipped defect lines and three priced skipped waste moments; the off arm still carried the Queue pricing clause).

## Watch

Next hillclimb run: skipped defects and up to three priced skipped waste moments appear under `Skipped`, with all other skipped items counted only.

## Back-out

Revert the `Skipped` bullet in `skills/hillclimb/SKILL.md`.
