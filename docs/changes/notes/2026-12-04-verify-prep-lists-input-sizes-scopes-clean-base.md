---
type: "Change"
change_type: "changed"
title: "verify-prep lists input sizes, scopes clean base merges, and narrows incremental regrades"
description: "verify-prep lists plan/diff sizes for sliced reading, scopes review on clean base merges, and narrows plan-verifier regrades to criteria whose cited files changed."
generated: {"by": "antigravity/gemini", "at": "2026-12-04T23:06:22-06:00"}
seq: 20
kind: "fix"
components: ["script/verify-prep", "script/verify-log", "agent/plan-verifier", "agent/code-reviewer", "skill/close-branch"]
evidence: ["test"]
watches: []
test: "tests/scripts/test_verify_prep_scope.py::VerifyPrepScopeTests"
queue: "a-reviewer-reads-the-plan-or-the-diff-twice"
---

## Change

Added `claude/.claude/scripts/review/verify_scope.py` and wired it into `verify-prep`, `verify_common.py`, and `verify-log`:

1. Lists every plan/ticket/criteria file and the branch diff with byte/KB sizes in both the `code-reviewer` and `plan-verifier` payloads, marking entries over 25 KB to read in slices one file per call.
2. Saves `reviewLoggedHead` and `reviewLoggedBase` in `verify-log review`. When `HEAD` is a clean merge of the base onto the reviewed commit (`git merge-tree --write-tree` matches `HEAD^{tree}`, clean working tree, no extra commits), `verify-prep` prints a scoped review prompt covering only files both sides changed and branch callers of merged changes; conflicts or extra commits fall back to the full branch-wide prompt.
3. Saves `verifiedHead` and `verifiedRows` in `verify-log`. When subsequent commits only touch files cited by logged criterion rows (and no plan/criteria files), `verify-prep` narrows the `plan-verifier` payload to those criteria plus Automated Verification and carries over unchanged rows with their graded SHA; unmapped file changes fall back to the full payload.
4. Moved the duplicate `run_git` helper shared by `deferred_push_check.py` and `git_preflight.py` into `lib/script_utils.py`, and extracted shared whitespace/comment/token helpers in `shape_rust_sql.py` so `duplicate-check` passes.

## Evidence

`tests/scripts/test_verify_prep_scope.py` (3/3 pass, isolated `HOME`) and existing verify suite (`test_verify_branch_script.py`, `test_verify_common_review_ran.py`, `test_verify_prep_queue_ticket.py`, `test_verify_prep_shared_rules.py`: 250/250 pass); `tests/lint.sh` and C901 complexity checks pass on all changed files.

## Result

Reviewers and plan-verifiers avoid re-printing oversized plan files, skip redundant full branch reviews after clean base merges, and avoid regrading untouched criteria after a one-file fix.

## Watch

-

## Back-out

Revert this commit and remove `claude/.claude/scripts/review/verify_scope.py` and `tests/scripts/test_verify_prep_scope.py`.
