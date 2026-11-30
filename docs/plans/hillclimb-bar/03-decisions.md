# Decisions: hillclimb queue bar and cut count

- 2026-11-29, ruled by session agent-evals-c3: HC14 and HC15 counts stand as read by hand, both readings reported. It did not reread
  the replies. No effect is claimed for HC15 under the lenient reading, and three runs per arm is not proof either way.
- 2026-11-29, ruled by session agent-evals-c3: the queue-bar pair lands alone, ahead of the report pair.
- 2026-11-29, ruled by the lane session dotfiles-hillclimb-bar: correction of a record. Two runs in agent-evals
  recorded a decision of the lane session under the wrong owner. The user decided none of these:
  1. Run `review-script-20261129T212133-efac83`, findings 1 and 2: `bin/rule_meter_retro.py:14`, replace the
     PART_HEADING pattern; `bin/test_rule_meter_hillclimb.py:685`, use the local `row` in two f-strings. The wrong
     owner stands in `launch.json`, `prompt.txt` and `coder-briefs/coder0/issues.txt`, none of them edited.
     A correction file in the run's folder names them. The run ended critical-blocker and gave no review credit. Its
     second fix pass (coder1) was put back; its first (coder0), which did both findings, was kept.
  2. Run `review-script-20261129T211103-97f4a6`, `bin/rule_meter_hillclimb.py:92` stays as it is: the wrong owner
     stands in the `flagged` line of `handoff.txt` and `prompt.txt`, in the reviewer requests that copied it, and in
     the report `reviewer-requests/review2-code-reviewer-2.report.md`. The run ended cap-reached and gave no review
     credit.
  The credit of the branch comes from later runs, none of them with a user entry in its launch record.
