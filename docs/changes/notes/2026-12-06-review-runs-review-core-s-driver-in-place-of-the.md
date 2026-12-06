---
type: "Change"
change_type: "changed"
title: "/review runs review_core's driver in place of the live loop"
description: "/review runs review_driver.py inline from the main session, with --rule-asks and the full check, and puts the asks the ruler hands back to the user; /code and /fix stay on the live loop."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T14:54:33-06:00"}
seq: 17
kind: "user-rule"
components: ["skill/review", "script/review-core"]
evidence: ["controlled replay"]
watches: []
asked: "2026-12-06: the user ruled to swap /review onto review_core now that benching is done, accepting the one planted bug it fixes fewer."
---

## Change

`skills/review/SKILL.md` no longer forks a Sonnet code-fork that runs `review_fix.py launch`. The main session runs
`review/review_driver.py --harness claude --rule-asks --max-rounds 2` in the background, with `full_check.py` as the
check, a state file in the run folder, and the arguments mapped to `--base`, `--plan`, `--max-rounds` and
`--notes-file`. It reads the result JSON, reports a done run, or puts each ask to the user; `/review resume <ruling>`
records each ruling with `review_core.py rule` and reruns the driver with `--resume`. `review_core.py` and
`review_driver.py` moved from `scripts/` into `claude/.claude/scripts/review/`, and `scripts/review_toolkit_path.py` is
deleted. `/code`, `/fix` and the live loop are unchanged.

## Evidence

REVIEWCORE3: review_core fixed 4 of 14 planted bugs against live /review's 5, made none worse, at 72% of the cost and
about 35% less wall time.

## Result

Not measured on live sessions yet.

## Watch

None.

## Back-out

Restore `skills/review/SKILL.md` from the commit before this one.
