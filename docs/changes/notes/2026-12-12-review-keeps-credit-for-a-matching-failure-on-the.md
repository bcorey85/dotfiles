---
type: "Change"
change_type: "fixed"
title: "Review keeps credit for a matching failure on the base commit"
description: "A matching failure on the base commit keeps review credit without turning the full check green."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-12T12:47:58-06:00"}
seq: 5
kind: "procedure-rule"
components: ["agent/review-loop"]
evidence: ["census"]
asked: "2026-12-12: The user approved proceeding with issue 351 to preserve review credit for verified out-of-scope failures on the base commit."
watches: []
proof: ["2026-12-12: full_check.py on clean 36aa561e76cf58a095abbb336e43f167efeffe3b and its child printed full check: failed (exit 1) twice, then pre-existing failure: 36aa561e76cf58a095abbb336e43f167efeffe3b on the child. loop_credit.py record returned recorded."]
queue: "351"
---

## Change

`claude/.claude/skills/_shared/review-loop.md` reports a matching base failure instead of sending the coder back to fix it. `claude/.claude/skills/review-findings/SKILL.md` waits only for unresolved failures. Only direct, unfiltered unittest runs in flat Python checkouts qualify. Every changed file must be a root Python module outside discovery and its statically resolved imports. Packages, unknown dependencies and pytest runs do not qualify.

Credit requires the same command and failure report, including assertion details and counts. The loop rechecks the exact clean base run in this worktree or its main checkout before recording credit. The round limit still requires a passing check or CI coverage.

## Evidence

Issue #351 reports repeated fix passes for failures already present on the base commit.

## Result

`tests/scripts/test_full_check_receipt.py::ReceiptValidityTest.test_review_credit_requires_the_same_failure_not_just_the_same_test_on_base` reproduced the refusal before the fix. The same assertion now earns review credit, a different assertion result in that test does not, and the suite receipt stays red.

The regression varies the assertion without editing a dependency. In linked worktrees, a superseding base run and an edit to an imported module each prevented credit. A new check invalidates prior evidence before loading its environment. A confirmed failure alone does not require a findings resume.

## Watch

Missing base evidence, unsupported runners and variable output still require investigation. No extra suite runs automatically.

## Back-out

Revert the change to restore the refusal for every failed full check.
