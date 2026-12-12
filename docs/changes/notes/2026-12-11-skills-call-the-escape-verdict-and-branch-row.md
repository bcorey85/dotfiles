---
type: "Change"
change_type: "changed"
title: "Skills call the escape, verdict and branch-row scripts"
description: "Skills call the escape, verdict and branch-row scripts and no longer write escape fields by hand."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-11T18:23:20-06:00"}
seq: 17
kind: "procedure-rule"
components: ["skill/escape", "skill/commit", "skill/close-branch", "skill/review-findings", "skill/refactor", "skill/cc", "skill/pr-comments", "skill/audit", "skill/eng-spec", "script/claude-md"]
evidence: ["census"]
watches: []
proof: ["2026-12-11 run: `sh claude/.claude/scripts/tools/rule-anchors.sh check` printed no STALE or UNANCHORED line and exited 0 over the edited skill files; `python3 claude/.claude/scripts/telemetry/log_escape.py --help` and `log_branch_row.py --help` print the usage the skill text calls"]
---

## Change

Skill prompt texts now call the scripts. These files drop the hand-written escape fields guard, miss_reason and gate_missed. They call fix_loop_end.py seed and escape, log_escape.py, verifier_rows.py record and log_branch_row.py instead. escape-ratchet.md is now a guard follow-up. claude/.claude/scripts/CLAUDE.md gains owner lines for the new scripts. 13 files, 65 insertions, 110 deletions.

Edited rule files: `claude/.claude/skills/_shared/escape-ratchet.md`, `claude/.claude/skills/_shared/refactor-rows.md`, `claude/.claude/skills/_shared/review-loop.md`, `claude/.claude/skills/audit/review.md`, `claude/.claude/skills/cc/SKILL.md`, `claude/.claude/skills/close-branch/SKILL.md`, `claude/.claude/skills/commit/SKILL.md`, `claude/.claude/skills/eng-spec/phases/6b-review.md`, `claude/.claude/skills/escape/SKILL.md`, `claude/.claude/skills/pr-comments/SKILL.md`, `claude/.claude/skills/refactor/SKILL.md`, `claude/.claude/skills/review-findings/SKILL.md`.

## Evidence

census: the change is read from git diff --stat of the files under claude/.claude. The proof is the rule-anchors run and the two --help runs named in the proof list.

## Result

The prompt texts name the scripts that write the escape, verdict and branch rows.

## Watch

-

## Back-out

-
