---
type: "Change"
change_type: "fixed"
title: "The run folder name has one owner and the hand-back gate reads --base="
description: "fork_review reads a targeted check's --base=<sha> form; the code-phase folder name lives in code_run_names; code the branch orphaned is gone."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-12T21:35:45-06:00"}
seq: 61
kind: "fix"
components: ["script/fork-review", "script/fork-write-scope", "script/code-wait", "script/shell-command", "script/shell-expansion", "script/quality-check-cap"]
evidence: ["review"]
watches: []
test: ""
---

## Change

- `lib/fork_review.py` `option_value` reads `--base <sha>` and `--base=<sha>`, so a targeted check written either way sets the phase base.
- `RUN_FOLDER_NAME` lives in `lib/code_run_names.py`; `lib/fork_review.py`, `gates/fork_write_scope.py` and `code/code_wait.py` import it.
- Removed the unread `Segment.after_coder_ids`, and `shell_command.launched_arguments` and `shell_expansion.redirect_target_words` with their tests: this branch removed their only caller.
- `tests/scripts/test_quality_check_cap.py` pins the internal-error block exactly again.

## Evidence

The /close-branch smell and test-intent reviewers.

## Result

Lint passes; the touched scripts' tests pass.

## Watch

-

## Back-out

Revert the change.
