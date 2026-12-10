---
type: "Change"
change_type: "fixed"
title: "Quality-check cap allows a lint rerun after Ruff fixes files"
description: "A cached Ruff check no longer blocks a fix followed by the same check."
generated: {"by": "pi/gpt-6.2-astra", "at": "2026-12-09T18:38:01-06:00"}
seq: 6
kind: "fix"
components: ["script/quality-check-cap"]
evidence: ["test run"]
watches: []
test: ""
---

## Change

Treat `ruff check --fix` and `--fix-only` as file-writing steps, not plain lint checks. A diff-only run does not reset the cap.

## Evidence

test run

## Result

Hook replay denied the unchanged check, allowed the fix followed by the check, and denied the diff-only chain. All 116 quality-check cap tests passed.

## Watch

-

## Back-out

Revert the Ruff fixer classification in `quality_check_cap.py`.
