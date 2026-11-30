---
type: "Change"
change_type: "fixed"
title: "A coder's discard of uncommitted edits is denied"
description: "The git discipline gate now denies a coder's restore or checkout of paths that hold uncommitted edits, and tells the coder to undo its own edit with Edit."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-29T23:50:00-06:00"}
seq: 13
kind: "fix"
components: ["agent/coder", "script/git-discipline-gate"]
evidence: ["test"]
watches: []
test: "tests/scripts/test_git_discipline_gate.py::CoderDiscardTest::test_a_discard_of_a_dirty_file_is_denied"
---

## Change

The gate denies a coder's `git restore` or `git checkout` of paths whose tracked files hold uncommitted edits, read with `git ls-files -m` before the command runs. A file deleted from the work tree passes. A call the gate cannot read is denied with its cause: another work tree, an unplaced folder, or a failed or timed-out read. The unplaced-folder and failed-read texts name the rerun form, `git -C <dir> ...`; the failed-read text says to run it once the folder exists. Left out and passed: a path word with an escape, a joined redirection or an expansion other than a glob. The index deny text no longer tells a coder to discard with `git restore` or `git checkout --`; both texts end with one way-out sentence: reverse the edit with Edit, or report the file to the caller. The main session and other agents are unaffected.

## Evidence

CoderDiscardTest covers a dirty file, a clean one, a deleted one, a clean path before a dirty one, another work tree, an unplaced folder, a quoted path, a redirection after the path, a failed read, and the main session and other agents.

## Result

A coder that backed out its own edit with `git restore <paths>` or `git checkout -- <paths>` also dropped the uncommitted work an earlier call had written there; the lane rebuilt it from the loop's saved diff. The gate now denies that call and names the file.

## Watch

-

## Back-out

check_coder_index holds two rules, the index check and the loop over check_coder_discard. To back out this change, delete the loop, check_coder_discard, edited_files, discarded_paths and the discard constants (CODER_DISCARD_DENIED, LS_FILES_TIMEOUT_SECONDS, CODER_WAY_OUT) and the creates_or_detaches and pathspecs_of imports, and put the old discard sentence back in CODER_INDEX_DENIED in place of CODER_WAY_OUT. To back out only the index rule, keep the discard loop and make discarded_paths skip a restore whose options restore_stages matches and restore_restores_worktree does not, or a coder's `restore --staged` of an edited file is denied as a discard.
