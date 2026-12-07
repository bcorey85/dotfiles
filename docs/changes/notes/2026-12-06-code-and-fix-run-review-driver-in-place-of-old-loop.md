---
type: "Change"
change_type: "changed"
title: "/code and /fix run review_driver.py in place of the old review loop"
description: "/code step 5 and /fix now invoke review_driver.py (with --findings for /fix), dropping old-loop-only features and deleting handoff-block.md."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-06T17:00:00-06:00"}
seq: 18
kind: "user-rule"
components: ["skill/code", "skill/fix", "script/review-core"]
evidence: ["user ruling"]
watches: []
asked: "2026-12-06: the user ruled that review_core is the only review engine and /code and /fix must move onto review_driver.py."
---

## Change

- `claude/.claude/skills/code/SKILL.md` step 5 and Resume now run `review_driver.py --harness claude --repo <repo> --base <phase base> --state <run folder>/review-core-state.json --check 'python3 ~/.claude/scripts/review/full_check.py ...' --max-rounds 2 --rule-asks` (with `--plan`/`--phase`, `--fix-model`, and `--notes-file` as needed), routing on `<run folder>/review-result.json` (`action: ask` stops for user ruling and resumes via `review_core.py rule` + `--resume`; `action: done` with `credit: recorded` or `empty_diff` advances to phase gates).
- `claude/.claude/scripts/review/review_driver.py` adds `--findings <json>` to seed round-one findings (`review_core.py record` right after `start`) and inlines the small base/plan/brief/receipt helpers it previously imported from `review_launch.py`, `review_loop_prompt_file.py`, and `capped_review.py`. `review_core.py` inlines `paths_differing_from_head` and clears `done_reason` when `record` adds actionable findings onto an empty-diff state.
- `claude/.claude/skills/fix/SKILL.md` and `claude/.claude/skills/_shared/review-fork-run.md` write findings to `<run folder>/fix-findings.json` and run `review_driver.py --findings <run folder>/fix-findings.json` (`no-review` maps to `--max-rounds 1`).
- `claude/.claude/skills/_shared/handoff-block.md` is deleted (no remaining readers).

Dropped old-loop features that `review_core` lacks:
- Hand-back packets (`converged` / `deferred` / `cap-reached` / `plan-impact` / `setup-fault` JSON packets) and `handoff.txt` handoff blocks.
- Held asks, user-only ask relays (`asks-done --by session|user --packet`), and `phase_asks.py` batch ruling.
- Plan-impact adoption and `RESOLVED:` deferrals inside the review loop (coder `PLAN-IMPACT:` blocks still settle at phase end in `/code`).
- Escape logging and Aikido PR reply flags in `review_fix.py`.
- Per-finding / per-run telemetry rows (`log-review-finding`, `log-review-metrics`) from `/code` and `/fix`.
- `--ruled-out`, `--ci-gate`, `+deep`, `iter=N`, comment-removal guard, criteria-quote guard, sign-off-line guard, and nearest-function / dead-weight smell blocks.

## Evidence

User ruling on 2026-12-06 following REVIEWCORE3: one review engine (`review_core` + `review_driver`), not two.

## Result

Not measured on live sessions yet.

## Watch

None.

## Back-out

Revert the `feat/review-core-everywhere` branch.
