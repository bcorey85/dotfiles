# Decisions

Criteria owner: session (queue item `main-session-sits-idle-for-hours-after-a-code-run`). Every ruling below is by
agent-evals-06 on 2026-11-30, in the lane's words.

1. The retry resumes the same run: SendMessage to the fork's agent id, not a fresh `/code resume`.
2. Only /code forks are covered. /review and /fix forks are left out.
3. One retry in all, not one per id. Once the session launched the wait for a failed /code notice, a later failure
   passes with any id, until a /code run completes or the user types a message. A fresh relaunch that dies after a
   wait is the retry that failed.
4. The block reason is one or two lines: the wait command whole, the id, and that a second failure is a blocker to
   report.
5. 429 and rate limits are not covered. Headless child sessions and subagent Stops never see the check.
6. Fail-open on an unreadable transcript. A large file is read only at its tail. The added Stop time is measured and
   reported.
7. Tests also show no block for: the notice text quoted inside a tool result or a user paste; a success notice; a
   failed test run; a wait already running.
8. Nothing beyond that. No settings line, no skill line. The check is a module called from `staged_claim_gate.py` on
   Stop.

## Picks inside the rulings (lane session, 2026-11-30)

9. Read the last 8 MB through `script_utils.transcript_tail_lines`, and parse records only when the text holds the
   failure words. It covers the largest measured notice-to-Stop distance (4.06 MB).
10. A failure is a `failed` /code notice whose summary names `error type server_error` or an HTTP 5xx status.
11. Both delivery shapes are read: the user record, and the mid-turn `queued_command` attachment with `commandMode`
    `task-notification`. Other copies and quotes are ignored.
12. A wait is a main-session call made after the failure whose input holds a pending id: a background Bash with `sleep`,
    a Monitor, a CronCreate or a ScheduleWakeup. It clears pending and marks the session as waited.
13. A `code` Skill call, or a SendMessage to a pending id, made after the failure clears pending and does not mark
    waited: ruling on condition 3 of the brief (never a second run beside a live one). If that run dies too, the block
    asks for the timed wait.
14. A `finished` /code notice, or a message the user typed (at turn start or mid-turn), clears pending and waited. An
    old failed id is not kept after another run completes: resuming it could run beside finished work.
15. Two pending ids go in one block and one wait command. The wait is `api_error_stop.SERVER_ERROR_WAIT_SECONDS`.
16. A notice whose record's `entrypoint` starts with `sdk` is headless and ignored.
17. One module, `gates/overload_retry.py`. No line in `scripts/CLAUDE.md`. No use of the Stop payload's
    `background_tasks`: the transcript holds every fact, and no real event was captured.

> Status: 11/11 resolved (picks 9 to 17 above hold each answer)

## Queue

- [x] A. Tail reader and size: pick 9
- [x] B. Error test: pick 10
- [x] C. Recognising the wait: pick 12, transcript only
- [x] D. Immediate relaunch or SendMessage: pick 13
- [x] E. Another /code run completes: pick 14
- [x] F. Two forks fail together: pick 15
- [x] G. A wait launched before the failure: does not count, because it is not the retry for that failure; a repeat of the same id falls under ruling 3
- [x] H. Wait length: pick 15 (300 s)
- [x] I. Headless: pick 16
- [x] J. `block_line` note length: left alone
- [x] K. Module layout: pick 17

## Direction & Constraints

- Trade-off of pick 9: a wait over 8 MB back costs one extra block; a notice over 8 MB back is missed.
- Trade-off of pick 12: a wait call that a hook denied counts as launched. No session showed one.
- The Stop check cannot hold back a SendMessage sent earlier in the same turn.
- 18. SendMessage by name (`code`, `code-N`) after a failure does not clear pending; only `to` equal to a pending id does.
  A name cannot say which run it reaches, and clearing on it would leak the dead run. Cost: one extra block. (lane
  session, 2026-11-30)
- 19. The plugin form `/claude:code` is the same skill and is read as /code. (lane session, 2026-11-30)
- 20. Both open criteria questions are answered by rulings 6 and 8: the Stop time is reported with no ceiling, and a
  retry that never finishes is out of scope. Checks 1.2 and 1.3 are green today on purpose: they guard the existing
  gate tests. (lane session, 2026-11-30)
- 21. Plan review (2 GAP, taken): a call whose tool_result is an error never counts as a wait or a relaunch. This
  replaces the trade-off under pick 12, which was wrong: 8 of 944 real wait calls were refused. ScheduleWakeup is dropped
  (denied in this repo's settings). A case pins the tail-only read. The notice regex stops at its own summary. (lane
  session, 2026-11-30)
- 22. No full-suite and no lint command on this machine: ruling of the user on 2026-11-28, passed on in the lane brief.
- 23. Review rulings (ticket owner is `session`, so the session may rule; ruled by session agent-evals-06,
  2026-11-30): findings 1 and 2 accepted (tests for a wait or relaunch with a normal result, and for the
  waiting, killed and failed-test cases against a pending failure). A1 rejected: `user_typed` stays as it is, no
  session hit the case. A2 accepted: the module size limit is reworded to under 170 lines. Plan impact: the stderr
  line in `staged_claim_gate.py` and the edited test in `tests/scripts/test_staged_claim_gate.py` stay, provided the
  line changes neither the exit code nor any decision and the Stop passes.
- 24. AC12 ruling (ticket owner is `session`, so the session may rule; ruled by session agent-evals-06,
  2026-11-30): AC12 is narrowed to a wait launched after the failure notice. A wait launched before the notice is not
  the retry and does not count. The code and the test `wait before the failure` stay. Asks 2 and 3 (a second parse of
  the task-notice format; the test-intent WEAK items 8 to 15) and the nits are listed, not fixed (same session, same
  date).
- 25. Smell-gate ask ruling (ticket owner is `session`; ruled by session agent-evals-06, 2026-11-30): `overload_retry.py`
  imports `is_code_skill` from `lib/code_fork_runs.py`, an owner the merge of master brought in, and drops its own
  `CODE_SKILLS`. Nothing else in that edit. The plan sketch's `CODE_SKILLS` line is superseded.
