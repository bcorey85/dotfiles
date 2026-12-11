---
type: "Change"
change_type: "fixed"
title: "The refactor and test-audit skill descriptions parse as YAML"
description: "The refactor and test-audit SKILL.md descriptions are quoted, so their frontmatter parses as YAML."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-09T23:55:17-06:00"}
seq: 9
kind: "fix"
components: ["skill/refactor", "skill/test-audit"]
evidence: ["repro"]
watches: []
test: ""
---

## Change

`claude/.claude/skills/refactor/SKILL.md` and `claude/.claude/skills/test-audit/SKILL.md` wrap `description` in single quotes; test-audit doubles its inner apostrophes.

## Evidence

repro

## Result

`yaml.safe_load` of the old refactor frontmatter fails with "mapping values are not allowed here" on the `: ` inside the description. Both new frontmatters load and keep their names.

## Watch

-

## Back-out

Revert the commit.
