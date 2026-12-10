---
type: "Change"
change_type: "changed"
title: "Decouple merge_gate verify-branch from Claude-only close-branch receipts"
description: "Accept harness-agnostic branch-review credit from lib/reviewed_tree.py in merge_gate.py check_verify_branch, preserving credit across post-review doc, change-note, and rule-anchors commits."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-06T15:14:54-06:00"}
seq: 10
kind: "fix"
components: ["script/merge-gate", "script/reviewed-tree"]
evidence: ["tests"]
watches: []
test: "tests/scripts/test_merge_gate_checks.py::MergeGateChecksTest::test_standalone_branch_review_lands_without_close_branch_and_survives_doc_commits"
---

## Change

- Added harness-agnostic branch-review credit (`record_branch_review`, `branch_review_credit`, and CLI `record-branch`/`check-branch`) to `claude/.claude/scripts/lib/reviewed_tree.py`, stored in `branch-reviews.json` with zero Claude session dependency and excluding `docs/changes/` and notes paths (`docs/**/*.md` including `docs/rule-anchors.md`, plus `.claude/notes-paths`).
- Updated `claude/.claude/scripts/tools/merge_gate.py` (`read_branch_credit`) to accept either a `/close-branch` receipt (`verify_common.branch_review_covers`) or a standalone branch-review receipt (`reviewed_tree.branch_review_credit`), while still rejecting unreviewed bases and post-review code commits.
- Updated `claude/.claude/scripts/CLAUDE.md` owner line for `lib/reviewed_tree.py`.

## Evidence

Unit tests in `tests/scripts/test_merge_gate_checks.py` verify recording standalone review credit without `CLAUDE_CODE_SESSION_ID` and landing without `/close-branch`, credit preservation across post-review change-note/`docs/changes/index.md`/`docs/rule-anchors.md` commits, and rejection of unreviewed bases and post-review code commits.

## Result

Either Claude Code or Antigravity (`agy`) can satisfy `merge_gate.py` `verify-branch` via the standalone review CLI without `/close-branch`, and committing change notes, rebuilt `docs/changes/` pages, or `docs/rule-anchors.md` updates after review no longer invalidates credit.

## Watch

-

## Back-out

Revert the commit on `chore/decouple-merge-gate-verify-branch`.
