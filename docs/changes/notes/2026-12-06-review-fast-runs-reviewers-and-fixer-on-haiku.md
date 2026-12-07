---
type: "Change"
change_type: "changed"
title: "/review +fast runs reviewers and fixer on haiku again"
description: "/review maps +fast to review_driver --review-model haiku --fix-model haiku; +deep, --ruled-out and /fix +deep, iter=N stay dropped."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T18:53:18-06:00"}
seq: 31
kind: "fix"
components: ["skill/review"]
evidence: ["census"]
watches: []
test: ""
---

## Change

/review `+fast` maps to `--review-model haiku --fix-model haiku`, as the old loop's `--fast` ran reviewers and fix coder on haiku. Dropped: `+deep` (a no-op in the scripted loop: reviewers already ran on their agents' own model), `--ruled-out` and /fix `iter=N` (nothing in the new /review emits an `iter:` handoff). Issue #101.

## Evidence

census: work agent-usage rows show 11 code-reviewer dispatches on haiku (Jul–Oct) and 9 /review runs with haiku-heavy token rows in review-loop-cost-rows (2026-09-25 to 2026-11-03). `-deep` reviewer dispatches: 0 after 2026-10 (last code-reviewer-deep: 2026-09). `--ruled-out`: 0 work rows name it; the logs keep no skip reasons, so they cannot answer it. `iter=N`: no field records the flag.

## Result

-

## Watch

-

## Back-out

-
