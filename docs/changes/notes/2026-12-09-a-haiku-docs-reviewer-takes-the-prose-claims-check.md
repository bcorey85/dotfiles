---
type: "Change"
change_type: "changed"
title: "A Haiku docs reviewer takes the prose-claims check from the code reviewer"
description: "The prose-claims check moves out of the Opus code reviewer into a new Haiku docs-reviewer that runs beside it in every review outside a phase review."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-09T10:25:38-06:00"}
seq: 2
kind: "user-rule"
components: ["agent/code-reviewer", "agent/docs-reviewer", "script/review-core"]
evidence: ["bench run", "user rule"]
watches: []
test: ""
asked: "2026-12-09: the user ruled to move the prose-claims check to a Haiku agent now, with no shadow run"
proof: ["user ruling 2026-12-09: switch now, no shadow run"]
---

## Change

- `claude/.claude/agents/docs-reviewer.md` (new, `model: haiku`, tools Bash, Read, Grep): its duty is the prose-claims paragraph moved word for word from the code reviewer's Step 2. Findings grade by the severity core with the code pack and carry class `docs`, so the driver's schema, review_core and the finding loggers read them unchanged.
- `claude/.claude/agents/code-reviewer.md`: the prose-claims paragraph is gone, and the role line names docs-reviewer as the owner of prose claims. The Step 3 Comments bullet (comment bloat) stays with Opus.
- `claude/.claude/scripts/review/review_core.py` `select_reviewers`: every review outside phase scope adds `docs-reviewer` after the code reviewers, each round. Phase reviews still run the test-reviewer alone.
- `claude/.claude/skills/peer-review/SKILL.md`: step 4 dispatches `docs-reviewer` beside `code-reviewer`, so a peer review still checks prose claims.
- `opencode/.config/opencode/agents/docs-reviewer.md` (new): the opencode port, with opencode frontmatter and the same body, so opencode's `/peer-review` finds the agent.
- `claude/.claude/skills/review/log-review-finding` lists `docs-reviewer` as a gate name and refuses a deferred source-less docs-reviewer fix row at phase or standalone scope, as it does for code-reviewer.
- `claude/.claude/README.md` names `docs-reviewer` in the close-branch loop.
- `claude/.claude/skills/_shared/severity-packs/code.md`: the Scope drops prose claims from the code reviewer's lenses and says docs-reviewer's prose findings also grade under this pack.

## Evidence

Blind-graded bench (agent-evals finding 2026-12-09-haiku-prose-pass-matches-the-opus-code-reviewer-on): the Haiku prose pass caught 17 to 18 of 18 misleading false lines against Opus's 18 of 18. The 2026-11-11 round (finding 2026-11-11-cutting-the-docs-and-structure-duties-from-the), which removed both the prose and structure duties, caught 12 of 28 real bugs against 11, inside single-run noise, so the bug-side effect of the prose-only removal is unmeasured (agent-evals finding 2026-12-09-haiku-prose-pass-matches-the-opus-code-reviewer-on, Limits). The saving is the prose duty's share of an Opus review, not 40x. The user ruled the switch on 2026-12-09, so no rule-meter run was made.

## Result

Prose claims get their own Haiku pass; the Opus reviewer spends no turns on them. `tests/scripts/test_review_core.py` pins the new reviewer set.

## Watch

Docs-class escapes in the Aikido review findings. If they rise after landing, the switch is revisited. No intake metric reads Aikido findings yet, so the watch list is empty.

## Back-out

Restore the paragraph and lens entry in `code-reviewer.md`, drop `docs-reviewer` from `select_reviewers` and its tests, and delete `agents/docs-reviewer.md`.
