---
type: "Change"
change_type: "fixed"
title: "Describe index exclusions by filename in simplify"
description: "Simplify reports that it skips index filenames regardless of contents and gives the reviewer only the listed files."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-12T21:50:01-06:00"}
seq: 56
kind: "procedure-rule"
components: ["skill/refactor"]
evidence: ["reproduction"]
watches: []
proof: ["refactor_flow.py simplify-prep pi/.pi/agent/extensions/plan-mode listed only utils.ts and explained the name filter. Direct targets plan-mode/index.ts and ProsConsList/index.ts both stopped with one index excluded."]
---

## Change

The simplify report explains the index count on both the dispatch and stop paths. The whole-file prompt names the listed files rather than the whole directory. The shared path check and the dead-export check now describe what each excludes by name.

## Evidence

Reproduction: the plan-mode directory listed only utils.ts but the prompt said to review the whole directory. Its index.ts runs the extension; the ProsConsList index.ts only re-exports.

## Result

Both index files stay excluded. Neither file selection nor the dead-export and forwarding checks changed.

## Watch

-

## Back-out

Revert the report and docstring edits together.
