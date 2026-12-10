---
type: "Change"
change_type: "added"
title: "Derive a targeted review check from the changed paths"
description: "The review check can run changed-path tests and lint without writing a full-check receipt."
generated: {"by": "pi/gpt-6.2-astra", "at": "2026-12-10T07:06:52-06:00"}
seq: 4
kind: "user-rule"
components: ["script/full-check"]
evidence: ["reproduction"]
watches: []
asked: "2026-12-08: Run targeted checks during coding and review; reserve the full suite for branch close."
---

## Change

Coding and review rounds use `full_check.py --targeted --base <commit>` to run changed-path lint and tests, plus scoped tests named by the phase. It expands the gate's file placeholders against the same base and does not write a full-check receipt. `/close-branch` alone runs the full check after findings and asks settle. The plan verifier reuses that evidence instead of executing a whole suite a second time.

## Evidence

A local CLI run on the diff containing the three split git-discipline test files ran only those files: 142 tests passed with no full-check receipt. The publication regression exercises the same receipt boundary. A plan-verifier CLI replay reported `DEFERRED_FULL` for a whole `vitest run` and ran the following scoped check.

## Result

A review round can verify a changed tree without giving that check branch-exit credit. The close check still goes through the existing final-tree and CI receipt checks before credit is awarded.

## Watch

Watch full-check receipts during a coding phase, a review fix round, and branch close. Only the final close check should write one.

## Back-out

Revert the targeted runner, its review routing, and the verifier's scoped mode together.
