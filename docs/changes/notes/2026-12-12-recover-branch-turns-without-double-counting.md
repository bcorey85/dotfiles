---
type: "Change"
change_type: "fixed"
title: "Recover branch turns without double-counting replays"
description: "Keep the pending byte range until all turn facts append and skip source IDs already written on replay. Do not sweep live sessions."
generated: {"by": "openai-codex/gpt-6.2-sol", "at": "2026-12-12T11:08:19-06:00"}
seq: 14
kind: "fix"
components: ["script/branch-facts"]
evidence: ["census"]
watches: []
test: ""
---

## Change

Keep the pending byte range until all turn facts append and skip source IDs already written on replay. Do not sweep live sessions.

## Evidence

census

## Result

Keep the pending byte range until all turn facts append and skip source IDs already written on replay. Do not sweep live sessions.

## Watch

-

## Back-out

-
