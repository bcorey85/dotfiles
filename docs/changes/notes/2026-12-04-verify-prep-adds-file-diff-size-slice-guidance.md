---
type: "Change"
change_type: "fixed"
title: "verify-prep adds file/diff size slice guidance, scopes clean base-merge reviews, and narrows incremental verify"
description: "List plan/ticket/criteria and diff sizes with 30 KB slice-reading guidance in verify-prep prompts, scope branch-wide review after a clean merge of the base, and narrow repeat plan-verifier runs to criteria whose cited files changed."
generated: {"by": "antigravity/gemini", "at": "2026-12-04T23:39:32-06:00"}
seq: 23
kind: "fix"
components: ["script/verify-prep"]
evidence: ["transcript read"]
watches: []
test: "tests/scripts/test_verify_branch_script.py::VerifyPrepScopeTest::test_incremental_verify_narrows_to_criteria_whose_cited_files_changed"
---

## Change

- Added `claude/.claude/scripts/review/verify_prep_scope.py` and wired it into `verify-prep` and `verify-log`:
  - `size_guidance_lines`: lists the byte size (in KB) of the ticket, plan, criteria file, and diff in both the `code-reviewer` and `plan-verifier` prompts, instructing agents to read any file or diff over 30 KB in slices (one file per call) so nothing is truncated and printed twice.
  - `clean_base_merge_scope`: `verify-log review` records `reviewLoggedHead`; when `HEAD` differs from it solely by a conflict-free merge of the base branch (`git merge-tree --write-tree` matches `HEAD^{tree}`), `verify-prep` prints a scoped review prompt covering only overlapping files and callers of files changed by the merge. Conflicts or any other branch commit still print the full prompt.
  - `narrow_verifier_criteria`: `verify-log` records `lastVerify` (`head` and logged rows); on a subsequent verify after a commit touching a subset of files, `verify-prep` lists only the criteria whose cited files changed (plus Automated Verification) and carries over unchanged passing criteria with the sha they were graded on. Unmappable changes still print the full payload.

## Evidence

- Lane `e87d` (2026-11-30) spent ~400k tokens re-printing truncated plan/diff reads, ~2.3M tokens re-running full branch-wide reviews after clean base merges, and ~1.16M tokens re-grading unchanged criteria after a one-file fix.

## Result

Reviewers and verifiers get explicit size and slice guidance, clean base merges trigger scoped post-merge reviews, and repeat verifies regrade only criteria affected by changed files.

## Watch

None: covered by deterministic unit tests in `tests/scripts/test_verify_branch_script.py::VerifyPrepScopeTest`.

## Back-out

Remove `claude/.claude/scripts/review/verify_prep_scope.py` and revert its calls in `verify-prep` and `verify-log`.
