---
type: "Change"
change_type: "fixed"
title: "A session that only reads a checkout no longer holds it"
description: "The checkout-holder refusal counts only a live session that has written a file inside the checkout, so a peer review in another window no longer blocks /code."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-08T09:33:19-06:00"}
seq: 5
kind: "fix"
components: ["script/session-registry", "script/code-launch-gate", "script/phase-start"]
evidence: ["test"]
watches: []
test: "tests/scripts/test_phase_start.py::PhaseStartTest.test_a_live_session_that_only_edits_outside_the_checkout_does_not_hold_it"
---

## Change

`session_registry.checkout_holder_refusal` now counts another live session as the checkout's holder only when it or one of its subagents made an Edit, Write, MultiEdit or NotebookEdit call on a file inside the checkout. Before, any live session whose cwd was in the checkout held it.

## Evidence

A test registers a live session in the checkout whose only edit is outside it, and phase_start passes. The existing refusal test now gives its holder an edit inside the checkout and still refuses.

## Result

`/code` (code_launch_gate, phase_start) and the review driver are no longer refused by a window that only reads the checkout, such as a `/peer-review` working in its own worktree. A session that has edited the checkout still holds it.

## Watch

-

## Back-out

Revert the change to `lib/session_registry.py`.
