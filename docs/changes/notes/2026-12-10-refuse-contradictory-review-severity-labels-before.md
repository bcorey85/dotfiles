---
type: "Change"
change_type: "fixed"
title: "Refuse contradictory review severity labels before recording a round"
description: "The scripted review loop no longer records invalid rule IDs or contradictory levels."
generated: {"by": "pi/gpt-6.2-astra", "at": "2026-12-10T00:21:24-06:00"}
seq: 2
kind: "fix"
components: ["agent/review-loop"]
evidence: ["reproduction"]
watches: []
test: ""
queue: "363"
---

## Change

Reject malformed or undefined rule IDs, require M, S, and N rules to carry the matching level, and apply the nit limit to advisories with known reviewer attribution. If finding-payload validation rejects a reply, give the reviewer one chance to correct it before refusing to record the round.

## Evidence

A review recorded should-fix findings labelled core:M3 and kept malformed rule IDs as null. Those rows contradict the severity ladder.

## Result

A reply that fails the rule ID, level, routing or nit-limit checks cannot enter a fix pass or be treated as a clean review. This change does not infer class-to-pack rules.

## Watch

-

## Back-out

Revert the scripted review validation change.
