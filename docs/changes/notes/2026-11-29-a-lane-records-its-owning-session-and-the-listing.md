---
type: "Change"
change_type: "fixed"
title: "A lane records its owning session and the listing follows it"
description: "The lane file stores the session id of the session that started the lane, herdr-lane-resume --reown rewrites it, and lane_status --git prints the owner's live name or orchestrator gone."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-29T08:51:47-06:00"}
seq: 6
kind: "fix"
components: ["script/herdr-worktree", "script/herdr-lane-resume", "script/lane-status", "script/lanes"]
evidence: ["test"]
watches: []
test: "tests/scripts/test_herdr_worktree_lane_start.py::HerdrWorktreeLaneStartTest::test_a_lane_started_by_a_and_reowned_to_b_lists_b_as_its_live_owner"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

A lane entry holds `orchestrator`, the session id of the session that started it. `herdr-worktree` writes it from the sender's session id. `herdr-lane-resume --reown <lane> <session>` rewrites it and `reports_to`, messages no session and makes no herdr call. `lane_status.py --git` prints `owner <live name> (live)` or `orchestrator gone (<id>)` for a lane that records an id, and `reports_to <name>` for a lane that does not.

## Evidence

`test_a_lane_started_by_a_and_reowned_to_b_lists_b_as_its_live_owner` starts a lane as one session, reowns it to another and reads the second back from the listing. `test_the_printed_owner_follows_the_session_id_through_a_rename` renames the owner's session and shows the printed name follows the id.

## Result

After a takeover with `--reown`, the listing names the new owner, and a renamed owner prints under its new name.

## Watch

Lane files written before this change hold no `orchestrator` and keep printing `reports_to`.

## Back-out

Revert the change. Lane files that hold an `orchestrator` field then fail the lane grammar and need the field removed.
