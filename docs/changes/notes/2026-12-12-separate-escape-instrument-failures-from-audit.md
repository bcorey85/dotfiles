---
type: "Change"
change_type: "fixed"
title: "Separate escape instrument failures from audit recall"
description: "Use only live rows with no failed facts for escape counts and recall. Report instrument failures separately and attribute legacy misses only through gate_missed."
generated: {"by": "openai-codex/gpt-6.2-sol", "at": "2026-12-12T11:33:46-06:00"}
seq: 32
kind: "procedure-rule"
components: ["skill/audit"]
evidence: ["reproduction"]
watches: []
proof: ["A local jq fixture run counted one attributed miss and one instrument failure and excluded a withdrawn row; no audit skill was dispatched."]
---

## Change

Use only live rows with no failed facts for escape counts and recall. Report instrument failures separately and attribute legacy misses only through gate_missed.

## Evidence

A local jq fixture run counted one attributed miss and one instrument failure and excluded a withdrawn row; no audit skill was dispatched.

## Result

Use only live rows with no failed facts for escape counts and recall. Report instrument failures separately and attribute legacy misses only through gate_missed.

## Watch

-

## Back-out

-
