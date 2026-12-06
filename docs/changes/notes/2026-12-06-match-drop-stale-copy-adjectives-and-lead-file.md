---
type: "Change"
change_type: "fixed"
title: "Match drop, stale-copy adjectives, and lead-file deletion findings in names_deletion"
description: "Extend review_loop_ruled_out.names_deletion to match drop, file descriptors (e.g. stale flat copy), and lead-file deletion findings so untracked-backup does not resurrect coder-deleted files."
generated: {"by": "antigravity/gemini", "at": "2026-12-06T14:36:21-06:00"}
seq: 6
kind: "fix"
components: ["script/review-loop"]
evidence: ["issue-76"]
watches: []
test: "tests/scripts/test_review_loop_coder.py::RuledOutFilesTest.test_a_stale_copy_drop_or_lead_file_deletion_finding_matches_without_matching_in_file_edits"
---

## Change

Extended `names_deletion` in `review/review_loop_ruled_out.py` to match `drop`/`dropped`/`dropping`, descriptor words between the deletion verb and path (e.g. `remove the stale flat copy lib.py`), and lead-file findings (`lib.py:1 ... remove this file`), while still rejecting in-file edit findings (`lib.py:10 remove unused import`, `delete unused import in lib.py`).

## Evidence

Issue #76: during a `/code` review loop, `untracked-backup` restored stale flat copies a fix coder had deleted because `names_deletion` missed findings that phrased the deletion with `drop`, descriptor adjectives, or `file:line ... remove this file`.

## Result

`bash tests/lint.sh` and `test_review_loop_coder.py` (61/61) pass.

## Watch

-

## Back-out

Revert the commit on `fix/untracked-backup-deleted`.
