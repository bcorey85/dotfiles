---
type: "Change"
change_type: "fixed"
title: "Wrap the callers exclusion tuple to pass lint"
description: "The callers exclusion tuple fits the Ruff line length limit without changing its contents."
generated: {"by": "pi/gpt-6.2-sol", "at": "2026-12-13T11:14:36-06:00"}
seq: 7
origin: "session-report"
kind: "fix"
components: ["script/callers"]
evidence: ["CI failure", "AST comparison", "focused tests"]
watches: []
test: ""
queue: "560"
---

## Change

Wrap the `EXCLUDE_GLOBS` tuple in `claude/.claude/scripts/tools/callers.py`. Keep all 13 patterns and their order.

## Evidence

[Integration CI](https://github.com/bcorey85/dotfiles/actions/runs/49138661589) reported Ruff E501 after the base update. The entire script AST is identical before and after the wrap.

## Result

Scoped lint and all 11 existing pre-commit hook tests pass. No caller behavior or tests changed.

## Watch

None: formatting only.

## Back-out

Revert the formatting commit; the upstream overlength line will fail lint again.
