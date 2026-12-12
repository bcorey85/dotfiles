---
type: "Change"
change_type: "added"
title: "Suggest existing helpers for proposed tool functions"
description: "An opt-in Write/Edit reader lists possible existing helpers for new Python and TypeScript functions. It does not block or register a hook."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-12T15:24:58-06:00"}
seq: 43
kind: "fix"
components: ["script/helper-hints"]
evidence: ["reproduction"]
watches: []
queue: "440"
---

## Change

`claude/.claude/skills/refactor/scripts/helper_hints.py --tools /repo/tools --library /repo/shared` takes a PreToolUse JSON event on stdin via Python 3. It compares the proposed file against disk, ranks public Python definitions (except main) and direct TS/TSX function exports by uncommon words in names, parameters and first documentation lines, and reuses shape_clones body tokens for renamed copies. TypeScript uses the existing tree-sitter CLI and grammars. Output is additionalContext only, at most three matches for the first twelve added functions. No source or cache write in the checkout.

## Evidence

Issue #440: coders missed existing helpers under other names. The existing catalog compares changed function bodies at review time. This reader accepts the proposed tool input instead. It is not in settings: bench #469 compares delivery with no suggestion before any rollout.

## Result

Local replay, not a work impact estimate: parsed 176/176 selected Python library files and 3/3 TypeScript library files. The first pass gave 69 suggestions, 66 on main. After tuning on that same set, 396 non-entry-point Python tool functions gave no suggestions against 1,677 library functions. Renamed age_text without its docstring, a rewritten date-span Edit and a TypeScript arrow matched. TS and TSX found each other, including a named expression bound to a different export. Ambiguous or invalid inputs left the edit unblocked. Five-call local medians: bare Python 9 ms, out-of-scope 49 ms, new Python function 373 ms, small TS library 67 ms. No live hook overhead.

## Watch

#469 must check wrong reuse, missed candidates, latency and when the model actually receives context. Shared words or identical normalized bodies do not establish equivalent behavior. This does not enforce dispatch policy.

## Back-out

Revert the reader and note. No settings or stored state to migrate.
