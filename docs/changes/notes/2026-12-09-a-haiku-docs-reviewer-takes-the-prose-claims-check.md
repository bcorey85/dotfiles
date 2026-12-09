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
---

## Change

- `agents/docs-reviewer.md` (new, `model: haiku`, tools Bash, Read, Grep): its duty is the prose-claims paragraph moved word for word from the code reviewer's Step 2. Findings grade by the severity core with the code pack and carry class `docs`, so the driver's schema, review_core and the finding loggers read them unchanged.
- `agents/code-reviewer.md`: the prose-claims paragraph is gone, and the role line names docs-reviewer as the owner of prose claims. The Step 3 Comments bullet (comment bloat) stays with Opus.
- `review_core.select_reviewers`: every review outside phase scope adds `docs-reviewer` after the code reviewers, each round. Phase reviews still run the test-reviewer alone.
- `/peer-review` step 4 dispatches `docs-reviewer` beside `code-reviewer`, so a peer review still checks prose claims.
- `opencode/.config/opencode/agents/docs-reviewer.md` (new): the opencode port, with opencode frontmatter and the same body, so opencode's `/peer-review` finds the agent.
- `log-review-finding` lists `docs-reviewer` as a gate name, refuses a deferred source-less docs-reviewer fix row at phase or standalone scope as it does for code-reviewer, the README names it in the close-branch loop.

## Evidence

Blind-graded bench (agent-evals finding 2026-12-09-haiku-prose-pass-matches-the-opus-code-reviewer-on): the Haiku prose pass caught 17 to 18 of 18 misleading false lines against Opus's 18 of 18, at about 1/40 the cost. Finding 2026-11-11-cutting-the-docs-and-structure-duties-from-the showed no bug-catch loss in the code reviewer without the duty. The user ruled the switch on 2026-12-09, so no rule-meter run was made.

## Result

Prose claims get their own Haiku pass; the Opus reviewer spends no turns on them. `tests/scripts/test_review_core.py` pins the new reviewer set.

## Watch

Docs-class escapes in the Aikido review findings. If they rise after landing, the switch is revisited. No intake metric reads Aikido findings yet, so the watch list is empty.

## Back-out

Restore the paragraph and lens entry in `code-reviewer.md`, drop `docs-reviewer` from `select_reviewers` and its tests, and delete `agents/docs-reviewer.md`.
