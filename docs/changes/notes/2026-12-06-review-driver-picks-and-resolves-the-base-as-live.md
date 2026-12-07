---
type: "Change"
change_type: "changed"
title: "review_driver picks and resolves the base as live /review"
description: "With no --base, review_driver reviews against HEAD, or with no change in scope against the last reviewed base, and resolves any base to its merge-free form, through live review_launch; it also takes --notes-file."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T14:54:35-06:00"}
seq: 19
kind: "fix"
components: ["script/review-core"]
evidence: ["none"]
watches: []
test: ""
unmeasured: "a port of live /review's base rules; no intake metric reads which base a review used."
---

## Change

`review_driver.start_base` takes `--base`, else `review_launch.clean_tree_base`, else `HEAD`, and passes it through
`review_launch.resolved_base`. A base that names no commit exits 2 with the launch error. `--notes-file` reads the
caller notes from a file, for a /review handoff block.

## Evidence

None: a port of live /review's base rules, for its empty-argument and `base=` surface.

## Result

Not measured.

## Watch

None.

## Back-out

Restore the `--base` default `HEAD` and drop `start_base`.
