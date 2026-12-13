---
type: "Change"
change_type: "added"
title: "Domain-language reviewer joins the review loop when a repo tracks a glossary"
description: "A provisional Haiku reviewer checks the words a diff adds against the repo glossary and the plan's word rulings; the review loop sends it in every non-phase round when the repo tracks a glossary.md."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-10T14:45:58-06:00"}
seq: 5
kind: "user-rule"
components: ["agent/domain-language-reviewer", "skill/review-loop"]
evidence: ["judgment"]
watches: []
test: ""
asked: "2026-12-10: build a barebones domain-language reviewer on Haiku and run it in the review loop; glossary layouts differ by repo, so no script parses them"
proof: []
unmeasured: "Graded on one branch only (agent-evals finding 2026-12-10-draft-domain-language-reviewer-round-0-retired); no bench yet. Added cost per review round: one git ls-files call, plus one Haiku reviewer when a glossary exists."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

New agent `domain-language-reviewer` (Haiku, read-only, marked provisional). It reads every tracked `glossary.md` as written, the plan's word rulings when a plan is named, and the diff's added lines, reads every added line of every file, writes no file, and flags retired words, aliases, miscased named terms (`firm admin` for `Firm Admin`), internal words in text a person reads, and one concept named two ways. `review_core.select_reviewers` adds it beside the code and docs reviewers in non-phase rounds when `review_loop_plan.domain_sources` finds a glossary; `review-loop.md` Step 2 says the same.

## Evidence

Judgment: the user's ask, after two hand corrections of domain words on one work branch.

## Result

`test_review_core.py` passes (52 tests).

## Watch

None.

## Back-out

Revert the commit.
