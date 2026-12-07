---
type: "Change"
change_type: "changed"
title: "Mixed-diff lens text names the smaller side once"
description: "On a mixed UI and backend diff each lens names only the smaller set of files, not every UI path."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T16:43:27-06:00"}
seq: 28
kind: "fix"
components: ["skill/review"]
evidence: ["census"]
watches: []
test: ""
queue: "256"
---

## Change

lenses_for_paths names whichever side of a mixed diff is smaller, UI files or the rest, with its lens, and gives every other file the other lens. A tie names the UI files, as before.

## Evidence

census: a work-machine mixed diff repeated about 35 UI paths in each lens string.

## Result

The lens text names at most half the changed files.

## Watch

-

## Back-out

Revert lenses_for_paths to list the UI paths.
