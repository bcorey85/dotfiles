---
type: "Change"
change_type: "fixed"
title: "The review driver runs outside the Bash call's process tree and its end is never silent"
description: "code_wait starts review_driver through a double-forked watcher, so Claude Code's kill of a stopped Bash call no longer reaches it, and a driver that ends with no result is reported with its exit code or signal."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-09T00:04:09-06:00"}
seq: 1
kind: "fix"
components: ["script/code-wait", "script/code-step"]
evidence: ["incident", "repro"]
watches: []
test: "tests/scripts/test_code_wait.py::ReviewWaitTest.test_a_driver_outside_the_caller_s_tree_that_a_signal_kills_is_reported_with_the_signal"
queue: "350"
---

## Change

`claude/.claude/scripts/lib/process_group.py` `start_detached` starts a command through a watcher that a double fork reparents to init. The watcher runs the command in its own session and writes `{"returncode": N}` to an exit file when it ends; `detached_returncode` and `returncode_text` read it. `claude/.claude/scripts/code/code_wait.py` `start_review` starts review_driver.py through it, with the exit file `review-driver-exit.json` in the run folder. `wait_for_driver` reads that file, or the watcher's death, as the end. `print_review_end` names how the driver ended (`exited N`, `was killed by SIGKILL`, or no exit record, after a two-second wait for the watcher's record; a record older than the driver's pid file, left by an earlier driver, counts as no record) and says when the log is empty. `code_phase.py after-coder` and `/fix`'s `code_wait.py review` both start the driver this way.

## Evidence

Root cause, reproduced on this machine with Claude Code 2026-12: a Bash call that outlives its timeout moves to the background. When that task is stopped (TaskStop, or the subagent that owns it is stopped or ends), Claude Code walks the call's process tree by parent pid and sends SIGTERM, then SIGKILL, to every descendant. A probe child started with `start_new_session=True` under a waiting parent logged `SIGTERM from pid <claude pid>` and then died with no further line, both from a main-session TaskStop and from stopping a subagent whose 5 s Bash call had moved to the background. A `start_new_session` child whose parent had already exited (ppid 1) survived both. The code-fork's `after-coder` call blocks up to 3 h on the review, so it always passes the fork's Bash timeout, moves to the background, and the driver dies with the fork or the session. The killed driver writes no traceback, so the log ended after its last claude call, as in bench runs8b/b3.

Docs and issues: no official Claude Code doc says how the Bash tool kills a call's children. anthropics/claude-code#43944 (closed, not planned) reports that Bash-tool processes reparented to PID 1 survive session exit, which matches the probe. Third-party reports of TaskStop leaving orphans describe processes already reparented away from the call.

After the change, the same subagent repro with code_wait.py and a stub driver: the stub's parent chain ends at the watcher, it got no signal when the subagent was stopped, and it ran on. A SIGKILL to the stub then gave `The review driver was killed by SIGKILL, and left no result in .../review-result.json.` and exit 1.

## Result

The test fails without the change (the test process is an ancestor of the driver) and passes with it.

## Watch

-

## Back-out

Revert the commit. The driver then dies again with any stopped fork Bash call that waits on it.
