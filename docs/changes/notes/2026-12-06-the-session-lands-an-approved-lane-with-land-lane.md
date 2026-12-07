---
type: "Change"
change_type: "changed"
title: "The session lands an approved lane with land_lane.py itself"
description: "git-discipline-gate Rule 12 no longer denies every land_lane.py call and tells the session to hand the user a ! line; land_lane.py now passes in the same plain, trusted form as merge_gate.py, and never for a coder."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T19:37:50-06:00"}
seq: 32
kind: "user-rule"
components: ["script/git-discipline-gate"]
evidence: ["user rule"]
watches: []
test: ""
asked: "2026-12-06: once the user approves a lane's work, the session lands it; the user is never handed a merge or land line"
proof: []
unmeasured: "Count of land lines handed to the user per landed lane; the work logs carry no per-line count yet."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

- `scripts/gates/git_discipline_gate.py` `check_land_lane`: one loop over merge_gate.py and land_lane.py. Each passes only as the plain `python3 <main checkout's script> <lane worktree>` with plain `cd` steps before it; any other form, and any coder call, is denied as before.
- `scripts/lib/land_lane_calls.py`: `gate_steps`, `plain_gate_words` and `is_trusted_gate_path` take the script name; `LANDING_SCRIPT_NAMES` lists both scripts.
- `docs/improvement-loop.md`: a lane refused for its paths lands by the session's own land_lane.py run once the user approves the work.
- `tests/scripts/test_git_discipline_gate.py`: the land_lane deny cases check the new deny text; the assertions of the old `!`-line text are gone.

## Evidence

User rule, 2026-12-06: the user approved a lane's work, was then handed a land_lane.py `!` line by the gate, and ruled that approving the work approves the merge.

## Result

test_git_discipline_gate and test_merge_gate: 241 of 242 pass. The one failure (a linked-worktree push in DestructiveGitCallsTest, Rule 8 review credit) does not touch Rule 12 and is #99's. Closes #104.

## Watch

The next landed lane: the session runs land_lane.py with no `!` line handed to the user.

## Back-out

Revert this commit; Rule 12 again denies every land_lane.py call.
