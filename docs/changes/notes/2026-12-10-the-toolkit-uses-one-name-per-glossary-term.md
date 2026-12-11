---
type: "Change"
change_type: "changed"
title: "The toolkit uses one name per glossary term"
description: "The glossary is settled and the toolkit's prose, printed text and ruling flags use its canonical names."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-10T16:44:15-06:00"}
seq: 7
kind: "user-rule"
components: ["method/glossary", "script/review-core", "script/review-driver", "script/code-phase", "agent/code-reviewer", "shared/review-loop"]
evidence: ["user rule"]
watches: []
test: ""
asked: "2026-12-10: the user ruled to make the glossary and toolkit consistent, taking the orchestrating session's recommendation on every open naming item, relayed by the session Domain-language-reviewer on dotfiles glossary"
proof: ["full dotfiles suite on 5e0e11d7e (2026-12-10): 6408 tests in 275 files, 0 failed, lint clean"]
---

## Change

- `docs/glossary.md`: one name per role (orchestrating session, lane, dispatch, block), AC for one item, ruling over decision, ask over question, held only for an ask outcome. New entries: lane, dispatch, open question, pending, deferred, review credit, review loop, nit, hand-back, ticket, land, plan drift; the open-questions section is gone. Definition fixes for code-fork, stop file, decision log, full-check receipt, tree fingerprint, full check, coder packet, protected file, fix pass, reviewed tree and convergence.
- `review_core.py rule` takes `--ruling` and `--ruled-by` (was `--decision`, `--decided-by`); the rule output, the ask-ruler and coder-question ruler schemas use the key `ruling`. The review state's prior findings key is `prior_findings`; the fix coder prompt lists `## Findings`. `/code`'s rulings file is `coder-asks.json` and its headings print `CODER ASKS`.
- Word swaps only, in: `claude/.claude/CLAUDE.md`, `claude/.claude/README.md`, `claude/.claude/agents/code-reviewer.md`, `claude/.claude/agents/complexity-reviewer.md`, `claude/.claude/agents/docs-reviewer.md`, `claude/.claude/agents/plan-reviewer.md`, `claude/.claude/agents/plan-verifier.md`, `claude/.claude/agents/smell-reviewer.md`, `claude/.claude/agents/spec-criteria.md`, `claude/.claude/agents/spec-leak-check.md`, `claude/.claude/agents/test-intent-reviewer.md`, `claude/.claude/agents/test-reviewer.md`, `claude/.claude/skills/_shared/closing-phases.md`, `claude/.claude/skills/_shared/escape-ratchet.md`, `claude/.claude/skills/_shared/lane-brief.md`, `claude/.claude/skills/_shared/nvim-jump.md`, `claude/.claude/skills/_shared/plan-format.md`, `claude/.claude/skills/_shared/review-fork-run.md`, `claude/.claude/skills/_shared/review-loop.md`, `claude/.claude/skills/_shared/reviewer-calibration.md`, `claude/.claude/skills/_shared/severity-packs/code.md`, `claude/.claude/skills/_shared/severity-packs/peer.md`, `claude/.claude/skills/architect-core/SKILL.md`, `claude/.claude/skills/audit/review.md`, `claude/.claude/skills/audit/usage.md`, `claude/.claude/skills/cc/SKILL.md`, `claude/.claude/skills/close-branch/SKILL.md`, `claude/.claude/skills/code/SKILL.md`, `claude/.claude/skills/code/phase-end-block.md`, `claude/.claude/skills/coder-core/SKILL.md`, `claude/.claude/skills/drive/SKILL.md`, `claude/.claude/skills/eng-spec/phases/3-scope.md`, `claude/.claude/skills/eng-spec/phases/4-explore.md`, `claude/.claude/skills/eng-spec/phases/5-decisions.md`, `claude/.claude/skills/eng-spec/phases/6-finalize.md`, `claude/.claude/skills/eng-spec/phases/6b-review.md`, `claude/.claude/skills/fix/SKILL.md`, `claude/.claude/skills/hillclimb/SKILL.md`, `claude/.claude/skills/hillclimb/reader-brief.md`, `claude/.claude/skills/list/SKILL.md`, `claude/.claude/skills/peer-review/SKILL.md`, `claude/.claude/skills/pr-comments/SKILL.md`, `claude/.claude/skills/refactor/SKILL.md`, `claude/.claude/skills/test-audit/SKILL.md`.
- Agents, skills, rules, both CLAUDE.md files and script prose swap to the canonical words. No rule changes meaning.

## Evidence

user rule: the ruling was relayed on 2026-12-10 by the orchestrating session; word swaps only, so no rule-meter run.

## Result

The glossary lists no open naming questions, and the toolkit's prose uses its canonical words. Keys other programs own (hook `decision`/`permissionDecision`, the `ask_decided_by` row field) are unchanged.

## Watch

-

## Back-out

Revert the branch's commits.
