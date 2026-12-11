---
type: "Change"
change_type: "fixed"
title: "The collapse check counts lines moved out of a flagged file"
description: "The merge gate collapse check counts lines moved from a flagged file into a new file as the source file growth, and the new file inherits the source fix count."
generated: {"by": "pi/assistant", "at": "2026-12-11T10:15:05-06:00"}
seq: 2
kind: "fix"
components: ["script/concentration"]
evidence: ["code reading: concentration.collapse_findings skipped new paths and files with no net growth, so moving lines out of an over-limit or churned file into a new file passed the check"]
watches: []
test: "tests/scripts/test_concentration.py::ConcentrationGateTest.test_collapse_findings_flag_lines_moved_from_a_flagged_file_into_a_new_file"
queue: "361"
---

## Change

`claude/.claude/scripts/lib/moved_lines.py` gains `moved_pairs`: the (source, destination) line counts for git moved blocks whose stripped text occurs exactly once among deleted moved blocks and once among added moved blocks; a duplicated block text is unattributed. Pairing reads both sides of `git diff --color-moved` (new `color.diff.oldMoved*` settings and `OLD_FILE_HEADER` in `lib/diff_ranges.py`).

`claude/.claude/scripts/code/concentration.py` `collapse_findings` counts those lines, when the destination is a new file, as growth of the source file (effective net growth and line count), and a new file that received lines from a flagged source inherits the largest fix count among those sources and its own. The concentration gate counts are unchanged: a pure split still does not trigger `/refactor simplify`.

## Evidence

code reading: `collapse_findings` skipped every path in `new_paths` and every existing file with no net growth, and `fix_commit_counts` starts a new path at zero, so splitting a flagged file passed the collapse check (agent-evals #361, split from #360; no sighting yet).

## Result

On the lane, `tests/parallel_tests.py test_concentration.py` passes 23 tests (the new test builds an 815-line file with 5 fix commits, moves 150 lines into a new file, and expects findings for both files, the new one with the inherited fix count; the unpatched code path returns no findings for that diff because the source shrinks and the destination is new). `test_diff_ranges.py test_merge_gate_checks.py` passes 42 tests. `tests/lint.sh` passes on the changed Python files.

## Watch

-

## Back-out

-
