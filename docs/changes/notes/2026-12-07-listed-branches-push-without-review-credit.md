---
type: "Change"
change_type: "added"
title: "Listed branches push without review credit"
description: "A branch named in the repo's Push without review entry in ~/.claude/CLAUDE.local.md pushes with no review credit row; the protected-branch refusal still runs first."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T14:29:54-06:00"}
seq: 18
kind: "user-rule"
components: ["script/push-branch", "script/review-credit", "script/local-check", "script/git-discipline-gate"]
evidence: ["incident"]
watches: []
asked: "2026-12-07: named branches of a personal repo may push with no review credit, set per repo in the machine-local CLAUDE.local.md and never in the repo"
---

## Change

`lib/local_check.py` reads a new entry, `Push without review (<repo name>): <branch>[, <branch>]`, keyed on the main checkout's folder name like the other entries. `review_credit.unreviewed_push` (shared by push_branch and git_discipline_gate rule 8) lets a listed branch push with `allowed_by` `listed-unreviewed-branch`; push_branch reports that as its reason. `gh pr create` from a listed branch is still judged against the base. A repo with credit rows, a changed credit, and the protected or default-branch refusal are untouched.

## Evidence

incident: after the no-record push refusal, every agent-evals push from bench-base (its working base, not the GitHub default) was refused.

## Result

Replay of push_branch --dry-run on a scratch clone of agent-evals with an unreviewed code commit on bench-base: no entry refused, entry allowed as listed-unreviewed-branch, a same-content repo under another name refused, master listed in the entry still refused as protected.

## Watch

-

## Back-out

Remove the entry line from ~/.claude/CLAUDE.local.md, or revert the commit.
