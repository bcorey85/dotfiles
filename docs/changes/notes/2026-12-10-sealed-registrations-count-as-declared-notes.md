---
type: "Change"
change_type: "fixed"
title: "Sealed registrations count as declared notes"
description: "A branch that adds only experiment records can push without a code review when its sealed registration is under a committed notes path."
generated: {"by": "pi/gpt-5.3-codex", "at": "2026-12-10T00:53:39-06:00"}
seq: 3
kind: "fix"
components: ["script/notes-paths"]
evidence: ["census"]
watches: []
test: ""
---

## Change

`claude/.claude/scripts/lib/notes_paths.py` treats `.sealed.txt` as a note only at an entry in the repository's committed `.claude/notes-paths`. The path check and the Git exclusion list use the same suffixes. Other `.txt` files and seals outside a declared path still count for review.

## Evidence

census

## Result

On a branch adding a registration, its seal and a finding, `push_branch.py --dry-run` changes from refused to allowed. It still refuses a branch that adds ordinary text in a declared notes directory or a seal outside the declared paths.

## Watch

None.

## Back-out

Revert the commit.
