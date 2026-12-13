---
type: "Change"
change_type: "added"
title: "Derive a targeted review check from the changed paths"
description: "The review check can run changed-path tests and lint without writing a full-check receipt."
generated: {"by": "pi/gpt-6.2-astra", "at": "2026-12-10T07:06:52-06:00"}
seq: 4
kind: "user-rule"
components: ["script/full-check"]
evidence: ["reproduction"]
proof: ["PR #102: targeted phase-tick and no-test-evidence CLI regressions, scoped criteria CLI replay, and publication-close-check.log (6,460 passed)"]
watches: []
asked: "2026-12-08: Run targeted checks during coding and review; reserve the full suite for branch close."
---

## Change

Coding and review rounds use `full_check.py --targeted --base <commit>` to run changed-path lint and tests, plus scoped tests named by the phase. It expands the gate's file placeholders against the same base and does not write a full-check receipt. `/close-branch` alone runs the full check after findings and asks settle. The plan verifier reuses that evidence instead of executing a whole suite a second time.

- `claude/.claude/skills/_shared/review-loop.md` routes rounds to targeted checks and schedules the close check after fixes.
- `claude/.claude/skills/code/SKILL.md` leaves whole-suite verification to close and completes phases using scoped verification.
- `claude/.claude/skills/close-branch/SKILL.md` enables the final close check.
- `claude/.claude/agents/plan-verifier.md` and `opencode/.config/opencode/agents/plan-verifier.md` reuse close evidence and skip whole-suite commands.


## Evidence

The publication regression runs a test selected from a committed diff and verifies that no full-check receipt appears. A plan-verifier CLI replay reported `DEFERRED_FULL` for the repo's `bash tests/run.sh` command and ran the following scoped check. The targeted CLI returns nonzero when a check times out.

## Result

Each targeted command must pass on its own. A targeted test pass leaves separate tree-bound evidence for stray-file recovery, not branch-exit credit. A lint-only run leaves no test evidence. The close check still goes through the existing final-tree and CI receipt checks before credit is awarded.

## Watch

Watch full-check receipts during a coding phase, a review fix round, and branch close. Only the final close check should write one.

## Back-out

Revert the targeted runner, its review routing, and the verifier's scoped mode together.
