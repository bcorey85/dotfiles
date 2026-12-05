---
type: "Change"
change_type: "fixed"
title: "Review loop skips closure on nit/test-only fixes and keeps test-gap open without a test file"
description: "Skip the Sonnet class-closure session when every fixed finding is a comment, docstring, formatting, or test-only fix, and keep test-gap findings open when the fix diff touches no test file."
generated: {"by": "antigravity/gemini", "at": "2026-12-04T22:29:56-06:00"}
seq: 18
kind: "fix"
components: ["script/review-loop-closure"]
evidence: ["transcript read"]
watches: []
test: "tests/scripts/test_review_loop_closure.py::ClosureCheckRetryTest::test_test_gap_finding_stays_open_without_a_test_file_in_the_fix_diff_and_closes_with_one"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

- `claude/.claude/scripts/review/review_loop_closure.py`:
  - `closure_check` checks each `[test-gap]` finding in `fixed[]` against `FIX_DIFF_STATS` using `source_paths.is_test_path`. When the fix diff touches no test file, the finding stays in `open` with a reason instead of closing.
  - When every remaining fixed finding is non-behavior (tagged `[docs]`, located in a test path, a satisfied `[test-gap]`, or a comment/docstring/blank-line/line-length/separator/nit finding not tagged as a behavior defect), `closure_check` returns immediately without starting a Sonnet session.
  - Behavior fixes still start the Sonnet class-closure session as before.

## Evidence

- Hillclimb run `11da15ff8f47` showed Sonnet class-closure sessions running on docstring, list-separator, and non-class-shaped nit fixes (`4bb7a0d1`, `161d4d80`, `9b0ea8fc`) and finding nothing.
- A branch review run closed a `[test-gap]` finding with a docs-only diff, forcing a full extra review round (~3.2M tokens) to catch that no test was added.

## Result

Nit/docs/test-only fixes cost no Sonnet closure call, and a `[test-gap]` finding cannot close on a non-test-only diff.

## Watch

None: covered by deterministic unit tests in `tests/scripts/test_review_loop_closure.py`.

## Back-out

Remove `is_test_gap`, `is_non_behavior_part`, `is_non_behavior_finding`, and the pre-checks in `closure_check` in `claude/.claude/scripts/review/review_loop_closure.py`.
