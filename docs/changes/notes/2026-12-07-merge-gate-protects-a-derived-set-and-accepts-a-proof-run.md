---
type: "Change"
change_type: "changed"
title: "The merge gate protects a derived set of paths and accepts a proof run for a procedure rule"
description: "The gate sends to the user only the landing scripts, the PreToolUse hooks that settings.json registers, and the files the git hooks and CI workflows name; every other path lands. A rule edit whose change note names a procedure rule's proof run passes the rule-meter check."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-07T22:00:00-06:00"}
seq: 34
kind: "fix"
components: ["script/merge-gate"]
evidence: ["tests", "user rule"]
watches: []
test: "tests/scripts/test_merge_gate.py::MergeGateTest::test_each_excluded_file_goes_to_the_user"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

- `claude/.claude/scripts/lib/merge_gate_paths.py`: the protected set is read at the base revision. It holds the landing scripts, every script a `PreToolUse` command of `claude/.claude/settings.json` runs, and the `.githooks/` and `.github/workflows/` files with the tracked files their text names. The `.claude/merge-gate-paths` list, `STATIC_EXCLUDED_FILES`, `EXCLUDED_NAMES`, the import walk and the `check` command are gone, and so is the `paths` check of `merge_gate.py`: a path nobody protects lands. An edit of the scripts `CLAUDE.md` beyond owner lines still goes to the user.
- `claude/.claude/scripts/tools/merge_gate.py`: the `excluded` check reads the protected set from the base revision; a settings file it cannot read goes to the user. The `rule-meter` check passes a rule edit whose change note has a `proof` list naming a run, unless the note's kind is structured or open.
- `.claude/merge-gate-paths` is deleted.

## Evidence

`test_merge_gate.py` covers a landing script, a registered hook, a git hook and a scripts `CLAUDE.md` prose edit going to the user, a missing settings file at the base going to the user, a procedure proof run passing the rule-meter check, and a skill edit landing once its note carries counts.

## Result

`test_merge_gate.py` passes (59 tests) and `bash tests/lint.sh` is clean on the changed files. Replayed over the last 20 first-parent merges on master, 6 decisions change: 4 from a stale list or a closure-only file, and 2 for a `settings.json` edit that now lands.

## Watch

—

## Back-out

Revert this commit on dotfiles `master`.
