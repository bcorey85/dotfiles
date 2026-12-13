---
type: "Change"
change_type: "fixed"
title: "The close-pass check counts a tick the code-fork made itself"
description: "A code-fork that ticks its close pass with plan_edit.py tick and never runs /close-branch is sent back."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-12T21:26:55-06:00"}
seq: 57
kind: "fix"
components: ["script/fork-close-pass", "script/coder-gate"]
asked: "2026-12-12: the user approved this lane's bug and stale-text fixes in its held components"
evidence: ["reproduction"]
watches: []
test: "tests/scripts/test_fork_close_pass.py::ForkClosePassTests.test_a_close_pass_the_fork_ticked_itself_with_no_close_branch_call_is_sent_back"
---

## Change

`lib/fork_close_pass.py` reads the code-fork's own `plan_edit.py tick <plan> <N>` calls from the code-fork's review, beside its coders' Edit ticks. Either counts only when the plan's close pass is ticked now. A tick that names the plan's task folder resolves to the plan file through `plan_format.plan_file_of`, so it is read like a tick that names the file.

## Evidence

The prose loop ticks a phase from the code-fork with `plan_edit.py tick`; the check read only coder Edit calls, so a close pass the code-fork ticked passed with no /close-branch call.

## Result

Both hand-back hooks send such a code-fork back; the 21 fork-close-pass tests pass.

## Watch

-

## Back-out

Revert the change.
