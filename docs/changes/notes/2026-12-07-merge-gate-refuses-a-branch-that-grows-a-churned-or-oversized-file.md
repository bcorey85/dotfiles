---
type: "Change"
change_type: "added"
title: "The merge gate refuses a branch that grows a churned or oversized file unless one of its issues is a hotfix"
description: "A new collapse check finds each existing file the branch grows by net lines that is over its line limit or has 5 fix commits in 90 days, opens or updates a collapse issue for it, and refuses the landing unless a queue issue claimed on the branch carries the hotfix label."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-07T23:00:00-06:00"}
seq: 35
kind: "fix"
components: ["script/merge-gate", "script/concentration"]
evidence: ["tests", "user rule"]
watches: []
test: "tests/scripts/test_merge_gate_checks.py::MergeGateChecksTest::test_growing_a_file_over_the_line_limit_opens_a_collapse_issue_and_refuses"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

- `claude/.claude/scripts/code/concentration.py`: `collapse_findings` returns the files a branch grows by net lines that are over the line limit or have the churn threshold's fix commits (the counter of `fix_churn.py`). The per-lane `GODFILE:` advisory line is gone; the same limit now feeds the gate.
- `claude/.claude/scripts/lib/collapse_queue.py` (new): reads the open queue issues, finds the issues a branch is claimed under and whether each is a hotfix, and opens or updates a file's collapse issue through `gh_queue.py`. A queue that cannot be read or written raises an error that names the step.
- `claude/.claude/scripts/tools/merge_gate.py`: the `collapse` check opens or updates the collapse issue of each finding and fails unless one of the lane's issues is a hotfix. A file the branch shrinks or leaves the same size never triggers it. A queue it cannot reach fails the check.
- `claude/.claude/skills/close-branch/SKILL.md`: the `GODFILE:` line is no longer listed as a finding.
- `claude/.claude/scripts/CLAUDE.md`: the owners of the finding and of the queue calls.

## Evidence

`test_merge_gate_checks.py` covers a file grown over the limit and a file with five fix commits each refusing, a shrunk file landing, a hotfix lane landing with the collapse issue still opened, and an unreachable queue refusing.

## Result

`test_merge_gate.py` passes (64 tests) and `bash tests/lint.sh` is clean on the changed files.

## Watch

—

## Back-out

Revert this commit on dotfiles `master`.
