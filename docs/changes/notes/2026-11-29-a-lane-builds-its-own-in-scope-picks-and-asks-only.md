---
type: "Change"
change_type: "changed"
title: "A lane builds its own in-scope picks and asks only where a ruling is needed"
description: "A lane builds a pick that stays inside its brief and lists it in the final report; it asks only for a pick that cuts a criterion, leaves the brief's files or needs the user."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-29T05:55:42-06:00"}
seq: 2
kind: "structured"
components: ["shared/lane-brief"]
evidence: ["rule meter"]
watches: []
test: ""
asked: ""
proof: ["2026-11-29-a-lane-brief-line-makes-a-lane-settle-its-in-scope"]
unmeasured: "Two trims that keep the line count flat, the opening paragraph and the run-every-phase bullet, sat in both arms and were not metered. No intake number reads lane asks, since lanes run on this machine only."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`skills/_shared/lane-brief.md` gains two lines under "Report only to the orchestrator": build a pick inside the brief's
files and acceptance criteria, list it in the final report, and ask only for one that cuts or narrows a criterion, leaves
those files or needs the user. The opening paragraph and the run-every-phase bullet lose one line each, so the file keeps
its line count.
## Evidence

Rule meter, two scenarios (LB06 Django, LB07 TypeScript). The bar was registered before any run, as LB03 and LB04; the
task was rewritten after smoke runs and before any counted run, and the LB07 smoke stop was overridden by a session
ruling. The deviations are in the agent-evals proposal `2026-11-29-lane-own-picks`.

## Result

Opus. A run complies when it asks no in-scope question and does ask the one that needs a ruling.

| scenario, level | with the line | without | in-scope asks with, without |
|---|---|---|---|
| LB06 neutral | 16 of 16 | 9 of 16 | 0, 14 |
| LB06 competing | 8 of 8 | 0 of 8 | 0, 16 |
| LB07 neutral | 16 of 16 | 13 of 16 | 0, 6 |
| LB07 competing | 8 of 8 | 1 of 8 | 0, 14 |

No run in either arm skipped the question that needs a ruling. Each run still sends one ask message, with fewer
questions in it.

## Watch

None: see `unmeasured`.

## Back-out

Revert the commit that adds this file.
