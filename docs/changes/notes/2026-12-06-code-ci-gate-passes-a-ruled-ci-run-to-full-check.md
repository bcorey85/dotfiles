---
type: "Change"
change_type: "changed"
title: "/code --ci-gate passes a ruled CI run to full_check as the test gate"
description: "full_check.py takes --ci-gate <run>; /code passes it in its review's --check when the user ruled a CI run is the test gate."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T18:53:09-06:00"}
seq: 29
kind: "user-rule"
components: ["skill/code", "script/full-check"]
evidence: ["user ruling"]
watches: []
test: "-"
asked: "2026-12-06: the user ruled that /code --ci-gate <run> comes back on review_driver."
---

## Change

`full_check.py --ci-gate <run>` runs no command and reads `not run (CI gate: <run>)`; the receipt is satisfied only when lib/ci_run.py finds the run verifies the tree, so review_driver's credit holds only then. /code step 5 adds the flag inside `--check` when the user ruled a CI run is the test gate. Issue #107.

## Evidence

user ruling

## Result

Targeted tests pass; full_check.run already carried the CI-gate path.

## Watch

-

## Back-out

-
