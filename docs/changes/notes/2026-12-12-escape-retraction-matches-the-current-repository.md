---
type: "Change"
change_type: "fixed"
title: "Escape retraction matches the current repository in both streams"
description: "A same-path escape with a different stored repo name is not withdrawn."
generated: {"by": "openai-codex/gpt-6.2-sol", "at": "2026-12-12T10:51:32-06:00"}
seq: 9
kind: "fix"
components: ["script/escape-rows"]
evidence: ["reproduction"]
watches: []
test: ""
---

## Change

Include the stored `repo` name in both live-target selection and withdrawn-marker matching.

## Evidence

In a scratch command run with two repositories in each stream at the same branch, file and line, the markers in both streams withdrew only the current repository’s row.

## Result

Rows with a different stored `repo` name are not withdrawn; repositories sharing that name are not distinguished.

## Watch

-

## Back-out

Revert the changed paths together.
