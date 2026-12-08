---
type: "Change"
change_type: "fixed"
title: "The stray-file guard keeps a fix in a module the finding names"
description: "A fix round's scope now holds every repo file a pending fix finding names in its title or detail, so the stray-file guard keeps an edit to an owner module the branch never touched instead of putting back the whole round."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T21:13:40-06:00"}
seq: 33
kind: "fix"
components: ["script/review-core"]
evidence: ["session sighting"]
watches: []
test: "tests/scripts/test_review_driver.py::ReviewDriverFailureClassesTest.test_a_fix_in_an_untouched_module_the_finding_names_is_kept"
---

## Change

`review_core.fix_round_files` is the one owner of what a fix round may change: each pending fix finding's file plus every repo file its title or detail names, read through `finding_paths.texts_name_repo_file`. The fix action's file list and the verify step's allowed files both read it, and a named file the pass changed joins the scope for later rounds.

## Evidence

Three /review runs in a row on one branch ended stray_files with no credit: a smell finding named an owner module in scripts/lib, the fix pass edited it, and the guard put back the whole round.

## Result

The new driver test fails on the old core with reason stray_files and passes with the change. Edits to files no finding names are still put back whole.

## Watch

-

## Back-out

-
