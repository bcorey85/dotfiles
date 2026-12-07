---
type: "Change"
change_type: "fixed"
title: "code_wait review runs the review driver detached for a code-fork"
description: "A code-fork starts review_driver.py through code_wait.py review, which detaches the driver and waits in foreground calls of at most 90 seconds; /code and /fix name that command in place of run_in_background."
generated: {"by": "claude-code/claude-fable-5-2", "at": "2026-12-07T10:46:05-06:00"}
seq: 11
kind: "fix"
components: ["script/code-wait", "script/wait-loop-gate", "skill/code", "skill/fix", "agent/code-fork"]
evidence: ["incident", "transcript read"]
watches: []
test: "tests/scripts/test_code_wait.py::ReviewWaitTest::test_a_driver_that_exits_with_no_result_is_reported_as_failed"
unmeasured: "The reworded /code step 5 and /fix step 1 are procedure rules. Their proof is a fork run, which reads ~/.claude and so needs this branch landed; the script path itself ran for 389 s from this worktree."
---

## Change

`code_wait.py` gets a `review` verb. `code_wait.py review <repo> -- <review_driver.py flags>` starts the driver in its
own session with `--repo <repo>` and `--state <run folder>/review-core-state.json`, its stdout in
`review-result.json` and its stderr in `review-driver.log`, and waits up to `WAIT_SECONDS`. It refuses flags that
hold `--repo` or `--state`. While the driver runs it prints `Still working` with the wait command, `code_wait.py review <repo>`.
A start while a driver of the repo runs only waits, and says that its flags started nothing. When the driver has ended it names the result file, or exits 1
with the last 20 log lines when the result holds no JSON object, or when the call did not start the driver and the
result file is older than the pid file.

`scripts/CLAUDE.md` names the owners of the start call: `lib/code_run_names.py` and `lib/fork_review.py` `starts_review`.

`/code` step 5, `/fix` step 1 and `_shared/review-fork-run.md` name that command in place of
`run_in_background: true` on `review_driver.py`. `/review`, which the main session runs, is unchanged.

`wait_loop_gate.py` is unchanged in what it denies; its code-fork reason now names the command.
`lib/fork_review.py` `starts_review` owns whether a command starts the driver (a `review_driver.py` call, or a
`code_wait.py review` call with `--`); `fork_children.py` reads it, and the missing-review reason names the new
command. `lib/code_run_names.py` owns `DRIVER_FLAGS_MARK` and
`REVIEW_START_ARGS`, the start-call form every message shows, and `review_start_flags`, which call is a start.
`code_relay.py` reads the result through `code_wait.review_result`. Each `review` call names the reviewed repo's run
folder in `review-result-folder` in the starting directory's run folder, and `code_relay.py` reads the result there.

## Evidence

agent-evals #206: a code-fork's background launch of `review_driver.py --resume` was denied by wait-loop-gate, and
two foreground runs were killed at the fork's 180 s Bash limit with an empty `review-result.json`. The skill told
the fork to use `run_in_background`, which the gate denies for a code-fork since 2026-11-24.

## Result

Replay through the gate with a code-fork payload: the `run_in_background` and `nohup ... &` driver commands are
denied; the `code_wait.py review` start and wait commands get no decision.

One real driver run from this worktree on a scratch repo (two rounds, a check that sleeps 100 s): five
`code_wait.py review` calls, none over 95 s, the driver alive for 389 s, then `The review driver exited 0` and a
result with `action: done`, 7 fixed findings. A repeat of the start command at 90 s started no second driver. A
driver given a bad flag exits 1 with its usage error printed.

## Watch

None. Read the next /code runs for a phase review that ends inside the fork.

## Back-out

Revert the commit: the skills go back to `run_in_background`, which the gate denies for a code-fork.
