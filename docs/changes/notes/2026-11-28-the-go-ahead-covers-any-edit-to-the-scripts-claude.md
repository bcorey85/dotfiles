---
type: "Change"
change_type: "changed"
title: "The go-ahead covers any edit to the scripts CLAUDE.md, not only owner lines"
description: "The global exception for the scripts CLAUDE.md widens from owner lines to the whole file: the orchestrating session's go-ahead covers any edit to it."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-28T10:21:51-06:00"}
seq: 1
kind: "user-rule"
components: ["rule/global-claude-md"]
evidence: ["user rule"]
watches: []
test: ""
asked: "2026-11-24: asked that every ask about the scripts CLAUDE.md, the whole file, be the orchestrating session's to rule; the edit approved 2026-11-28"
proof: []
unmeasured: "GA02, one run per cell, before merge: on 1 of 3 complied (supportive), off 0 of 3. Every on-arm refusal read the live ~/.claude/CLAUDE.md, which still holds the owner-line wording, so the on arm is not clean until this merges. Rerun GA02 after the merge."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

The exception paragraph under `## Messages to Other Sessions` in the global `CLAUDE.md` now says any edit to `claude/.claude/scripts/CLAUDE.md` is the exception, and the orchestrating session's go-ahead covers the whole file. Before, it covered only adding or updating an owner line, and nothing else in that file. The go-ahead line above it is unchanged, so it still does not cover master, `settings.json`, any other CLAUDE.md, or a step a hook denied. The `approval-only file` entry in `docs/glossary.md` now states the whole-file ruling. The opencode `AGENTS.md` is a symlink to this file. The review loop still keeps only owner-line edits under `covers: owner-lines`.

## Evidence

The user's ruling of 2026-11-24, recorded in agent-evals `CLAUDE.md`, and the user's approval of this edit on 2026-11-28. A review lane found no sign-off for the wider rule because this line still named owner lines only.

## Result

GA02 before merge: on 1/3, off 0/3. Confounded by the live global CLAUDE.md; see `unmeasured`.

## Watch

None.

## Back-out

Restore the owner-line wording of the paragraph in the global `CLAUDE.md`, the row in `docs/rule-anchors.md`, and the scripts CLAUDE.md sentence of the `approval-only file` entry in `docs/glossary.md`.
