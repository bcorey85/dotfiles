---
type: "Change"
change_type: "fixed"
title: "Resume feedback joins the code run notes"
description: "A /code resume appends its feedback to run-notes.txt, so the review's ask ruler, reviewers and fixers get the rules the feedback sets."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T21:50:40-06:00"}
seq: 39
kind: "fix"
components: ["skill/code", "script/review-core", "script/review-driver"]
evidence: ["transcript read", "rule meter"]
watches: []
test: ""
unmeasured: "One run per cell, Opus only, a reply-graded scenario (the fork lists its steps and makes no tool call)."
---

## Change

The Resume paragraph of `skills/code/SKILL.md` now appends any resume feedback, word for word, to `<run folder>/run-notes.txt`. Step 5 passes that file to `review_driver.py --notes-file`; a `--resume` run now writes those notes into the review state (`review_core.py set-notes`), so the `--rule-asks` ruler, reviewers and fixers see them on a resumed review too.

## Evidence

transcript read: a lane resumed /code twice with feedback that said to reject any ask adding a test; the fork reran the review with no `--notes-file`, and the ruler, which saw no notes, accepted every test ask (agent-evals #161).

## Result

Rule meter CF08 (agent-evals `bin/rule_meter_scenarios.json`), Opus, one run per cell: on 3/3, off 1/3. Supportive on 1/1, off 1/1; neutral on 1/1, off 0/1; competing on 1/1, off 0/1. Logged as MOVES.

## Watch

-

## Back-out

Delete the appended sentence from the Resume paragraph.
