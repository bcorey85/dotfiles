---
type: "Change"
change_type: "changed"
title: "Collapse pass on scripts lib and the review_driver split"
description: "Pure refactor: review_driver.py hands its headless harness call to review/harness_call.py and drops under the 800-line limit; script_utils.py keeps one re-export list. No behavior changes."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T16:28:16-06:00"}
seq: 26
kind: "user-rule"
components: ["script/review-core", "script/script-utils"]
evidence: ["user rule"]
watches: []
test: ""
asked: "2026-12-07: run the script_utils collapse and the review_driver split as one lane"
queue: ["197", "247"]
---

## Change

`review/harness_call.py` now owns the headless harness call (`invoke_harness`, its flag tables, the reply and error readers) and the agent role-file reads (`read_role_file`, `role_body`, `load_role_tools`, `preloaded_skills`). `review_driver.py` imports it and falls from 921 to 795 lines.

`lib/script_utils.py` re-exports `script_core` and `script_state_io` names through one import list, under a per-file F401 ignore in `ruff.toml`, in place of that list plus a 175-line `__all__` that had to be kept in step by hand. The 48 re-exported names no caller reaches through `script_utils` (private helpers, types, constants and public functions that callers import from their owners) are no longer re-exported; their owners still define them. The file falls from 708 to 470 lines.

## Evidence

user rule

## Result

Pure refactor; the proof is the green suite.

## Watch

-

## Back-out

Revert the commit.
