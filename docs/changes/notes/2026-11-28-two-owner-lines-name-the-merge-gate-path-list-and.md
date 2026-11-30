---
type: "Change"
change_type: "added"
title: "Owner lines name the merge gate, its path list and the GitHub run reader"
description: "The scripts CLAUDE.md owner list names the owners of the merge gate's path list, the path-list grammar, the gate command and the GitHub run reader, and says how land_lane.py now gets its test result."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-11-28T00:00:00-06:00"}
seq: 2
kind: "user-rule"
components: ["script/merge-gate"]
evidence: ["judgment"]
watches: []
test: ""
asked: "2026-11-28: asked by the orchestrating session"
proof: []
unmeasured: ""
---

## Change

Three edits in the owner list of the scripts CLAUDE.md. A new bullet names `lib/merge_gate_paths.py` as the owner of the merge gate's path list, the files and names that go to the user and the list's check command, and `lib/path_list.py` as the owner of reading a repo-root-relative path-list file (`lib/notes_paths.py` aliases it). A new bullet names `tools/merge_gate.py` as the owner of landing a lane branch with no user step, and `lib/github_run.py` as the owner of the wait for a green script-tests run on an exact commit and of the lane-branch push that precedes it. The land_lane bullet now says the test result is a green script-tests GitHub run on the exact commit (`TEST_SOURCE` switches to the local suite), and names `runs_script` in place of `runs_land_lane`.

## Evidence

The orchestrating session approved the owner-line edits on 2026-11-28, and the `runs_land_lane` to `runs_script` edit on 2026-11-29 (agent-evals-b9, decision 40).

## Result

A later script that needs either fact finds its owner in the list.

## Watch

None. No intake number reads an owner line.

## Back-out

Delete the `lib/merge_gate_paths.py` and `lib/path_list.py` owner line and the `tools/merge_gate.py` and `lib/github_run.py` owner line, and restore the land_lane owner line to its earlier text (the suite runs unless a green suite receipt covers the tree; `runs_land_lane`).
