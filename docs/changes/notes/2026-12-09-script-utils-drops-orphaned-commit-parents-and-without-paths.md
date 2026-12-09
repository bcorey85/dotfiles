---
type: "Change"
change_type: "removed"
title: "script_utils drops the orphaned commit_parents and without_paths helpers; review_driver --resume help names the --findings case"
description: "commit_parents and without_paths, left with no caller by this branch, are gone; the --resume help says a credited unmoved run continues only when no --findings is given."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-09T09:00:00-06:00"}
seq: 4
kind: "fix"
components: ["script/script-utils", "script/review-driver"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_review_driver.py::ReviewDriverFailureClassesTest.test_no_base_after_a_credited_review_reviews_only_the_commits_since_the_reviewed_commit"
---

## Change

`lib/script_core.py` drops `commit_parents` and `lib/script_state_io.py` drops `without_paths`, with their re-exports in `lib/script_utils.py` and their tests. The `review_driver.py` `--resume` help now says a run that ended credited on an unmoved tree continues only when no `--findings` is given. The named test now also asserts that a review with a derived base records credit and that the merge gate refuses it.

## Evidence

judgment

## Result

No caller used the two helpers. The help text matches what `--resume` does with `--findings`.

## Watch

None set.

## Back-out

Revert this commit.
