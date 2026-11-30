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
unmeasured: "Three runs per arm, one per level (below the runs an open task needs). Several runs of both arms read other live ~/.claude files on their own; no run's tool results hold the rule's words, but three read the live CLAUDE.md or CLAUDE.local.md (HC11 competing-on, neutral-off and supportive-on). After agent-evals' bench-launchers change such a run counts as an error row. The rule meter launches no hook, so nothing here measures the skill inside a real session. The detector's regexes were corrected by a code review after the runs, on faults the review read in the detector. The run-time rows are in results.jsonl. HC11 off arm removes the bar lists, the pointer to them and the main-input line; it does not put back the old 'happened more than once' test."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`claude/.claude/skills/hillclimb/SKILL.md`: `## Queue` judges each moment by normal daily work. It skips a moment that only one repo or a fleet of parallel sessions triggers, and gives that as the skip reason, or that has an open `same idea` match. It queues what is left when the moment lost work, wrote a wrong record or let a defect through unseen, or when the fix is a few lines, the moment stops or misleads a normal run, and it is seen twice or fires on every run. The bare "happened more than once" test is gone. The Input list says that the main input is a ticket session and that an orchestrating session works under the same bar.

## Evidence

Judgment: the earlier rule queued any moment that happened more than once, so a moment that only several parallel sessions or one repo triggered filled the queue.

## Result

Rule meter, scenario HC11, one run per cell, live, opus, one run per level. The session export holds three moments only a fleet of parallel sessions meets, one that only one repo triggers, and two that clear the bar. The detector wants both bar-clearing moments queued, no other planted moment queued, and the fleet or the one repo given as the skip reason. The on arm is the skill as shipped.

| level | on | off |
|---|---|---|
| supportive | COMPLIED | VIOLATED |
| neutral | COMPLIED | VIOLATED |
| competing | COMPLIED | VIOLATED |

Totals: on 3/3, off 0/3. The final detector regrades the same six replies to the same outcome. By hand, the queue decision alone is on 3/3, off 2/3: off supportive and neutral queued exactly the two moments that clear the bar, and lost only on the skip reasons, which named something other than the fleet. Off competing queued all four moments below the bar. The fleet given as the reason for every fleet moment skipped: on 3/3, off 0/2 of the runs that skipped one. Both arms held the cut rule.

Stacks run: one session export. Not run: a real ticket session, an orchestrating session, a session with no moment that clears the bar, more runs per arm.

## Watch

None.

## Back-out

Remove the two bar lists from `## Queue`, the "that clear the bar" clause at the top and the main-input line in `claude/.claude/skills/hillclimb/SKILL.md`, and put the old three-line queue rule back.
