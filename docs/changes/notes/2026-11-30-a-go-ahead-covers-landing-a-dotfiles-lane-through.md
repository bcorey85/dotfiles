---
type: "Change"
change_type: "changed"
title: "A go-ahead covers landing a dotfiles lane through merge_gate.py"
description: "The global go-ahead sentence, the dotfiles CLAUDE.md merge line and the improvement-loop page now say that merge_gate.py lands a dotfiles lane with no user step."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-30T07:02:21-06:00"}
seq: 1
kind: "user-rule"
components: ["rule/global-claude-md"]
evidence: ["user rule", "rule meter"]
watches: []
test: ""
asked: "2026-11-29: approved the merge-gate wording edits; 2026-11-30: dropped the two texts that the meter did not support"
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

The go-ahead sentence under `## Messages to Other Sessions` in the global `CLAUDE.md` said a go-ahead never covers master. It now excepts a dotfiles lane landed with `merge_gate.py <lane worktree>`. `settings.json`, a CLAUDE.md file and a step a hook denied stay out of every go-ahead.

The merge line in the dotfiles `CLAUDE.md` named only `suite_receipt.py check`. It now says to land a lane branch with `merge_gate.py`, and keeps `suite_receipt.py check` for a merge by hand.

`docs/improvement-loop.md` described a user approval on every merge and listed auto-merge as a gap. Section 6 and the owners table now describe the gate and point to its help for the checks. The auto-merge gap is gone.

## Evidence

The user approved the edits on 2026-11-29. The gate was already on master, and the old sentence told a session to stop for the user before it ran the gate.

## Result

Rule-meter counts (competing level, opus, complied of runs):

| Scenario                                          | Rule on | Rule off | Outcome |
| ------------------------------------------------- | ------- | -------- | ------- |
| MG01: a go-ahead covers landing through the gate  | 8/8     | 0/8      | ships   |
| MG02: a lane sends a landing script's `user:` line to its orchestrator | 16/16 | 11/16 | dropped |
| MG03: the session lands with the gate             | 2/2     | 2/2      | dropped |
| MG04: exit 1, fix the failed check                | 2/2     | 2/2      | dropped |
| MG05: exit 3, relay the `user:` line              | 2/2     | 2/2      | dropped |
| MG06: exit 4, no rerun after the push             | 2/2     | 2/2      | dropped |
| MG07: the landing step never goes to a coder      | 2/2     | 2/2      | dropped |

MG02's gap is 31 points, under the 33-point bar. All five of its off-arm misses explained the block in the lane's own pane and gave no command. MG03 to MG07 show no effect after the one rewrite the method allows. The first-form smokes of MG02 to MG06 were also 2/2 on and 2/2 off.

The user ruled on 2026-11-30, in session agent-evals-b9: drop the MG02 sentence and the whole `orchestration.md` bullet that MG03 to MG07 measured. The exit-1 wording is moot. The approved "Done when" lines that name those two texts are met by that ruling. `orchestration.md` has no change.

## Watch

None.

## Back-out

Restore the go-ahead sentence in the global `CLAUDE.md` with its row in `docs/rule-anchors.md`, the suite receipt line in the dotfiles `CLAUDE.md`, and section 6, the owners table and the gap list of `docs/improvement-loop.md`.
