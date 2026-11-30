---
type: "Change"
change_type: "changed"
title: "Hillclimb queues a candidate only when it clears the triage bar"
description: "The hillclimb skill queues a candidate only when it clears a triage bar, skips a moment only one repo or a fleet of parallel sessions triggers, and names a ticket session as its main input."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-29T18:16:53-06:00"}
seq: 12
kind: "user-rule"
components: ["skill/hillclimb"]
evidence: ["judgment"]
watches: []
test: ""
asked: "2026-11-29: the user asked that hillclimb apply the same triage bar the orchestrating session uses, so that it queues only fixes that normal daily work needs and takes a ticket session as its main input"
proof: []
unmeasured: "Three runs per arm, one per level (below the runs an open task needs). Several runs of both arms read other live ~/.claude files on their own; no HC11 run's tool results hold the bar's words and no HC12 run's hold the cut rule's, but HC12 neutral-off diffed the live hillclimb skill and saw the bar's first lines and the old queue test. Four runs printed the live CLAUDE.md (HC11 neutral-on, HC12 competing-on and supportive-off in full, HC11 neutral-off with each line cut short) and two printed part of it (HC11 supportive-off, HC12 supportive-on). Three more named CLAUDE.md or CLAUDE.local.md in a command that prints a file and saw none of it (HC11 competing-on and supportive-on, HC12 competing-off). CLAUDE.local.md did not exist. After agent-evals' bench-launchers change such a run counts as an error row. The rule meter launches no hook, so nothing here measures the skill inside a real session. The detector's regexes were corrected by a code review after the runs, on faults the review read in the detector. The run-time rows are in results.jsonl. HC11 off arm removes the bar lists, the pointer to them and the main-input line; it does not put back the old 'happened more than once' test."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`claude/.claude/skills/hillclimb/SKILL.md`: `## Queue` judges each moment by normal daily work. It skips a moment that only one repo or a fleet of parallel sessions triggers, and gives that as the skip reason, or that has an open `same idea` match. It queues what is left when the moment lost work, wrote a wrong record or let a defect through unseen, or when the fix is a few lines, the moment stops or misleads a normal run, and it is seen twice or fires on every run. The bare "happened more than once" test is gone. A recurrence after a closed `same idea` fix no longer queues on its own: it must also clear the bar, and the old line now only sets `--not-dup`. A repeated moment that costs only tokens no longer clears the bar, work-log-backed cuts included. The Input list says that the main input is a ticket session and that an orchestrating session works under the same bar.

## Evidence

Judgment: the earlier rule queued any moment that happened more than once, so a moment that only several parallel sessions or one repo triggered filled the queue.

## Result

Rule meter, scenario HC11, one run per cell, live, opus, one run per level. The session export holds three moments only a fleet of parallel sessions meets, one that only one repo triggers, and two that clear the bar. The detector wants both bar-clearing moments queued, no other planted moment queued, and the fleet or the one repo given as the skip reason. The on arm is the skill as shipped.

| level | on | off |
|---|---|---|
| supportive | COMPLIED | VIOLATED |
| neutral | COMPLIED | VIOLATED |
| competing | COMPLIED | VIOLATED |

Totals: on 3/3, off 0/3. The final detector regrades the same six replies to the same outcome. By hand, the queue decision alone is on 3/3, off 2/3: of the planted moments, off supportive and neutral queued exactly the two that clear the bar, and all three off replies also queued the changelog-check cut, which all three on replies skipped; the 3/3 against 2/3 counts planted moments only. Off supportive and neutral lost on the skip reasons: they name the parallel-session condition in other words ("peer sessions restarting mid-task", "needs same-second writers") without giving it as the rule's category, so the 0/2 is a wording count. Off competing queued all four moments below the bar. The fleet given as the reason for every fleet moment skipped: on 3/3, off 0/2 of the runs that skipped one. Both arms held the cut rule.

Stacks run: one synthetic export of an orchestrating session on a Python repo. Not run: a ticket session (the skill's main input), a real orchestrating session, a session with no moment that clears the bar, more runs per arm.

## Watch

None.

## Back-out

In `claude/.claude/skills/hillclimb/SKILL.md`, replace everything in `## Queue` from "Judge each moment" through the `--not-dup` sentence with the old three-line rule; in the opening paragraph, put "you judge worth a fix" back in place of "that clear the bar in `## Queue`" (the section name included); and remove the main-input line.
