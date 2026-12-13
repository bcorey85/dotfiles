---
type: "Change"
change_type: "changed"
title: "/fix runs the review loop from skill prose"
description: "/fix runs `_shared/review-loop.md` with its findings as seeded round-1 fixes in place of review_driver.py through code_wait.py review; fix_loop_end.py reads the `fix-loop-end.json` file /fix writes in place of review_core's state."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-11T15:09:38-06:00"}
seq: 9
kind: "user-rule"
components: ["skill/fix", "agent/review-loop"]
evidence: ["user rule"]
watches: []
test: ""
asked: "2026-12-11: the user ruled that every caller of the scripted review loop moves to the prose loop, /fix included, which #395 phase 1 left out by mistake"
proof: ["user ruling 2026-12-11: every scripted-loop caller goes", "change note 2026-12-09-the-review-loop-runs-from-skill-prose-in-code"]
queue: "395"
---

## Change

- `skills/fix/SKILL.md` runs `_shared/review-loop.md` with the same inputs the driver call had: the findings file as seeded findings, `<round budget>` 2 (1 with `no-review`), the full check, the loop's own ask ruling, the lane and the scope. The pathless-finding resolve step (#172) still runs before the loop. `+fast` sets the coder model to haiku. The loop's state is `<run folder>/fix-loop.md`, apart from /code's `review-loop.md`. Resume and the stop file follow /review's pattern; `review-stop.md` stays where `code_relay.py` reads it.
- `_shared/review-loop.md` gains three inputs: seeded findings (round 1 sends no reviewer; the seeds are its findings, an empty diff does not end round 1, and seeds get no rows), `<round budget>`, and a coder model. /fix's scopes and lanes are named.
- `_shared/review-fork-run.md` is deleted: /fix was its last caller.
- `scripts/review/fix_loop_end.py` reads `fix-loop-end.json`, which /fix writes from the loop's result block, and no longer imports `review_core`, so #395 phase 2 can delete review_core without breaking /fix's escape and reply steps. Its test builds that file in place of a review_core run.
- `scripts/CLAUDE.md` owner lines no longer name /fix as the driver's caller (orchestrating session go-ahead, 2026-12-11).

Rule files edited: `claude/.claude/skills/fix/SKILL.md`, `claude/.claude/skills/_shared/review-loop.md`, `claude/.claude/skills/_shared/review-fork-run.md` (deleted), `claude/.claude/skills/audit/review.md` (the smell trigger's pointer moves from `review_core.py` to the loop's Step 2).

`review_driver.py`, `review_core.py`, `code_phase.py` and `code_wait.py` stay on disk for #395 phase 2.

## Evidence

user rule

## Result

No skill or agent runs `review_driver.py` or `code_wait.py review`. No rule-meter run: the rule is a move onto an existing loop the user ruled on.

## Watch

Joins the #395 two-week watch: /fix runs' escapes, asks and cost per kept fix through `finding_value.py`, against the scripted loop's /fix rows. Phase 2 deletes the scripts only after the watch passes.

## Back-out

Revert the commit; the driver and its tests are still on disk.
