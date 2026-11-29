# close-branch fallback skips the no-part full-check result

Source: ~/agent-evals/queue/close-branch-fallback-skips-the-no-part-full-check.md


## Context
The dotfiles lane fix/review-loop-frontend-no-backend-suite added the full_check.py result `not run (the change touches no part of the discovered check)`. close-branch/SKILL.md step 1 falls back to the one command that runs every lint, type check and test only when the result prints `not run (no check found`. A frontend-only branch in a Django repo with frontend/package.json now gets the no-part result, the fallback does not fire, and the branch closes with no check at all. Decision 128.

## Done when
close-branch runs a fallback check (or the frontend package's own tests) on the no-part result, and a test or script check fails before the change and passes after.

## Comments

none
