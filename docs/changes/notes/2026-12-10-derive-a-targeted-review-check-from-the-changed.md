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

`full_check.py --targeted --base <commit>` uses the existing phase command derivation for changed paths, expands the gate's file placeholders against the same base, and excludes whole-check commands. It does not write a full-check receipt or take a CI substitution.

## Evidence

A local CLI run on the diff containing the three split git-discipline test files ran only those files. All 142 tests passed and the full-check receipt file was still absent after the run.

## Result

A review round can check a changed tree without giving that check branch-exit credit. The existing full-check path is unchanged. This mode is not wired to the review skills yet.

## Watch

None until the review loop calls this mode.

## Back-out

Remove the targeted mode and the changed-path command derivation together.
