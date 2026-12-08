---
type: "Change"
change_type: "changed"
title: "Per-phase review runs the test-reviewer alone"
description: "A /code phase's review loop runs only the Sonnet test-reviewer; code-reviewer (each round) and smell-reviewer (round one, on a large diff or a new file) run in /close-branch's whole-branch review_driver run."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-08T06:52:53-06:00"}
seq: 1
kind: "user-rule"
components: ["agent/review-loop", "script/review-core"]
evidence: ["bench round", "user rule"]
watches: []
test: "tests/scripts/test_review_driver.py::ReviewDriverFailureClassesTest::test_a_lane_run_writes_graded_finding_run_and_metrics_rows_to_the_local_files"
asked: "2026-12-08: swap per-phase review to option C, the per-phase Sonnet test-reviewer with code and smell review once at branch end; end-only review is ruled out"
proof: []
unmeasured: "No work reading exists yet: level rows began with #267 on 2026-12-08, and the review-loop cost reader does not read review_driver runs."
queue: "289"
---

## Change

`review_core.select_reviewers` takes the loop's scope. At `--scope phase` (every /code phase) it returns the test-reviewer when a test file changed, else no reviewer, in every round; the full check and review credit still run at the loop's end. The scope is kept in the state as `review_scope`, and the reviewers that ran as `reviewers_run`. Each review credit row the driver writes carries `review: {scope, reviewers}`, so a phase credit with no reviewer reads apart from a reviewed one; a phase credit still passes the push check (agent-evals-cc ruling, 2026-12-08: merge_gate needs /close-branch, which runs the one end code review). `branch-exit` and `standalone` loops (/close-branch, /review, /fix) keep the code-reviewers, the test-reviewer and the smell-reviewer. The README's phase sequence says so.

## Evidence

Bench round: revplace v3, 15 planted defects, n=3 per arm (agent-evals finding 2026-12-08-revplace-v3-end-review-plus-per-phase-sonnet-test). Arm C caught 9, 9, 8 of 9 must-fix and 6, 6, 6 of 6 should-fix plants against A's 9, 9, 9 and 6, 6, 6, at $13.29 against $25.55 (0.52x). C loses non-plant agreed should-fix, 8 against 13, mostly smell and structure. User ruled the swap on 2026-12-08.

## Result

Matches the bench's C arm: phase loops route the test-reviewer alone by the same has-test rule, on its frontmatter model (sonnet; the bench passed `--review-model sonnet`, same effect). The end review is /close-branch Step 4, a full review_driver run over the whole branch with scope branch-exit. Differences from the bench: a phase with no test file still runs the full check and records credit (the bench skipped the unit); the end run adds `--full-check`, `--rule-asks` and `--criteria`, and /close-branch's report-only smell-reviewer and test-intent-reviewer run before it.

## Watch

Branch-exit must-fix counts at work, before and after: `work_rows.py review-findings.jsonl --by level --where scope=branch-exit`, split by gate; a rise in code-reviewer must-fix at branch-exit is expected (the catches move there), and escape rows past branch-exit must not rise. Per-branch review cost at work: review-loop tokens per branch, phase plus branch-exit runs. No reader yet for review_driver runs; the cost reading waits for one.

## Back-out

Revert the `select_reviewers` hunk, the `review_scope` and `reviewers_run` state keys in `review_core.py`, the `review` credit entry in `review_credit.py` and `review_driver.py`, the README line and the test's routing edit.
