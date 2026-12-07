---
type: "Change"
change_type: "removed"
title: "pre-commit drops the dead toolkit_drift check"
description: "The dotfiles pre-commit hook drops its toolkit_drift.py block, which printed not found on every rule-text commit since agent-evals archived the script."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T18:54:02-06:00"}
seq: 29
kind: "fix"
components: ["script/pre-commit"]
evidence: ["judgment"]
watches: []
test: ""
unmeasured: "dead-code removal; the block checked nothing since toolkit_drift.py was archived"
---

## Change

`.githooks/pre-commit` loses the block from `drift_check=` to its closing `fi`, and the `touched_paths` variable only
it read. The change-file check and the `build_changes.py --check` step stay. The test that pinned
`merge_gate_paths.RULE_PROSE_PATTERN` to the hook's `drift_pattern=` line is deleted with the line it read, and so are the eleven `test_pre_commit_hook.py` tests of the drift block.

`tests/scripts/test_toolkit_self_location.py` now scans `git ls-files` for the claude tree in place of `rglob`, so a
gitignored copy such as `skills/.trash` no longer fails the push. The cache-folder filter is gone, since git ls-files never lists an ignored cache, and the existing test now leaves a cache file untracked.

## Evidence

judgment: `~/agent-evals/bin/toolkit_drift.py` was archived with nothing in its place.

## Result

The hook runs the two remaining checks; the self-location test passes on tracked files only.

## Watch

None.

## Back-out

Revert the commit.
