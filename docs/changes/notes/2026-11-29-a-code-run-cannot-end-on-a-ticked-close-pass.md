---
type: "Change"
change_type: "fixed"
title: "A /code run cannot end on a ticked close pass without /close-branch and ticked boxes"
description: "A script check sends a /code fork back at SubagentStop and at SubagentHandback when a coder ticked a close-pass phase and the fork never ran /close-branch, or a counted criteria box is still open."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-29T09:29:47-06:00"}
seq: 7
kind: "fix"
components: ["script/fork-close-pass", "script/staged-claim-gate", "script/coder-gate"]
evidence: ["tests"]
watches: []
test: "tests/scripts/test_fork_close_pass.py::ForkClosePassTests::test_a_ticked_close_pass_with_no_close_branch_call_is_sent_back_however_the_run_ends"
---

## Change

lib/fork_close_pass.py reads the fork and its child coders, linked by parentAgentId. It reads box state through lib/close_pass_boxes.py. It fails open with a stderr line, which names each unreadable meta file once, and keeps no state file.

## Evidence

tests

## Result

A /code run that ticked a close pass with no /close-branch call, or with a counted box open, is blocked at both exits.

## Watch

—

## Back-out

Revert the commit.
