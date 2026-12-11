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

One committed list names the paths a lane branch may land on master with no user step, and one module owns the files and names that always go to the user. The list grammar is shared with the notes-path list. `merge_gate.py` is the gate command. `land_lane.py` takes its test result from the same GitHub run (`TEST_SOURCE = GITHUB_RUN`; `LOCAL_SUITE` restores the local suite and the suite receipt), so it pushes the lane branch before the base branch and stops on a detached-HEAD lane or a lane on the base branch. `git-discipline-gate` rule 12 lets the plain `python3 ~/.claude/scripts/tools/merge_gate.py <lane worktree> [--base B] [--remote R]` of the main checkout through for a non-coder, with only plain `cd <dir>` steps before it and no quote, variable, redirection or pipe in the command. It denies every other form that the reader in `lib/land_lane_calls.py` sees, the gate for a coder, and every `land_lane.py` form (its deny names the gate command, except to a coder). The limit: the reader is land_lane.py's: a run it does not see (such as through a variable, a substitution, env -S, a joined -m, a path built by an expansion, or a program it does not model) is not denied; the committed script still runs AC18's checks, an altered copy or environment need not. The verify-branch check also reads the base the saved review was measured from, and fails unless the remote base holds it, so a lane stacked on unreviewed commits does not land them.

## Evidence

The user ruled on 2026-11-28 that dotfiles lane merges no longer wait on the user when a gate passes; the orchestrating session limited the class to the toolkit scripts, their tests and the change notes.

## Result

The gate command `python3 ~/.claude/scripts/tools/merge_gate.py <lane worktree>` exists. It builds on `land_lane.py`, runs the static checks, and takes its test result from the script-tests run on GitHub for the exact pushed commit (read through `lib/github_run.py`, with `--repo` set to the pushed remote). When no run appears it starts one with `workflow_dispatch`. The verify-branch check fails closed on a review whose measured base is missing or is not held by the remote base. The path rules and the gate's tests pass in their own test files; no landing has been measured.

## Watch

None. No intake number reads a landing.

## Back-out

First back out the [revert feature](2026-12-04-one-command-reverts-the-last-auto-merged-dotfiles.md#back-out) and its tests in `tests/scripts/test_merge_gate_revert.py`. Those tests run the gate and use its shared fixture.

Then delete `tests/scripts/test_merge_gate.py` and `tests/scripts/test_merge_gate_checks.py` and remove both entries from `tests/changed_scope.py`. Delete `tests/scripts/merge_gate_test_support.py` and remove `MERGE_GATE_SCRIPT` from `tests/scripts/toolkit_paths.py`. Remove the `test_merge_gate_revert.py`, `test_merge_gate.py` and `merge_gate_test_support.py` entries from `ruff.toml`.

Delete `tests/scripts/test_github_run.py`, `tests/scripts/test_merge_gate_paths.py`, the GitHub-source cases of `tests/scripts/test_land_lane.py`, the `MERGE_GATE_PATHS_SCRIPT` constant and the `path_list.py` entry of `tests/scripts/toolkit_paths.py`, `.claude/merge-gate-paths`, `claude/.claude/scripts/lib/merge_gate_paths.py`, `claude/.claude/scripts/lib/path_list.py`, `claude/.claude/scripts/tools/merge_gate.py` and `claude/.claude/scripts/lib/github_run.py`, and restore the grammar functions in `notes_paths.py`. Remove `script_utils.agent_evals_dir`, its test in `tests/scripts/test_script_utils.py`, and restore the inline `AGENT_EVALS_DIR` read in `settled_lessons_hook.py`. Remove the hook point that `land_lane.py` gives the gate and its test-source switch, and the `workflow_dispatch` trigger in `.github/workflows/script-tests.yml`. Remove rule 12's allow form and coder deny in `git_discipline_gate.py`, and `gate_steps`, `GateStep`, `plain_gate_words`, `is_trusted_gate_path`, `GATE_SCRIPT_NAME`, `GATE_RELATIVE_PATH`, `PLAIN_CHARACTERS` and the `merge_gate.py` entry of `MODULE_NAMES` in `land_lane_calls.py`, with `MergeGateRuleTest`. Change the `land_lane.py` deny text in `git_discipline_gate.py` so it no longer tells sessions to run `merge_gate.py`, remove its `is_coder` text split and `test_a_coder_is_not_pointed_at_merge_gate`, remove `BranchCredit.merge_base` from `verify_common.py`, and remove the `assertIn("merge_gate.py", reason)` that `LandLaneGateTest` gained. Remove the three `merge_gate.py` entries in `tests/scripts/test_toolkit_self_location.py` (the `merge_gate.py` file entry and the two `git_discipline_gate.py` deny-text entries), which fail once the files are gone.
