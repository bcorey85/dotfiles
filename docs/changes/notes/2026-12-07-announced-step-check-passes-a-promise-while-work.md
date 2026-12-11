---
type: "Change"
change_type: "changed"
title: "announced-step check passes a promise while work is pending"
description: "The Stop gate's announced-step check now looks at turn state, not only words: a promise passes while background work has not reported back or the turn messaged a peer or started a herdr lane. The date, later-event, other-party, reading-as and report-word exemption lists are gone."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T08:19:40-06:00"}
seq: 7
kind: "fix"
components: ["script/announced-step", "script/turn-end-gate"]
evidence: ["replay"]
watches: []
test: "tests/scripts/test_announced_step.py::AnnouncedStepTest::test_only_a_hand_off_in_the_current_turn_excuses_a_promise"
---

## Change

agent-evals #207. `gates/announced_step.py` (286 to 202 lines) flags a sentence by its words, as before. Then it passes the message whenever `TurnEndState.work_pending` is true. That means a background job or agent has not reported back (`open_work`), or the current turn called SendMessage or started a herdr lane (`herdr-worktree`, `herdr-phase-change`, `herdr agent prompt`, or `herdr-lane-resume`, counted only when it is the command a step runs and its arguments hold no `--close`, `--reown`, `--help` or `-h`; never `herdr-worktree-prune` or `herdr-worktree-watch`). A reply to any of these starts a later turn. Deleted: the report-word allowance (`REPORT_STEP`, `REPORT_ACTION`, `SECOND_STEP`), the background-task progress verbs, `TIME_GATE`, `LATER_EVENT` with its excluded-word list, `OTHER_PARTY_RESULT`, and the reading-as exemption. `user_prompts.TurnLaunches` and `tool_call_flags.launches_background` become `TurnHandOffs`. Background launches are now read through `open_work`, so a launch from an earlier turn that is still open counts, and one that has already finished does not. Kept: the condition, other-actor and running-work gates, question and go-ahead rules, Then/Next chains, and the negation allow list. Replay shows these still decide turns that leave nothing pending: the negation list passes "I will not run this command.", and the running-work gate passes two other messages, all with nothing pending.

Tests removed with the code they covered (standing ruling, user, 2026-12-06): the report-word, launch-in-an-earlier-turn, reading-as and later-word tests in `test_announced_step.py`; the date, clock and other-party rows of the gated-steps test; `TurnLaunchedInTest` in `test_user_prompts.py`; and the `stop-announce-report-launch-earlier-turn` row of the gate replay corpus with its fixture. The `write_turn` fixture now writes the tool results a real launch has (an async-launch agent result and a `backgroundTaskId` Bash result). One new test pins what counts as a hand-off: a match on `herdr-worktree-prune` or a lane close would silence the gate for the turn unseen. It failed on the first draft of the match, which took `herdr-worktree-prune` and `herdr-worktree-watch` for lane starts.

## Evidence

Replay: 1370 final main-session messages that hold an announcement form, from 215 transcripts with past fires plus 4000 sampled transcripts from the last 60 days. Each message was run through the old and new `turn_end_gate` trees, with a real `TurnEndState` read from the transcript cut right after the message.

| | count |
|---|---|
| past fires of this check | 325 |
| old blocks | 342 |
| new blocks | 82 |
| fires the new check adds | 0 |
| fires the new check drops | 260 (all because work was pending) |

Of the 260 drops, by a rough keyword split checked by hand: about 152 defer the step to a later point ("I'll list them in the final report."), about 58 are choices or negations ("Agreed: with inbox triage handling new items, intake should drop, so I'll leave intake alone for now.", which is the #207 incident, with 2 open jobs), and about 50 are steps that could start now ("I'll fix all five.", "I'll revert it."). Ruling by agent-evals-a1, 2026-12-07: accept the ready-now drops if fewer than 10 of them were never done. Follow-through, read from the session's next turns for the 46 distinct ready-now lines: 41 were done or made moot by the user, 2 were never seen done ("I will restore this test.", "I will recheck slices 1 to 5 for these."), and 3 are unclear. Many of the 46 were bounced by the old gate at the time, so some were done because of that bounce.

## Result

Gate run time on a 4.9 MB transcript with a flagged sentence, mean of 7 runs: 73 ms before, 84 ms after. The transcript is read for `open_work` only when the words flag a sentence.

## Watch

None.

## Back-out

`git revert` the commit.
