---
type: "Change"
change_type: "fixed"
title: "review_driver loads the coder's preloaded skills"
description: "Each harness call appends the agent's preloaded skills from script_utils.preloaded_skills_prompt: a system-prompt append for claude, a prompt prefix for agy."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T09:51:05-06:00"}
seq: 14
kind: "fix"
components: ["script/review-core"]
evidence: ["none"]
watches: []
test: ""
---

## Change

`invoke_harness` takes `system_append`. The coder gets coder-core; the reviewers preload none, as live.

## Evidence

None: a port of live's `--append-system-prompt` launch.

## Result

Not measured.

## Watch

None.

## Back-out

Drop `system_append`.
