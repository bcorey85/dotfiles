---
type: "Change"
change_type: "fixed"
title: "A scoped check from the user's local entry keeps its full-check receipt"
description: "A targeted test step from the CLAUDE.local.md Quality check entry no longer voids the full-check receipt; repo and discovered checks still do."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-12T17:12:03-06:00"}
seq: 47
kind: "fix"
components: ["script/full-check"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_full_check_receipt.py::CreditAfterCheckTest.test_a_scoped_check_from_the_local_entry_earns_credit_but_a_repo_line_does_not"
---

## Change

The receipt reader lets a started row with source local through a targeted test step, as it does source overridden.

## Evidence

census

## Result

A passing scoped check from the user's own entry earns review credit for no_actionable_findings and max_rounds_reached.

## Watch

-

## Back-out

-
