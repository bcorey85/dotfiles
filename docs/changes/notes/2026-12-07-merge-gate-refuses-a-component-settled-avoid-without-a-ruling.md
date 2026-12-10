---
type: "Change"
change_type: "added"
title: "The merge gate refuses a change note for a component settled avoid unless it records a newer ruling or finding"
description: "A new settled check reads the newest settled finding of each component a branch's change notes list and refuses the landing when it is avoid, unless a note records a user ruling dated after it in asked or cites a newer finding in proof."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-07T23:30:00-06:00"}
seq: 36
kind: "fix"
components: ["script/merge-gate"]
evidence: ["tests", "user rule"]
watches: []
test: "tests/scripts/test_merge_gate_checks.py::MergeGateChecksTest::test_a_component_settled_avoid_refuses_without_a_recorded_ruling"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

- `claude/.claude/scripts/lib/settled_ruling.py` (new): rebuilds agent-evals' component pages with `build_findings.py`, reads a component's Settled section through `build_findings.py settled`, names the date of its newest finding when that finding's kind is avoid, and says whether a change note's `asked` is dated after it or its `proof` cites a newer finding that exists in `findings/`. A component with no page, which no finding names, passes; a missing script, a failed build or any other failure of the read raises an error that names the step.
- `claude/.claude/scripts/tools/merge_gate.py`: the `settled` check runs that read for each component the branch's change notes list, and fails for an avoid component with no such note. A read that cannot run fails the check.
- `claude/.claude/scripts/CLAUDE.md`: the owner of the settled read and the check count.

## Evidence

`test_merge_gate_checks.py` covers a settled-avoid component refusing, an `asked` ruling dated after the finding landing, and a cited newer finding landing.

## Result

`test_merge_gate.py` passes and `bash tests/lint.sh` is clean on the changed files. The check reads only the Settled section, which carries no disposition, so a component whose newest finding is HOLD is not refused.

## Watch

—

## Back-out

Revert this commit on dotfiles `master`.
