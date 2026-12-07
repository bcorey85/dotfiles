---
type: "Change"
change_type: "fixed"
title: "land_lane rebuilds the docs/changes pages after merging the base"
description: "land_lane.py rebuilds the docs/changes pages with build_changes.py after it merges the base into a lane, commits them when they changed, and settles a merge conflict that lies only in those pages, so a stale or conflicted page no longer stops a landing."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T20:00:41-06:00"}
seq: 34
kind: "fix"
components: ["script/land-lane", "script/merge-gate"]
evidence: ["census"]
watches: []
test: ""
unmeasured: "checked by a scratch merge of two branches that each add a change note: a plain merge conflicts in changelog.md, the land_lane merge ends with no conflict markers and build_changes.py --check passes"
---

## Change

After merging the base into the lane, `land_lane.py` runs `build_changes.py --root docs/changes` when the lane has docs/changes and agent-evals has the builder, stages the pages and commits them when they changed. A conflict only in pages directly under docs/changes is settled by the same rebuild; any other conflict still aborts the merge. A failed build undoes the merge and stops.

## Evidence

census

## Result

A stale index.md no longer fails the lane push, and a conflict in changelog.md or index.md no longer aborts the landing.

## Watch

-

## Back-out

Revert the commit.
