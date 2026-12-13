---
type: "Change"
change_type: "changed"
title: "Peer review reports acceptance criteria, maintenance costs and critical omissions"
description: "Peer review explains how QA can check each requirement or what prevents it, and omits speculative work even from private asks."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-12T17:49:50-06:00"}
seq: 49
kind: "user-rule"
components: ["skill/peer-review"]
evidence: ["user rule", "rule meter"]
watches: []
impact: {"metric": "quality", "before": 16, "after": 0, "unit": "reports flagging a harmless comment out of 16 replays", "better": "lower", "finding": "2026-12-12-peer-review-omits-the-cosmetic-request-while"}
asked: "2026-12-12: Report requirement coverage, serious maintenance problems and critical omissions without recommending disproportionate defenses."
unmeasured: "The report replay does not measure discovery in a live review, actual comments posted or time saved."
---

## Change

`claude/.claude/skills/peer-review/SKILL.md` replaces the search for surprising edge cases and the five feedback tiers with AC verdicts, concrete maintenance costs and critical failures. After checking all three, a reviewer can report that nothing warrants a comment.

`claude/.claude/skills/_shared/severity-packs/peer.md` applies the same standard to reviewers, the main agent and asks. Recommendations must justify their added complexity. This does not change the automated review loop.

## Evidence

User rule. The rule meter compared the old and new review instructions on two TypeScript web application diffs. For each diff, Sonnet received the same numbered sources and the same two reviewer reports in both versions.

## Result

With the new scope off, 16/16 reports flagged a harmless comment. With it on, 0/16 did. Both versions kept the missing filters and the critical failures: a write that changed stored names and an error reported as an empty workload.

The combined check also required a maintenance finding. It passed in 0/8 off and 8/8 on for client badges, and 0/8 off and 7/8 on for workload bands. The last report identified all three copies of the threshold rule in words the grader missed.

A separate clean endpoint check returned no findings despite a suggestion to add an exception handler for a value the endpoint cannot produce. After aligning the term `ask` with the glossary, a separate client badge check passed 0/1 off and 1/1 on.

## Watch

Check whether real reviews keep the consequential findings without forwarding speculation. Skill usage counts do not measure this.

## Back-out

Restore the peer pack and the matching peer review skill together.
