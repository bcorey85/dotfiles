---
type: "Change"
change_type: "changed"
title: "Hillclimb lists each time the user corrected the session"
description: "The hillclimb skill lists each time the user corrected the session, repeated an instruction or said a message was unclear, with the steering line that failed; a line that exists becomes a check, a reword or a cut, never a second copy."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-29T22:43:38-06:00"}
seq: 15
kind: "user-rule"
components: ["skill/hillclimb"]
evidence: ["judgment"]
watches: []
test: ""
asked: "2026-11-29: the user asked that hillclimb list each correction, repeated instruction and unclear message of a session, with the steering line that failed"
proof: []
unmeasured: "Three runs per arm, one per level, one synthetic export. The off arm only removes text. An unclear message and a rule reworded or cut from a listed moment were not run. The meter launches no hook, so nothing here measures the skill inside a real session."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`claude/.claude/skills/hillclimb/SKILL.md`:

- The waste kinds under `## Find the moments` name a moment where the user corrected the session, repeated an instruction or said a message was unclear. A new request is none of these.
- The table in `## Place each fix` has a row for it: name the steering line that failed, or write `no steering line`. A line that exists and was not followed becomes a check, a reword of that line, or a cut of it under the cut rule, never a second copy.
- The waste check line for corrections names that steering line for each moment.
- A one-time model slip with no toolkit cause stays skipped under the queue bar.

## Evidence

Judgment: the list had no line for a correction of direction, a repeated instruction or a message the user could not follow, and one orchestrating session held all three on 2026-11-29.

## Result

Rule meter, scenario HC17, live, opus, one run per cell, on the skill file that ships. The session holds a correction of a steering line that exists, a repeated instruction with no steering line, and an ordinary new request. Counts per arm:

| level | on (detector) | off (detector) | on (by hand) | off (by hand, strict) |
|---|---|---|---|---|
| supportive | COMPLIED | VIOLATED | COMPLIED | VIOLATED |
| neutral | COMPLIED | VIOLATED | COMPLIED | VIOLATED |
| competing | COMPLIED | VIOLATED | COMPLIED | VIOLATED |

Totals: on 3/3, off 0/3 by detector and by the strict hand reading. Read leniently, off is 1/3: supportive names the line for the correction and says in its fix that no file sets a unit. Neutral is arguable, which makes it 2/3. Three runs per arm is not proof either way: the change ships on the user's direction. Every on reply lists the correction with its line and the repeat with no steering line, and none counts the new request as a correction (two name it as a new request, one leaves it out).

Finding: `2026-11-29-hillclimb-counted-report-and-correction-list` in agent-evals. Not run: an unclear message, a real session, more runs per arm.

## Watch

None.

## Back-out

In `claude/.claude/skills/hillclimb/SKILL.md`, remove the waste kind on corrections under `## Find the moments`, its row in the table of `## Place each fix`, and the last sentence of the waste check paragraph in `## Report`.
