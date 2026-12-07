---
type: "Change"
change_type: "fixed"
title: "A check that covers none of the changed parts defers to CI in a Full suite: CI repo"
description: "full_check gives not run (CI) with a satisfied receipt when the repo says Full suite: CI and its check covers no folder the change touches."
generated: {"by": "claude-code/claude-fable-5-2", "at": "2026-12-07T11:31:35-06:00"}
seq: 13
kind: "fix"
components: ["script/full-check"]
evidence: ["incident"]
watches: []
test: ""
queue: "222"
---

## Change

In a repo whose CLAUDE.md says `Full suite: CI`, a declared check whose steps all stay in folders the diff does not touch now ends `not run (CI)` with a satisfied receipt, as a repo with no check does. The machine-local CLAUDE.local.md entry `Full suite (<repo name>): CI` (lib/local_check.py) now says the same as the repo line and is read first, so no repo needs the line. Without either the result stays `not run (the check covers ...)` and unsatisfied.

## Evidence

incident: one work run, a backend-only fix round under a frontend-only check got no review credit and the push was refused (#222).

## Result

Replay on a scratch repo with a frontend-only check and a backend-only change: the receipt is valid; on master it was not. The credit then follows the CI-deferral rules: green GitHub runs on the tree at the round cap and on a --criteria run.

## Watch

-

## Back-out

Revert this commit.
