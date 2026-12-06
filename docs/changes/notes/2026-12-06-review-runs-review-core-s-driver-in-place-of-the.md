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
check, a state file in the run folder, and the arguments mapped to `--base`, `--plan` and
`--notes-file`. It reads the result JSON, reports a done run, or puts each ask to the user; `/review resume <ruling>`
records each ruling with `review_core.py rule` and reruns the driver with `--resume`. `review_core.py` and
`review_driver.py` are added under `claude/.claude/scripts/review/`. `/code`, `/fix` and the live loop are unchanged.
The opencode `review` command still loads the review skill and is knowingly not patched: the driver shells out to
`claude -p`, a harness opencode does not have.

Callers of the review loop after the swap:

- `/review` runs `review_driver.py`.
- `/refactor` hands its findings to `/review` as a notes file, so it runs `review_driver.py` too.
- `/code` stays on the live loop through `code_review_start.py`: it needs the handoff block, plan impacts, held asks,
  `--ci-gate`, run notes and `--ruled-out`, which review_core lacks.
- `/fix` stays on the live loop through `review_fix.py launch --fix`: review_core has no mode that seeds findings.
- `/close-branch` runs `verify-prep` and `full_check.py`, not the loop.
- The hand-back hooks, `gates/fork_write_scope.py`, `code_relay.py` and `_shared/review-fork-run.md` stay for `/code`
  and `/fix`.

No live-loop file lost its last caller: every `review_fix.py launch` flag the old /review text passed (`--handoff`,
`--lane`, `--file`, `--ruled-out`, `--ci-gate`, `--fast`, `--deep`, `--iter`) still has a caller in `/code` or `/fix`,
or is set by `review_launch.py` itself (`--file`). No live-loop file is deleted.

/review no longer takes `+fast`, `+deep`, `--ruled-out`, `ci-gate=`, `iter=` or a file as a scope limit (a named file becomes a
`Review these files closely:` line). /review runs no longer write `log-review-metrics` or `log-review-finding` rows,
so the review audit counts only /code and /fix runs. /refactor's handoff no longer passes a modifier to /review, and `refactor_log_input` accepts the `modifier` field and ignores it.

## Evidence

REVIEWCORE3: review_core fixed 4 of 14 planted bugs against live /review's 5, made none worse, at 72% of the cost and
about 35% less wall time.

## Result

Not measured on live sessions yet.

## Watch

None.

## Back-out

Restore `skills/review/SKILL.md` from the commit before this one.
