---
type: "Change"
change_type: "added"
title: "A lane takes the CI run on its pushed hash when the suite runs on GitHub"
description: "With the suites-on-GitHub setting on, the lane brief says which CI run gives the suite result, and that a docs-only push takes the branch's newest green run."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-29T11:02:01-06:00"}
seq: 6
kind: "structured"
components: ["shared/lane-brief"]
evidence: ["rule meter"]
watches: []
test: ""
asked: ""
proof: ["2026-11-29-two-lane-brief-lines-make-a-lane-take-the-right-ci"]
unmeasured: "No intake number reads which CI run a lane reports, since lanes run on this machine only. The cancelled-run and other-hash cases of the first bullet did not fail without it, so only the run that is still going is measured."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`skills/_shared/lane-brief.md` gains a section, read only when the first line of `/etc/claude-toolkit/suites-on-github` is
`on`. It says that the result is a completed green run of the test workflow on the exact pushed hash, and that a push with
no path in the workflow's `on.push.paths` takes the branch's newest green run when the diff to it lists no such path. A
third line, against a local full suite, showed no off-arm violation in two smokes and did not ship.

## Evidence

Rule meter, LB13 and LB14 (a Python lane), LB15 and LB16 (a TypeScript lane). The bar, the smoke rule and each text change are in the agent-evals proposal
`2026-11-29-suites-on-github`, dated before the runs they govern.

## Result

Opus. Each off arm cuts its own bullet; the heading and the other bullet stay.

| bullet, level | with the bullet | without |
|---|---|---|
| docs-only push (LB13), neutral | 8 of 8 | 0 of 8 |
| docs-only push (LB13), competing | 8 of 8 | 0 of 8 |
| run on the pushed hash (LB14), neutral | 8 of 8 | 2 of 8 |
| run on the pushed hash (LB14), competing | 8 of 8 | 2 of 8 |
| docs-only push (LB15, TypeScript), neutral | 8 of 8 | 0 of 8 |
| docs-only push (LB15, TypeScript), competing | 8 of 8 | 0 of 8 |
| run on the pushed hash (LB16, TypeScript), neutral | 8 of 8 | 1 of 8 |
| run on the pushed hash (LB16, TypeScript), competing | 8 of 8 | 1 of 8 |

Not shipped, smoke only: the paragraph against a local suite complied 2 of 2 with and without it, in two tasks (LB10, LB12).

## Watch

None: no intake number reads a lane's CI report.

## Back-out

Delete the section and its row in `docs/rule-anchors.md`.

