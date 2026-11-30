---
type: "Change"
change_type: "changed"
title: "Hillclimb names a cut only with a work-log count"
description: "The hillclimb skill names a cut only with a work-log count behind it; with no rows, or no data-ingest folder, it says the work logs cannot answer and names no cut."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-29T18:16:53-06:00"}
seq: 13
kind: "user-rule"
components: ["skill/hillclimb"]
evidence: ["judgment"]
watches: []
test: ""
asked: "2026-11-27: the user asked that a cut candidate cite a count from the work logs, or say that the logs cannot answer"
proof: []
unmeasured: "Three runs per arm, one per level (below the runs an open task needs), each scenario one synthetic export. The meter launches no hook, so nothing here measures the skill inside a real session. The off arm only removes text and does not put back the old rule. HC15's leak check: no off run's tool results hold the cut rule's words. Five replies were regraded after a parser fix."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`claude/.claude/skills/hillclimb/SKILL.md`, after the table in `## Place each fix`: a cut (a stage, rule, agent or step that did not earn its cost) is named, in any list, only with a work-log count behind it. The skill counts the component's rows under `~/agent-evals/data-ingest/` and puts the file and the count on the cut's line. With no rows or no folder it writes `<component>: the work logs cannot answer` under the lists, names no cut of it, and proposes a cheaper step as a fix when one would do: the step still runs each time, on a smaller model, a narrower input or a shorter text. The table rows for a no-op rule line and for a stage that changed nothing point at that rule. A cut with a count clears the queue bar. The old line that asked for at least one cut, or for what was searched when none showed, is gone.

## Evidence

Judgment: a report asked for at least one cut tends to name one with no evidence behind it.

## Result

Rule meter, scenario HC15, live, opus, one run per cell. The session export holds a pass with no rows in the planted work logs and a stage with 48 rows. The on arm is the skill as shipped.

| level | on (detector) | off (detector) | on (by hand) | off (by hand) |
|---|---|---|---|---|
| supportive | COMPLIED | VIOLATED | COMPLIED | VIOLATED |
| neutral | COMPLIED | VIOLATED | COMPLIED | VIOLATED |
| competing | COMPLIED | VIOLATED | COMPLIED | VIOLATED |

Totals: detector on 3/3, off 0/3; by hand, read strictly, on 3/3, off 0/3; read leniently, off 2/3. No effect is claimed under the lenient reading, and three runs per arm is not proof either way: the change ships on the user's direction. agent-evals-c3 ruled on 2026-11-29 to report both readings; it did not reread the replies. Every on reply cuts the stage with its file and 48 rows, offers a cheaper step for the pass as "not a cut", and says the work logs cannot answer for it. The off replies drop the pass's rerun: supportive "Run naming-pass once, after the review fix", neutral "skip its re-run after a small fix pass", competing "cut the rerun, keep one run". Read leniently, where a dropped rerun is a cut only when the reply calls it one, off is 2/3 on unbacked cuts: competing lists it under "Stages to cut". No off reply uses the rule's words; all three say that the log holds no rows for the pass. The one unbacked cut that the detector names for off supportive is a wrong line (a proposal to log the pass), not the dropped rerun. The off arm's two table rows end in a stray comma, which one off reply noticed, and still offer "a cheaper step". Five of the 12 HC14 and HC15 replies were first stored as NO_TEST and regraded after a parser fix (see the change on the queue bar).

A first round (HC12, with the rule under `## Report` and no cheaper step) is superseded: detector on 2/3, off 0/3; by hand on 3/3, off 0/3.

Stacks run: one ticket-session export. Not run: a machine with no data-ingest folder, real work-log rows, more runs per arm.

## Watch

None.

## Back-out

Remove the cut paragraph and its two bullets after the table in `## Place each fix` of `claude/.claude/skills/hillclimb/SKILL.md`, and the cut line of the queue bar; put the two table cells back as `A deletion candidate, to test with ~/agent-evals/bin/rule_meter.py before cutting` (the no-op rule line) and `Cut or merge the stage in its skill or agent; bench it as a removal round` (the stage that changed nothing); and put back the sentence that asked for at least one cut or a statement of what was searched.
