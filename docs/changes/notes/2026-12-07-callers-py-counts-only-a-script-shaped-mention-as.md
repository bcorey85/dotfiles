---
type: "Change"
change_type: "fixed"
title: "callers.py counts only a script-shaped mention as a caller"
description: "The callers check counts a hit only where a line names the script as a script, so a state key or prose word equal to the stem no longer refuses a commit."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T08:38:18-06:00"}
seq: 8
kind: "fix"
components: ["script/callers", "script/pre-commit"]
evidence: ["work incident"]
watches: []
test: "tests/scripts/test_pre_commit_hook.py::PreCommitHookTests.test_deleting_a_script_another_file_still_imports_or_runs_is_refused_naming_each_caller"
---

## Change

`tools/callers.py` matches the stem only in script forms: with .py or .sh, after a `/`, after `import` or `-m`, quoted in `import_module(`, or in `from <stem> import`. A path or name target with no .py or .sh suffix still matches any whole-word stem, since it runs by its bare name.

## Evidence

work incident: deleting `close-branch/scripts/fix_diff.py` left 10 live hits (the `fix_diff` state key, comments and fixtures), so the pre-commit check refused every branch that merged master.

## Result

`callers.py .../fix_diff.py` reports 0 live. `refactor_log_input.py` still reports its 4 real callers, the escape-ratchet.md mention included. `test_pre_commit_hook.py` passes.

## Watch

-

## Back-out

Revert the commit.
