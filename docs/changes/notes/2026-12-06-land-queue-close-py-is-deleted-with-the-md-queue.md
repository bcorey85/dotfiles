---
type: "Change"
change_type: "removed"
title: "land_queue_close.py is deleted with the MD queue it closed"
description: "land_queue_close.py is deleted: land_lane.py and merge_gate.py no longer try to close agent-evals queue items after a landing, because the MD queue and build_queue.py it called are archived."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T18:53:59-06:00"}
seq: 28
kind: "fix"
components: ["script/land-lane", "script/merge-gate"]
evidence: ["judgment"]
watches: []
test: ""
unmeasured: "dead-code removal; the script returned early on every run since build_queue.py was archived"
---

## Change

Deleted `scripts/lib/land_queue_close.py`, its calls in `scripts/tools/land_lane.py` and `scripts/tools/merge_gate.py`,
and `tests/scripts/test_land_queue_close.py`, plus what only it used: `LandedPass.base_sha`, the `lane` parameter of `merge_gate.finish_landing` and the `plan_format` re-export of `queue_source_lines`. The script closed slugs with `build_queue.py set` and returned at once
when that file was missing, which it has been since agent-evals moved its queue to GitHub Issues.

Nothing live still feeds it. No change note added after the move carries a `queue:` value; the one note edited after
it keeps a pre-move slug that names an archived item, not an issue number. No plan ticket holds a
`Source: ~/agent-evals/queue/` line. A lane closes its issues by hand with `gh_queue.py close <num> --outcome`.

## Evidence

judgment: `~/agent-evals/bin/build_queue.py` is absent, so every call was a no-op.

## Result

`land_lane.py` and `merge_gate.py` tests pass unchanged.

## Watch

None.

## Back-out

Revert the commit.
