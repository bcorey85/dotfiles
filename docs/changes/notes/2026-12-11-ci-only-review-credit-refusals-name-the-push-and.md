---
type: "Change"
change_type: "fixed"
title: "CI-only review credit refusals name the push-and-rerun handoff"
description: "A loop_credit refusal in a CI-only repo with no CI run yet names the exact rerun command that records credit once CI is green."
generated: {"by": "pi/muse-ember-1.1-free", "at": "2026-12-11T10:12:45-06:00"}
seq: 2
kind: "fix"
components: ["script/review-loop-script"]
evidence: ["reproduction"]
watches: []
test: ""
asked: "2026-12-11: user selected #416 to proceed with when it was presented as next in queue"
queue: "416"
---

## Change

loop_credit's criteria-run and round-cap refusals append the push-and-rerun handoff when the receipt defers to CI and no GitHub run covers the tree yet. Red or unfinished runs keep the plain refusal. review_driver threads its base ref through credit_refusal so the named command is exact.

## Evidence

In a scratch repo whose CLAUDE.md declares `Full suite: CI`, with a fake `gh` first on PATH: full_check printed `not run (CI)`; criteria and round-cap records refused with the handoff naming the exact `loop_credit.py record <repo> --base HEAD --reason <reason>` rerun; push_branch pushed to a local bare remote with a reminder and no refusal; with the fake run red both refusals stayed plain and named the failed run; with the fake run green on HEAD both records returned `{"credit": "recorded"}`. tests/lint.sh passed on both edited scripts; test_review_driver.py (41 tests) and test_ci_run.py (33 tests) passed through tests/parallel_tests.py from the edited worktree.

## Result

A CI-only branch that earns no credit before its first push is told the one command that records the credit after green CI, instead of stranding at the merge gate's credit check with no named next step.

## Watch

-

## Back-out

Revert ci_handoff, the base_ref threading in reason_refusal/credit_refusal, and the docstring sentence.
