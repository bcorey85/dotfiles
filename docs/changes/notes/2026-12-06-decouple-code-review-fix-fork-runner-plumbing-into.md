---
type: "Change"
change_type: "changed"
title: "Decouple code/review/fix fork-runner plumbing into _shared/fork-runner.md"
description: "Extract duplicated run-folder, code_wait.py, reviewer-dispatch, and stop hand-back plumbing out of /code and review-fork-run.md into _shared/fork-runner.md."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-06T14:26:25-06:00"}
seq: 6
kind: "user-rule"
components: ["skill/code", "skill/review", "skill/fix"]
evidence: ["judgment"]
watches: []
asked: "2026-12-06: decouple duplicated runner plumbing out of /code, /review, and /fix skills into a shared runner doc"
unmeasured: "prose consolidation only; no workflow or script behavior changed"
---

## Change

Extracted shared Claude Code fork-runner mechanics (`<run folder>`, `code_wait.py agent`, `code_wait.py review`, `ACTION: dispatch-reviewer`, and stop hand-back rules) into `claude/.claude/skills/_shared/fork-runner.md`, and trimmed the duplicated paragraphs from `skills/code/SKILL.md` and `skills/_shared/review-fork-run.md`.

## Evidence

GitHub Issue #8 (TAO convergent refactor): `/code`, `/review`, and `/fix` duplicated the same Claude Code runner/wait/hand-back plumbing across multiple files.

## Result

Single source of truth for fork-runner mechanics; `/code/SKILL.md` and `review-fork-run.md` carry less duplicated plumbing prose while preserving all workflow rules and `## Resume` meter anchors.

## Watch

-

## Back-out

Revert the branch commit; no script or hook behavior changed.

After the merge with master: fork-runner.md no longer holds a review-loop wait section, because review_core replaced the code_wait.py review loop in /code and /fix.
