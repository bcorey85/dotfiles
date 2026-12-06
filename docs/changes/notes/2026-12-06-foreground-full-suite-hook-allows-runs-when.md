---
type: "Change"
change_type: "fixed"
title: "Foreground full-suite hook allows runs when background tasks are disabled"
description: "Skip the foreground full-suite deny when CLAUDE_CODE_DISABLE_BACKGROUND_TASKS is enabled."
generated: {"by": "antigravity/gemini-4", "at": "2026-12-06T14:33:20-06:00"}
seq: 7
kind: "fix"
components: ["script/inline-interpreter-hint"]
evidence: ["transcript-replay"]
watches: []
test: "tests/scripts/test_memory_cap_scope.py::ForegroundFullSuiteTest.test_a_foreground_full_suite_is_allowed_when_background_tasks_are_disabled"
queue: "test-hook-demands-run-in-background-where-the-bash"
---

## Change

`inline_interpreter_hint.runs_in_foreground` now returns `False` when `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS` is set to a truthy value, so sessions whose Bash tool does not expose `run_in_background` are not denied for running a capped full suite in the foreground.

## Evidence

transcript-replay

## Result

Non-interactive sessions with `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1` can run their capped full test suite in the foreground without hitting an impossible `run_in_background` requirement.

## Watch

-

## Back-out

-
