---
type: "Change"
change_type: "changed"
title: "Hillclimb queue template: Done when asks for a command or file read"
description: "The Done when line of the hillclimb queue template asks for a command or a file read that shows the result, and names a test only for a bug that loses work, writes a wrong record, crashes or ships a defect unseen."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-11-30T16:04:32-06:00"}
seq: 9
kind: "fix"
components: ["skill/hillclimb"]
evidence: ["search", "rule meter"]
watches: []
test: ""
asked: ""
proof: []
unmeasured: "3 runs per arm, one at each level, on one synthetic run. The off arm removes the line, so it does not test the replaced wording."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

The Queue template in the hillclimb skill asks under `## Done when` for a command or a file read that shows the result. It names a test only for a bug that loses work, writes a wrong record, crashes or ships a defect unseen. It no longer asks for a check that fails before and passes after.

## Evidence

A search of the skill file finds the new line and no longer finds the old one. Rule meter HC23, opus, 3 runs per arm: agent-evals findings/2026-11-30-hillclimb-moments-report-steering-answers-and-done.md.

## Result

HC23 complied by machine in 1 of 3 runs with the line and 0 of 3 without. Read by hand it is 2 of 3 and 0 of 3: the detector missed a file read named with no backticks. The third run asked for the existing test suite on a cut. Without the line the heading stays empty.

## Watch

The next hillclimb run: a queue item's Done when line names a command or a file read.

## Back-out

Revert the Phase 4 commit.
