---
type: "Change"
change_type: "fixed"
title: "Spec surface census reuses test paths and Python name handling"
description: "Spec surface checks share the toolkit test-path classifier and Python AST name extraction."
generated: {"by": "pi/gpt-6.2-astra", "at": "2026-12-09T20:24:21-06:00"}
seq: 9
kind: "fix"
components: ["script/spec-surfaces"]
evidence: ["census"]
watches: []
test: ""
queue: "274"
---

## Change

The Python scan excludes tests by the shared definition, still skips migrations and conftest, and uses the same AST name extraction for calls and dotted names. Removed an unused spec field and documented the script owners.

## Evidence

Existing spec surface and single-caller census tests exercise both consumers.

## Result

The census and parity checks no longer use a narrower test-file definition than the toolkit.

## Watch

-

## Back-out

Revert the spec surface cleanup.
