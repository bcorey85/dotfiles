---
type: "Change"
change_type: "fixed"
title: "Global CLAUDE.md queues bugs through gh_queue.py"
description: "The bug-queue rule in the global CLAUDE.md names gh_queue.py log, not the retired build_queue.py."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T16:09:03-06:00"}
seq: 12
kind: "fix"
components: ["rule/global-claude-md"]
evidence: ["session"]
watches: []
test: ""
---

## Change

The "Bugs and Inefficiencies You Notice" rule runs `gh_queue.py log` in place of `build_queue.py new`.

## Evidence

session

## Result

A session that follows the rule finds a queue tool that exists and files the item.

## Watch

-

## Back-out

Revert the commit.
