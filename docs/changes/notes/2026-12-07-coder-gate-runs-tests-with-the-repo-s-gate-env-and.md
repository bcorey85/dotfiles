---
type: "Change"
change_type: "fixed"
title: "Coder gate runs tests with the repo's gate env and puts back deleted tracked files"
description: "The coder gate, the full check, the criteria dry run and gate_commands.py read the repo's env through one owner, gate_env.repo_check_env, so the personal gate-env file reaches the gate again; a tracked file a gate test run deletes is put back and named."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T19:38:47-06:00"}
seq: 32
kind: "fix"
components: ["script/coder-gate", "script/full-check"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_coder_gate.py::CoderGateEnvironmentTests.test_a_tracked_file_a_gate_command_deletes_is_back_after_the_hand_back"
---

## Change

`gate_env.repo_check_env` gives the environment a repo's check commands run in: the personal gate-env file and the plans' variables, the caller's overrides, then `check_env`. The coder gate (the stored `--env` as overrides), full_check.py, criteria_dry_run.py and gate_commands.py call it. The move of /code onto review_driver had dropped the personal file from the gate and the full check. The coder gate also snapshots the work tree before its commands run; a tracked file clean before and gone after is checked out from the index with literal pathspecs (`worktree_snapshot.restore_deleted`), and the hand-back stamp, the denial or the finish output names it.

## Evidence

agent-evals #215 (4 sightings) and #210 (2 sightings), 2026-12-07.

## Result

Changed test files pass: 384 tests in 6 files, 0 failed; lint clean. The new test fails without the coder_gate change.

## Watch

-

## Back-out

Revert this commit.
