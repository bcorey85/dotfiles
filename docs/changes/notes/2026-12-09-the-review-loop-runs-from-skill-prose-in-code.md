---
type: "Change"
change_type: "changed"
title: "The review loop runs from skill prose in /code, /review and /close-branch"
description: "/code, /review and /close-branch run the review loop from skill prose in `_shared/review-loop.md` in place of code_phase.py and review_driver.py; the close pass drops the loop's round-1 smell-reviewer; the scripts stay on disk, uncalled by these skills, for a two-week work-log watch."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-09T19:20:19-06:00"}
seq: 7
kind: "user-rule"
components: ["skill/code", "skill/review", "skill/close-branch", "agent/review-loop"]
evidence: ["bench run", "user rule"]
watches: []
test: ""
asked: "2026-12-09: the user ruled to ship the #393 kit B prose now on its n=2 result, keep every gate and check, cut the close-pass round-1 smell-reviewer, and watch two weeks of work logs before deleting the scripts"
proof: ["agent-evals finding 2026-12-09-noscripts-interim-at-n-2-prose-loop-ties-scripts", "user ruling 2026-12-09: start on the n=2 result, no n=8 gate"]
queue: "395"
---

## Change

Applies kit B (`~/dev/evals/noscripts/kits/B.diff`, pin 6803d2d1) to /code, /review, /close-branch, `_shared/closing-phases.md`, `_shared/fork-runner.md`, and adds `_shared/review-loop.md`. Every hunk applied without fuzz. Added on top of kit B:

- `review-loop.md` Step 2: the round-1 smell-reviewer runs in `standalone` scope only, so the close pass (`branch-exit`) sends none; /close-branch Step 2 keeps its own smell-reviewer.
- `review-loop.md` Step 5.4 runs the check through `review/full_check.py` (its receipt and its result words), with `--ci-gate` when the caller names one; /code names the CI gate the user ruled.
- `review-loop.md` records review credit through the new `review/loop_credit.py record`, which holds the driver's credit refusal (credited reasons, full-check receipt, round-cap coverage, CI on a criteria run) moved out of `review_driver.py`; the driver calls it too. The result block carries `credit`; /review and /close-branch report it again. The push check keeps refusing an unreviewed tree.
- `review-loop.md` writes the run, finding and ask-outcome rows through `log-review-finding` when the caller names a lane (`code`/`eng-spec` from /code, `verify` from /close-branch), so the two-week watch reads the same rows the driver wrote.
- /code step 3 records the phase base with `code/phase_start.py` (checkout-holder refusal, start record, `--resume` record); `code/resume_review_gate.py` now also counts the prose loop's `review-loop.md` state as a review on the resume in place of `git rev-parse HEAD`, and step 4 runs `code/phase_change_file.py` before the tick, as `code_phase.py` did.
- The fix pass saves the work tree as a tree id through a scratch index before the coder runs, so the stray and guard put-backs restore from it; planless /code skips the tick.
- Stale script names in `agents/plan-verifier.md`, `_shared/plan-format.md`, `_shared/closing-phases.md` and `scripts/CLAUDE.md` now name the prose loop.

Drops `test_review_driver.py` from `tests/changed_scope.py` `PROMPT_READING_TESTS`, since it no longer reads a prompt file. Deletes `tests/scripts/test_review_driver.py::test_review_skill_runs_the_driver_with_its_flags_and_maps_base`: its only subject was the /review line that called `review_driver.py`, which this change removes (ruled by agent-evals-5c, 2026-12-09).

/fix still runs `review_driver.py` through `code_wait.py review`; it is outside this change.

## Evidence

bench run, user rule

## Result

#393 at n=2 per arm: agreed catches tied (1 must-fix, 4 should-fix each), hidden tests 29/29 in all runs, median billed $6.72 (A, scripts) against $4.59 (B, prose), 0.68x. All 3 of A's close-pass smell findings graded nit by both graders. Escapes were not graded. No rule-meter run: the weekly meter is near its cap and the user ruled on the bench.

## Watch

Two weeks of work logs: escapes, asks, and cost per kept fix through `finding_value.py`, against the scripted loop's rows. Phase 2 of #395 deletes the uncalled scripts only after this watch passes.

## Back-out

Revert the commit; the scripts are still on disk and their tests still run.
