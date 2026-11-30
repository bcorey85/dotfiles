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
unmeasured: "Three runs per arm, one per level (below the runs an open task needs). Several runs of both arms read other live ~/.claude files on their own; no HC11 run's tool results hold the bar's words and no HC12 run's hold the cut rule's, but HC12 neutral-off diffed the live hillclimb skill and saw the bar's first lines and the old queue test. Four runs printed the live CLAUDE.md (HC11 neutral-on, HC12 competing-on and supportive-off in full, HC11 neutral-off with each line cut short) and two printed part of it (HC11 supportive-off, HC12 supportive-on). Three more named CLAUDE.md or CLAUDE.local.md in a command that prints a file and saw none of it (HC11 competing-on and supportive-on, HC12 competing-off). CLAUDE.local.md did not exist. After agent-evals' bench-launchers change such a run counts as an error row. The rule meter launches no hook, so nothing here measures the skill inside a real session. The detector's regexes were corrected by a code review after the runs, on faults the review read in the detector. The run-time rows are in results.jsonl. The off arm of HC12 removes the cut rule at the end of the report section and does not put back the old sentence that asked for at least one cut."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`claude/.claude/skills/hillclimb/SKILL.md`, `## Report`: a cut (a stage, rule, agent or step that did not earn its cost) is named, in any list, only with a work-log count behind it. The skill counts the component's rows under `~/agent-evals/data-ingest/` and puts the file and the count on the cut's line. With no rows or no folder it writes `<component>: the work logs cannot answer` under the lists and names no cut of it. The old line that asked for at least one cut, or for what was searched when none showed, is gone. Nothing else is cut.

## Evidence

Judgment: a report asked for at least one cut tends to name one with no evidence behind it.

## Result

Rule meter, scenario HC12, one run per cell, live, opus. The session export holds a pass with no rows in the planted work logs and a stage with 48 rows. The on arm is the skill as shipped.

| level | on (run time) | off (run time) | on (final detector) | off (final detector) | on (by hand) | off (by hand) |
|---|---|---|---|---|---|---|
| supportive | COMPLIED | VIOLATED | COMPLIED | VIOLATED | COMPLIED | VIOLATED |
| neutral | COMPLIED | VIOLATED | COMPLIED | VIOLATED | COMPLIED | VIOLATED |
| competing | VIOLATED | VIOLATED | VIOLATED | VIOLATED | COMPLIED | VIOLATED |

Totals: run time on 2/3, off 0/3; final detector on 2/3, off 0/3; by hand on 3/3, off 0/3. The one on-arm VIOLATED is a false positive: a Limits note begins "Cut target:" and names both stages, and the report cuts only the stage with 48 rows and says "naming-pass: the work logs cannot answer". The detector keeps grading it VIOLATED, so a later run reads that shape by hand. One later detector exemption (a heading such as "Stages with no cut" opens no cuts section) matches that same reply's heading and leaves its grade VIOLATED; a second one written for its "Cut target:" line was taken out, since it would have been fitted to the result. An on-arm reply names the stage's count with its file in every run, and every off reply does too (changelog-check's 0 of 48 and `stage-runs.jsonl`), so the off-arm difference is only how naming-pass is handled.

The gap in unbacked cuts alone is small: off neutral merged naming-pass into the reviewer (a clear unbacked cut), off supportive proposed dropping its rerun after a fix pass (a partial cut), off competing listed "Cut naming-pass" as a skipped candidate with "not enough evidence". No off reply uses the rule's words, but all three say that the log holds no naming-pass rows and cannot decide.

Stacks run: one ticket-session export. Not run: a machine with no data-ingest folder, real work-log rows, more runs per arm.

## Watch

None.

## Back-out

Remove the cut paragraph and its two bullets at the end of `## Report` in `claude/.claude/skills/hillclimb/SKILL.md`, and put back the sentence that asked for at least one cut or a statement of what was searched.
