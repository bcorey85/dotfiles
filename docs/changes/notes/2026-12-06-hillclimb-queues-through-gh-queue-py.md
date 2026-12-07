---
type: "Change"
change_type: "changed"
title: "hillclimb queues through gh_queue.py"
description: "hillclimb's queue commands name gh_queue.py (GitHub Issues) in place of the archived build_queue.py: new, progress for a sighting, the gated hotfix subcommand, and prior."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T18:53:47-06:00"}
seq: 27
kind: "fix"
components: ["skill/hillclimb"]
evidence: ["judgment"]
watches: []
test: ""
unmeasured: "command and field rewrite for gh_queue.py, no new rule"
---

## Change

`skills/hillclimb/SKILL.md` runs `gh_queue.py` where it ran `build_queue.py`. `new` passes only the flags
`gh_queue.py new` accepts; the session cost, session count and the one-sentence gain go in the body. A sighting is
`gh_queue.py progress <num> "Sighting: <price line>"`. A hotfix is `gh_queue.py hotfix <num> "<reason>"`, whose reason names loses work, wrong record or ships unseen; a cut passes `--work-evidence`.
`--not-dup` and the component id line are gone, since `gh_queue.py new` has no
such flags; a closed match's issue number goes in the body. The report names issue numbers, not queue files.
`gh_queue.py prior` and `hotfix` are named although agent-evals adds them in a separate change that lands first.

## Evidence

judgment: agent-evals archived `build_queue.py` and the MD queue; every old command failed.

## Result

No new rule; the commands and their fields follow gh_queue.py. Not metered.

## Watch

None.

## Back-out

Revert the commit.
