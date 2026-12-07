---
type: "Change"
change_type: "changed"
title: "Decouple code/fix fork-runner plumbing into _shared/fork-runner.md"
description: "Share the run-folder and stop hand-back rules of /code and /fix, and move /code's code_wait.py agent wait, into _shared/fork-runner.md."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-06T14:26:25-06:00"}
seq: 6
kind: "user-rule"
components: ["skill/code", "skill/fix"]
evidence: ["judgment"]
watches: ["fork-runner-extraction-stop-share"]
asked: "2026-12-06: decouple duplicated runner plumbing out of /code and /fix skills into a shared runner doc; user ruled it ships unmeasured, with a watch on code-fork stops and hand-backs"
unmeasured: "plumbing text moved behind a pointer to fork-runner.md; the rule meter scenarios append only SKILL.md, so they cannot grade the pointer. User ruled 2026-12-06 it ships unmeasured."
---

## Change

Extracted shared Claude Code fork-runner mechanics (`<run folder>`, `code_wait.py agent`, and stop hand-back rules) into `claude/.claude/skills/_shared/fork-runner.md`, and trimmed the duplicated paragraphs from `skills/code/SKILL.md` and `skills/_shared/review-fork-run.md`.

## Evidence

GitHub Issue #8 (TAO convergent refactor): `/code` and `/fix` each carried their own run-folder and stop hand-back rules, and the `code_wait.py agent` wait lived only in `/code`.

## Result

Single source of truth for fork-runner mechanics; `/code/SKILL.md` and `review-fork-run.md` carry less duplicated plumbing prose while preserving all workflow rules and `## Resume` meter anchors.

## Watch

-

## Back-out

Revert the branch commit; no script or hook behavior changed.
