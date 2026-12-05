---
type: "Change"
change_type: "fixed"
title: "code_wait returns under subagent Bash timeouts and as soon as the loop packet is ready"
description: "Cap code_wait.WAIT_SECONDS at 90 s so subagent Bash calls with 110-115 s timeouts return in the foreground, and return from follow_run as soon as final_output() is ready instead of waiting for process exit."
generated: {"by": "antigravity/gemini", "at": "2026-12-04T22:56:20-06:00"}
seq: 19
kind: "fix"
components: ["script/code-wait"]
evidence: ["transcript read"]
watches: []
test: "tests/scripts/test_code_wait.py::ReviewWaitTest::test_a_launched_loop_with_packet_ready_returns_on_first_call_while_pid_still_runs"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

- `claude/.claude/scripts/code/code_wait.py`:
  - Cap `WAIT_SECONDS` at `min(BACKGROUND_AFTER_SECONDS - 30, 90)` so foreground `Bash` waits finish under subagent timeouts (`110000`–`115000` ms) and Claude Code's 120 s default Bash timeout.
  - Check `bool(run.final_output())` in `follow_run` alongside `not run.running()`, and treat blank `review.out` as empty in `phase_review_output`, so `code_wait` returns as soon as the loop's packet is ready instead of returning `Still working` while the loop process finishes teardown.
- `claude/.claude/scripts/review/review_loop_main.py`:
  - Write `packet.txt` atomically after `write_handback_rows` (before `write_usage_row`), so the moment `packet.txt` appears on disk all handback rows are already written and `code_wait` can return immediately without waiting on usage-row ledger locks.

## Evidence

- Transcripts `a631833d` (L45), `a640e924` (L50), and `a185e570` (L45, L67) showed all three forks passing `'timeout': 115000` (and `110000`) on their `Bash` calls to `code_wait.py`, which waited `150 s` (`BACKGROUND_AFTER_SECONDS - 30`) and got moved to the background at 115 s, triggering 1–2 minutes of manual polling.
- Five rounds on one branch returned `Still working` after all reviewers had written their reports while the loop finished post-packet teardown.

## Result

`code_wait` finishes in the foreground under 110 s Bash timeouts (`WAIT_SECONDS + POLL_SECONDS < 110`) and returns the packet on the first call as soon as `packet.txt` is written.

## Watch

None: verified by `tests/scripts/test_code_wait.py`.

## Back-out

Restore `WAIT_SECONDS = BACKGROUND_AFTER_SECONDS - 30`, remove the `run.final_output()` check in `follow_run`, and move `packet.txt` write back before `write_handback_rows` in `review_loop_main.py`.
