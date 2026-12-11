---
type: "Change"
change_type: "changed"
title: "Reviewer flags one-function module folders; code stops carry decision context; rejected findings join plan constraints"
description: "code-reviewer flags a new utils, hooks or api folder that holds one exported function; /code stop decisions carry their context; a resume that rejects a finding's change records the ruling in the plan's constraints."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T00:00:00-06:00"}
seq: 9
kind: "user-rule"
components: ["agent/code-reviewer", "skill/code"]
evidence: ["user rule"]
watches: []
test: ""
asked: "2026-12-07: the user edited code-reviewer Step 3 and the code skill's Files and stops and Resume rules directly (commit 8446afcfe)"
proof: []
unmeasured: "No rule-meter run: the user wrote all three rules in commit 8446afcfe. They are: code-reviewer Step 3 item 7, where a repo whose conventions treat a module as a concept gets a fix for each new utils, hooks or api folder holding one exported function; code Files and stops, where each decision a stop puts to the user states current behavior, the wanted change and why, the effect, and a reasoned recommendation, and a choice without that context is ruled by the plan; code Resume, where feedback rejecting a finding's change adds a plan constraint line with the ruling, who and the date."
---

## Change

code-reviewer Step 3 adds item 7, one-function module folders; the unasked-files item is now 8. The code skill's Files and stops rule asks each stop decision to carry its context. Its Resume rule has a coder write a rejected finding's ruling into the plan's constraints.

## Evidence

user rule: the user's own edit, commit 8446afcfe.

## Result

The rule-anchors rows for code-reviewer Step 3 and code Instructions match the edited blocks.

## Watch

-

## Back-out

Revert 8446afcfe and this change file.
