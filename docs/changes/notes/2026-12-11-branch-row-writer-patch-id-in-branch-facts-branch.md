---
type: "Change"
change_type: "added"
title: "Branch row writer, patch_id in branch facts, branch row rerun after push"
description: "A branch row writer sums the branch facts into one row, and an eligible push appends a refresh."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-11T18:15:10-06:00"}
seq: 16
kind: "fix"
components: ["script/branch-facts", "script/push-branch"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_push_branch.py::BranchRowRefreshTest.test_a_prior_row_of_the_branch_reruns_the_logger_with_its_base"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

The new script telemetry/log_branch_row.py appends one branch row, summed from the per-branch facts file (and the files of the branch's earlier names), the branch's review-findings rows, the verifier state, the full-check receipt, the plan folder's ticket and plan, and git. A fact whose source failed is named in the row's `failed`, and the row is still written. `--check` prints the row and writes nothing. patch_id moved into lib/branch_facts.py so the hook and the writer share it. push_branch.py reruns the writer after a successful push when the branch already has a row, using that row's `base`; a failure prints one line and never fails the push. append-jsonl-row keeps `criteria_head` as a string.

The rerun after a push does not pass `--task-dir`, so it carries phases, ticket_kind and a standing criteria_state failure from the branch's newest row (lib/branch_row_store.py, shared with push_branch). Code lines are source_paths.is_gate_counted files and the diff counts come from lib/numstat.py.

## Evidence

census: the tests build the facts file, review rows and git history in a temporary repo. The push test stubs the logger. No live push has run the rerun.

## Result

Tests cover a rebased agent commit, facts under a renamed branch's old name, review counts by level, a missing facts file (row written with failed session, exit 4), and the push rerun for a branch with a prior row, a branch with none, and a failing logger.

## Watch

-

## Back-out

-
