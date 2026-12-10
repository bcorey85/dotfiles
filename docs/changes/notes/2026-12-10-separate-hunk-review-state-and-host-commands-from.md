---
type: "Change"
change_type: "changed"
title: "Separate hunk review state and host commands from the extension"
description: "The hunk review extension delegates saved marks, mirrored notes, and host commands to small modules without changing its commands or saved files."
generated: {"by": "process:pi", "at": "2026-12-10T07:53:08-06:00"}
seq: 4
kind: "fix"
components: ["script/hunk-review-pane"]
evidence: ["census"]
watches: []
test: ""
queue: "371"
---

## Change

`claude-review.ts` keeps review presentation and keybindings. `review-state.ts` owns the state cache, JSON marks, and JSONL note mirror. `review-host.ts` owns session reload, PID reporting, and handoff to the wrapper.

## Evidence

census

## Result

The extension entry point went from 1,017 to 772 lines. All 27 hunk review pane tests passed, including the separate branch and working-tree marks check. The existing state paths and command names are unchanged.

## Watch

-

## Back-out

Revert the commit.
