---
type: "Change"
change_type: "changed"
title: "Skills call the escape, verdict and branch-row scripts"
description: "Skills call the escape, verdict and branch-row scripts and no longer write escape fields by hand."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-11T18:23:20-06:00"}
seq: 17
kind: "fix"
components: ["skill/escape", "skill/commit", "skill/close-branch", "skill/review-findings", "skill/refactor", "skill/cc", "skill/pr-comments", "skill/audit", "skill/eng-spec", "script/claude-md"]
evidence: ["census"]
watches: []
test: ""
---

## Change

Skill prompt texts under claude/.claude/skills now call the scripts. The escape, commit, cc, refactor, review-findings, pr-comments, audit review, eng-spec 6b-review and close-branch texts, and the shared escape-ratchet, refactor-rows and review-loop files, drop the hand-written escape fields guard, miss_reason and gate_missed. They call fix_loop_end.py seed and escape, log_escape.py, verifier_rows.py record and log_branch_row.py instead. escape-ratchet.md is now a guard follow-up. claude/.claude/scripts/CLAUDE.md gains owner lines for the new scripts. 13 files, 65 insertions, 110 deletions.

## Evidence

census: the change is read from git diff --stat of the unstaged files under claude/.claude. No test or run was made for this note.

## Result

The prompt texts name the scripts that write the escape, verdict and branch rows.

## Watch

-

## Back-out

-
