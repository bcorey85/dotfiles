---
type: "Change"
change_type: "fixed"
title: "Moved lines are not growth in the concentration gate and the simplify growth check"
description: "concentration.py leaves out lines git marks as moved, and simplify-growth stops only when net lines rise, so a move-only split trips neither."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T17:31:03-06:00"}
seq: 30
kind: "fix"
components: ["script/concentration", "script/refactor-flow"]
evidence: ["session"]
watches: []
test: "tests/scripts/test_concentration.py::ConcentrationGateTest.test_a_move_only_split_does_not_trigger"
queue: "258"
---

## Change

New `lib/moved_lines.py` `moved_added_lines` counts, per file, the added lines `git diff --color-moved=blocks --color-moved-ws=allow-indentation-change` marks as moved, reading each file's path through `diff_ranges.NEW_FILE_HEADER`. concentration.py subtracts them from each module's added lines before TRIGGERED. refactor_flow `simplify-growth` stops when the branch's net lines (added minus deleted) rose, names the files whose net lines rose with moved lines left out (or, when that leaves none, the files whose net lines rose), and prints the moved count in both diff lines. `scripts/CLAUDE.md` names `lib/moved_lines.py` as the owner.

## Evidence

session

## Result

Replay of the collapse/scripts-lib range (805474d75...6a3399b2b): concentration went from largest module review 181 added lines, TRIGGERED, to 60, not triggered; simplify-growth from a STOP at 0 to 278 added lines to net +0 to -122 with 122 moved lines, NEXT.

## Watch

-

## Back-out

Revert the commit.
