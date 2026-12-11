---
type: "Change"
change_type: "changed"
title: "Refactor prep prints a writer-ready run row; the log and handoff verbs and their state files are gone"
description: "refactor_flow.py is a read-only prep CLI: each prep verb prints a run-row command for log-review-finding, simplify-growth replaces the .simplify-stat sidecar, and the log and handoff verbs, the log-input grammar, the dedupe store and handoff_files.py are deleted."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T07:48:20-06:00"}
seq: 3
kind: "fix"
components: ["script/refactor-flow"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_refactor_flow.py::RefactorFlowTest.test_every_prep_run_row_is_accepted_by_the_writer"
queue: "139"
---

## Change

`branch-prep`, `audit-prep` and `simplify-prep` print a `Run row:` command prefix for `log-review-finding` with the measured `diff_loc`, and their `NEXT:` lines name no input path. `simplify-prep` prints a `simplify-growth --merge-base --before-tree` command whose before-state is a git tree object; the new verb ends in the old grown-diff `STOP:`. The `log` and `handoff` verbs, `refactor_log_input.py`, the `~/.claude/state/refactor-flow` dedupe store, the `.git/refactor-flow` input folder, the `.simplify-stat` sidecar and `lib/handoff_files.py` are deleted. The skills move to direct writer calls in a separate change.

## Evidence

judgment: the script had 11 fix commits in 90 days, most in the log grammar, dedupe and sidecar code (agent-evals #139; design in proposals/2026-12-07-refactor-flow-collapse-design.md).

## Result

refactor_flow.py keeps only stateless prep; the writer accepts every printed run row (the named test).

## Watch

-

## Back-out

Revert the commit; the skill-text change that follows it must be reverted with it.
