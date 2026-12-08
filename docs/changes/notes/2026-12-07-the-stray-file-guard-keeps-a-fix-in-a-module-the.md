---
type: "Change"
change_type: "fixed"
title: "The stray-file guard keeps a fix in a module the finding names"
description: "One fix-round guard in stray_guard.py decides what a fix round may change and when a pass goes back: the review scope plus every repo file an accepted finding names is in scope, and a removed lock or transaction is read from real lock and transaction names, not identifier substrings."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T21:13:40-06:00"}
seq: 33
kind: "fix"
components: ["script/review-core"]
evidence: ["session sighting"]
watches: []
test: "tests/scripts/test_review_driver.py::ReviewDriverFailureClassesTest.test_a_fix_in_an_untouched_module_the_finding_names_is_kept"
---

## Change

`stray_guard.py` is the one fix-round guard. `finding_targets` gives each accepted finding's file plus every repo file its title or detail names; `review_core.round_scope` joins the accepted findings' targets to the review scope, once, for the fix action, the check-fix action and the verify step. `guard_pass` puts the pass back whole once, for a stray file or for a removed lock or transaction. `guard_removal.py` is folded in and deleted, and the check-based keep of stray files is gone. A guard word is now a whole name (`atomic`, `transactional`, `synchronized`) or a name whose last word is lock, mutex, semaphore or flock, so `lockedInvoices`, `unlock` and `block` no longer count.

## Evidence

Three /review runs in a row on one branch ended stray_files with no credit: a smell finding named an owner module in scripts/lib, the fix pass edited it, and the guard put back the whole round. A rewrite of a line that used a variable named lockedInvoices stopped a loop as a removed lock.

## Result

The new driver test fails on the old core with reason stray_files and passes with the change. Edits to files no finding names are still put back whole. review/ goes from 3865 to 3796 lines; the two guard files from 281 to 216. A target named only in an ask's accepting ruling counts too: `finding_text` now carries the ruling, and the fixer reads the same text.

## Watch

-

## Back-out

-
