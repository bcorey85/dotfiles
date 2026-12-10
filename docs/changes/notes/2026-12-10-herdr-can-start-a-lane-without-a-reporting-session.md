---
type: "Change"
change_type: "fixed"
title: "Herdr can start a lane without a reporting session"
description: "A standalone Herdr lane started with a brief no longer depends on its launching session staying live."
generated: {"by": "pi/gpt-6.2-sol", "at": "2026-12-10T07:51:33-06:00"}
seq: 4
kind: "fix"
components: ["script/herdr-worktree"]
evidence: ["census"]
watches: []
test: ""
---

## Change

`herdr-worktree --standalone --prompt-file <brief> <branch>` opens a headless lane without a report-to session or an orchestrator ID. When the launcher has a session name, ordinary lanes report to it and both modes claim the branch in its name.

## Evidence

census

## Result

The launcher ran with an identified caller and a standalone brief; `lanes.py get` returned that brief and an empty reporting field, with no orchestrator ID.

## Watch

None.

## Back-out

Revert the commit.
