---
type: "Change"
change_type: "changed"
title: "start_detached returns a DetachedProcess"
description: "code_wait's DetachedDriver moves into lib/process_group.py as DetachedProcess, and start_detached returns it."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-09T10:33:34-06:00"}
seq: 3
kind: "fix"
components: ["script/code-wait", "script/process-group"]
evidence: ["judgment"]
watches: []
test: ""
queue: "358"
---

## Change

`DetachedProcess` (watcher pid, exit file, `has_ended`) lives in `lib/process_group.py` beside `start_detached` and `detached_returncode`. `start_detached` returns it; `code_wait.start_review` returns that value. No output or argument changes.

## Evidence

judgment

## Result

test_code_wait.py and test_process_group.py pass.

## Watch

-

## Back-out

-
