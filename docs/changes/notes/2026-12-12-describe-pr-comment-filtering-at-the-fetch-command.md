---
type: "Change"
change_type: "fixed"
title: "Describe PR comment filtering at the fetch command boundary"
description: "Describe inline reply filtering and dedupe separately from the nonempty top-level review filter."
generated: {"by": "openai-codex/gpt-6.2-sol", "at": "2026-12-12T11:33:45-06:00"}
seq: 31
kind: "procedure-rule"
components: ["skill/pr-comments"]
evidence: ["reproduction"]
watches: []
proof: ["A local fetch-pr-comments command run with a controlled gh fixture kept the latest inline entry, dropped its reply, and filtered an empty top-level review."]
---

## Change

Describe inline reply filtering and dedupe separately from the nonempty top-level review filter.

## Evidence

A local fetch-pr-comments command run with a controlled gh fixture kept the latest inline entry, dropped its reply, and filtered an empty top-level review.

## Result

Describe inline reply filtering and dedupe separately from the nonempty top-level review filter.

## Watch

-

## Back-out

-
