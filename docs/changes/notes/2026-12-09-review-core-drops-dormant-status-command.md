---
type: "Change"
change_type: "removed"
title: "review_core drops the dormant status command and CLEAN constant; coder_prompt drops gate_env"
description: "The review_core status subcommand, the CLEAN constant and review_loop_plan.coder_prompt's unused gate_env parameter are gone; next_action reads done_reason."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-09T07:13:26-06:00"}
seq: 3
kind: "fix"
components: ["script/review-core", "script/review-loop-plan"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_review_core.py::ReviewCoreFailureClassesTest.test_resume_preserves_round_notes_and_unanswered_ask"
---

## Change

`review_core.py` drops `CLEAN`, `command_status` and the `status` subcommand; `next_action` reads `done_reason`. `review_loop_plan.coder_prompt` drops the unused `gate_env` parameter. Tests that called `status` read the state JSON instead, with no assert dropped. The credit owners line in `scripts/CLAUDE.md` lists `last_reviewed_commit`.

## Evidence

judgment

## Result

The cuts remove code no caller used. The named test reads the saved round, findings and notes from the state file.

## Watch

None set.

## Back-out

Revert this commit.
