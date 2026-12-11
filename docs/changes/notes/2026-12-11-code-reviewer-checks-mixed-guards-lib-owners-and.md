---
type: "Change"
change_type: "changed"
title: "code-reviewer checks mixed guards, lib owners and validation order"
description: "code-reviewer gains three checks from the full script audit (#87): test a guard, allowlist or credit check against a mixed part-allowed/part-denied counterexample it never ran; flag a call-site workaround of a shared helper instead of fixing the lib/ owner; flag a move, rewrite or delete that mutates before its inputs are validated."
generated: {"by": "pi/muse-ember-1.1-free", "at": "2026-12-11T14:32:38-06:00"}
seq: 9
kind: "user-rule"
components: ["agent/code-reviewer"]
evidence: ["agent-evals#87"]
watches: []
test: ""
asked: "2026-12-11: user directed building the three code-reviewer checks from the script audit and committing the worktrees instead of leaving them uncommitted, ahead of the Dec 13 meter cells"
unmeasured: "GR01/GR02, FO01/FO02 and VM01/VM02 rule-meter cells (on/off arms, tune plus held-out per check) are built and dry-run; the real cells wait on the weekly quota reset 2026-12-13 17:00 America/Chicago. The edits were committed 2026-12-11 at the user ruling (no uncommitted trees left sitting), ahead of the cells. Per the #87 done-when, only rules that score MOVES stay; revert the rest after rule_trials build."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
queue: "87"
---

## Change

- `agents/code-reviewer.md` Step 2 gains two checks: a guard, allowlist or credit check is tested against a mixed counterexample (part-allowed and part-denied content in one command, line or file) and flagged when that case passes it; a change that mutates (move, rewrite, delete) before validating its inputs is flagged.
- Step 3 gains the fix-the-owner check: a diff that works around a shared helper at one call site instead of fixing the helper is flagged; the fix belongs in the lib/ owner every caller shares.

## Evidence

agent-evals#87: a read-only audit of all 300 git-tracked scripts under claude/.claude/ surfaced the three defect classes (guard granularity, local workarounds instead of the lib owner, validate-after-mutate) across rg_path_gate, comment_bloat_gate, wait_loop_gate, reviewed_tree, verify_common, merge_gate_state, stage.mjs, lane_entries, phase_start and review_launch. No trial existed for these checks (rule_trials search). Rule-meter scenarios GR01/GR02 (guard-counterexample), FO01/FO02 (fix-the-owner) and VM01/VM02 (validate-before-mutate), reply-only opus, detectors via make_detect_reviewer_flags in bin/rule_meter_checks/routing.py (agent-evals branch fix/reviewer-checks-meter). Dry runs pass all 36 cells; off-arm cuts verified against the live agent file; wiring tests green (10).

## Result

The three checks are committed in dotfiles (user ruling 2026-12-11: no uncommitted trees left sitting) ahead of the cells at the 2026-12-13 quota reset; then rule_trials build records the verdicts and only MOVES rules keep their text here.

## Watch

-

## Back-out

Remove the two Step 2 paragraphs and the Step 3 fix-the-owner paragraph from agents/code-reviewer.md and drop the GR/FO/VM scenarios and detectors in agent-evals.
