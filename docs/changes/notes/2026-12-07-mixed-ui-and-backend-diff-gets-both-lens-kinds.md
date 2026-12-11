---
type: "Change"
change_type: "fixed"
title: "Mixed UI and backend diff gets both lens kinds"
description: "On a mixed UI+backend diff the two round-one code-reviewers are code-reviewer@mixed-state and @mixed-inputs, and each lens names the UI files for the UI lens and sends every other file to the backend lens."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T16:15:09-06:00"}
seq: 26
kind: "fix"
components: ["script/review-core"]
evidence: ["incident"]
watches: []
test: "tests/scripts/test_review_core.py::ReviewCoreFailureClassesTest.test_mixed_ui_and_backend_change_gives_each_file_its_own_kind_lens"
queue: "254"
---

## Change

- `review_loop_plan.lenses_for_paths`: UI-only paths give the UI pair, backend-only the backend pair, a mix gives one combined text per aspect: "On <UI files>: <UI lens>" then "On every other file: <backend lens>".
- `review_loop_plan.lens_kind` makes the ui/backend/mixed call for both, from the files that count toward size and are not docs (all files when none do), so a lockfile or a doc beside UI files keeps the UI pair.
- `review_core`: the role kind is `mixed` when both kinds are present; `next_action` takes the lens text from `lenses_for_paths`, so the static `LENSES` map goes.

## Evidence

Queue item 254: on a work-machine round-one diff of about 44 files, `code_reviewers` picked the UI pair because one file was UI, and new backend helpers went unreviewed by any backend lens.

## Result

Replay of `select_reviewers` plus `next_action` on a mixed summary: UI files get the UI lenses, the rest the backend lenses. UI-only and backend-only summaries give the same roles and lens text as before the change.

## Watch

-

## Back-out

Revert this commit: a mixed diff gets the UI pair again.
