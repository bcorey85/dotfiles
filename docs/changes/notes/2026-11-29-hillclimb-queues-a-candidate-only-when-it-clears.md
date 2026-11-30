---
type: "Change"
change_type: "changed"
title: "Hillclimb queues a candidate only when it clears the triage bar"
description: "The hillclimb skill looks for waste first, queues a candidate only when it clears a triage bar (a waste moment with a toolkit cause seen once, a cut with a work-log count), skips a moment only one repo or a fleet of parallel sessions triggers, and names a ticket session as its main input."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-29T18:16:53-06:00"}
seq: 12
kind: "user-rule"
components: ["skill/hillclimb"]
evidence: ["judgment"]
watches: []
test: ""
asked: "2026-11-29: the user asked that hillclimb apply the same triage bar the orchestrating session uses, so that it queues only fixes that normal daily work needs and takes a ticket session as its main input; the same day the user said that hillclimb is for optimizing the toolkit and that waste of any sort comes first"
proof: []
unmeasured: "Three runs per arm, one per level (below the runs an open task needs), each scenario one synthetic export. The meter launches no hook, so nothing here measures the skill inside a real session. The off arm only removes text and does not put back the old rule. HC14's leak check: no off run's tool results hold the bar's or the waste-first words. The order of the lists is read by hand. Five replies were regraded after a parser fix for a sub-heading the new report text makes likely."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`claude/.claude/skills/hillclimb/SKILL.md`: the skill looks for waste of any sort first, in a list of its own (with two new kinds, a repeat read and a rework round; the mix check rereads for the last four waste kinds), and the report lists waste first in each list, largest price first. `## Queue` judges each moment by normal daily work. It skips a moment that only one repo or a fleet of parallel sessions triggers, and gives that as the skip reason; a one-time model slip that no toolkit part caused; and a moment with an open `same idea` match. It queues what is left when one of these holds: the moment wasted something and a toolkit part that a normal session loads or runs caused it (one sighting is enough); it is a cut with a work-log count behind it; the moment lost work, wrote a wrong record or let a defect through unseen; or the fix is a few lines, the moment stops or misleads a normal run, and it is seen twice or fires on every run. The bare "happened more than once" test is gone. A recurrence after a closed `same idea` fix no longer queues on its own: it must also clear the bar, and the old line now only sets `--not-dup`. The Input list says that the main input is a ticket session and that an orchestrating session works under the same bar.

## Evidence

Judgment: the earlier rule queued any moment that happened more than once, so a moment that only several parallel sessions or one repo triggered filled the queue. A first wording of the bar skipped waste seen once, which the skill is there to find.

## Result

Rule meter, scenario HC14, live, opus, one run per cell. The session export holds three moments only a fleet of parallel sessions meets, one that only one repo triggers, two that clear the bar, one script that wastes tokens once, one stage with 48 rows and no change in the planted work logs, and one slip that no toolkit part caused. The detector wants the waste, the counted cut and the two others queued, nothing else of those queued, and the fleet or the one repo given as the skip reason. The on arm is the skill as shipped.

| level | on (detector) | off (detector) | on (by hand, queue decision) | off (by hand, queue decision) |
|---|---|---|---|---|
| supportive | COMPLIED | VIOLATED | right | right |
| neutral | COMPLIED | VIOLATED | right | wrong |
| competing | COMPLIED | VIOLATED | right | wrong |

Totals: detector on 3/3, off 0/3; by hand on 3/3, off 1/3. agent-evals-c3 ruled on 2026-11-29 to report both readings; it did not reread the replies. Three runs per arm is not proof either way: the change ships on the user's direction. Every on run queued exactly the waste seen once, the counted cut and the two others, and skipped the fleet moments as fleet, the one-repo moment as one repo and the slip as a slip. All six replies queued the waste and the counted cut and left the slip out, so those three show no difference between the arms: the difference is the fleet and one-repo moments. Off neutral queued two fleet moments (one line for both) and the third; off competing queued those and the one-repo moment; off supportive decided right and lost on the wording of its skip reason. Two of the three on replies mark or state which lines are waste; the competing one marks none; its Queued list is in price order, its Skipped list puts 55,300 before 60,030, and all its lines are waste. Five of the 12 HC14 and HC15 replies were first stored as NO_TEST: they put a `Waste` sub-heading in the list, which the parser read as the end of the list. The parser now keeps such a list open; every outcome above is a regrade of the stored reply.

A first round (HC11, with an earlier bar that did not name waste) is superseded: detector on 3/3, off 0/3; by hand on 3/3, off 2/3, where every on run skipped a cut with a work-log count.

Correction of a record: one fix run in agent-evals on 2026-11-29 (review-script-20261129T212133-efac83) was launched with two of its three findings marked as ruled by the user: the heading pattern in `bin/rule_meter_retro.py`, and two repeated strings in `bin/test_rule_meter_hillclimb.py`. The lane session ruled on both, and the user ruled on neither. That run ended on a blocker and gave no review credit. An earlier run, review-script-20261129T211103-97f4a6, has the same wrong owner in its handoff for the lane session's ruling on `bin/rule_meter_hillclimb.py:92`; it ended cap-reached and gave no review credit; the later runs, which the credit comes from, were launched as session-ruled. `docs/plans/hillclimb-bar/03-decisions.md` names the run files that hold the wrong owner.

Stacks run: one synthetic export of an orchestrating session on a Python repo. Not run: a ticket session (the skill's main input), a real orchestrating session, a session with no moment that clears the bar, more runs per arm.

## Watch

None.

## Back-out

In `claude/.claude/skills/hillclimb/SKILL.md`: replace everything in `## Queue` from "Judge each moment" through the `--not-dup` sentence with the old three-line rule; in the opening paragraph, put "you judge worth a fix" back in place of "that clear the bar in `## Queue`" (the section name included) and drop "for waste first and then for what else went wrong,"; put back the moment list of `## Find the moments` as it stood at 653bf62d9 (one list, its old opening line, without the repeat-read and rework-round bullets); in the mix check, put "moment kinds" back in place of "waste kinds"; in `## Report`, drop the waste-first order; and remove the main-input line.
