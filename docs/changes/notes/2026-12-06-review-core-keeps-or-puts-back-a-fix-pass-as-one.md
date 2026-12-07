---
type: "Change"
change_type: "fixed"
title: "review_core keeps or puts back a fix pass as one unit"
description: "The stray-file gate keeps a fix pass whole or puts the whole pass back, and keeps files the pass only grew."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T21:22:44-06:00"}
seq: 36
kind: "fix"
components: ["script/review-core"]
evidence: ["sightings"]
watches: []
test: "tests/scripts/test_review_core.py::ReviewCoreFailureClassesTest.test_put_back_stray_takes_the_in_scope_edits_that_call_it_along"
---

## Change

`review_core.py verify` no longer puts back single stray files. A file outside the scope that the pass only added
lines to (or created) is kept and joins the scope. A file outside the scope whose existing lines the pass changed or
deleted is a stray: the pass is kept whole when the check fails with the strays put back and passes with them, and
otherwise the work tree goes back to the last tree a verify accepted (`accepted_tree`), new files removed, with the
undone diff saved as `<state>.round<N>-put-back.diff` and named in the stop text. The per-stray bisect is gone. The
verify output adds `put_back_pass` and renames `kept_test_files` to `kept_grown_files`.

## Evidence

Two sightings of a put-back stray leaving in-scope edits that call code it removed, and three stray_files stops on a
fix pass that added code to a lib module outside the scope, with findings the tree fixed left open.

## Result

The new test fails on the old `review_core.py` and passes on the new one; `test_review_core.py` 34/34,
`test_review_driver.py` 16/16.

## Watch

None.

## Back-out

Revert the commit.
