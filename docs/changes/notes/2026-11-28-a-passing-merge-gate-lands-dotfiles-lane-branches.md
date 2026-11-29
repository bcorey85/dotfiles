---
type: "Change"
change_type: "added"
title: "A passing merge gate lands dotfiles lane branches on master"
description: "A lane branch that changes only toolkit scripts, their tests and change notes lands on master once one gate command passes every check."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-28T11:19:17-06:00"}
seq: 1
kind: "user-rule"
components: ["script/merge-gate"]
evidence: ["judgment"]
watches: []
test: ""
asked: "2026-11-28: asked by the user"
proof: []
unmeasured: ""
---

## Change

One committed list names the paths a lane branch may land on master with no user step, and one module owns the files and names that always go to the user. The list grammar is shared with the notes-path list. `merge_gate.py` is the gate command. `land_lane.py` takes its test result from the same GitHub run (`TEST_SOURCE = GITHUB_RUN`; `LOCAL_SUITE` restores the local suite and the suite receipt), so it pushes the lane branch before the base branch and stops on a detached-HEAD lane or a lane on the base branch.

## Evidence

The user ruled on 2026-11-28 that dotfiles lane merges no longer wait on the user when a gate passes; the orchestrating session limited the class to the toolkit scripts, their tests and the change notes.

## Result

The gate command `python3 ~/.claude/scripts/tools/merge_gate.py <lane worktree>` exists. It builds on `land_lane.py`, runs the static checks, and takes its test result from the script-tests run on GitHub for the exact pushed commit (read through `lib/github_run.py`, with `--repo` set to the pushed remote). When no run appears it starts one with `workflow_dispatch`. The path rules and the gate's tests pass in their own test files; no landing has been measured.

## Watch

None. No intake number reads a landing.

## Back-out

Delete `.claude/merge-gate-paths`, `claude/.claude/scripts/lib/merge_gate_paths.py`, `claude/.claude/scripts/lib/path_list.py`, `claude/.claude/scripts/tools/merge_gate.py` and `claude/.claude/scripts/lib/github_run.py`, and restore the grammar functions in `notes_paths.py`. Remove the hook point that `land_lane.py` gives the gate and its test-source switch, and the `workflow_dispatch` trigger in `.github/workflows/script-tests.yml`. Remove the `test_merge_gate.py` entry in `tests/changed_scope.py` and the `merge_gate.py` entry in `tests/scripts/test_toolkit_self_location.py`, which fail once the files are gone.
