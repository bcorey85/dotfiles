---
type: "Change"
change_type: "fixed"
title: "The review loop gives the caller's run notes to every reviewer and fix coder"
description: "The review loop gives a /code run's notes to every reviewer and fix coder."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-11-30T13:16:02-06:00"}
seq: 5
kind: "fix"
components: ["agent/review-loop", "skill/code"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_review_loop_script.py::RunNotesLoopTest.test_run_notes_reach_every_reviewer_and_fix_coder_of_a_start_a_launch_and_a_relaunch"
---

## Change

The review loop takes a /code run's notes through `--run-notes` and puts them in the prompt of every reviewer and fix coder. Touched: code_review_start.py, phase_start.py, review_launch.py, review_fix.py, review_loop_*.py, reviewer_dispatch.py, fork_write_scope.py, stop_file_names.py and the code skill.

## Evidence

census

## Result

Reviewers and fix coders now see the run notes the caller gave in the /code task text.

Known gaps, left to a follow-up: a fresh /code run that stops before `phase_start.py --new-run` leaves an older run-notes.txt in the run folder, and a resume of that run passes the old notes to its review. On a resume the review loop gets the notes, but the phase's coder gets only the notes in the task text.

## Watch

-

## Back-out

-
