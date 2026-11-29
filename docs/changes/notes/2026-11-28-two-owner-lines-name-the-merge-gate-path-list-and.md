---
type: "Change"
change_type: "added"
title: "Two owner lines name the merge gate path list and the path-list reader"
description: "The scripts CLAUDE.md owner list names lib/merge_gate_paths.py as the owner of the merge gate's path list and lib/path_list.py as the owner of the path-list file grammar."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-11-28T00:00:00-06:00"}
seq: 2
kind: "user-rule"
components: ["script/merge-gate"]
evidence: ["judgment"]
watches: []
test: ""
asked: "2026-11-28: asked by the orchestrating session"
proof: []
unmeasured: ""
---

## Change

Two lines in the owner list of the scripts CLAUDE.md: one for the merge gate's path list, the files and names that go to the user, and the list's check command; one for reading a repo-root-relative path-list file.

## Evidence

The orchestrating session approved the two owner lines on 2026-11-28.

## Result

A later script that needs either fact finds its owner in the list.

## Watch

None. No intake number reads an owner line.

## Back-out

Delete the two owner lines.
