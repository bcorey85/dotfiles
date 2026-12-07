---
type: "Change"
change_type: "removed"
title: "coder gate drops its dead scoped-run and failing-test-quote chain"
description: "coder_gate.py loses the scoped-run and stale-prose runner whose only caller, the old review loop, was deleted; check_output and script_utils lose the helpers only that runner used."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T19:27:30-06:00"}
seq: 32
kind: "fix"
components: ["script/coder-gate"]
evidence: ["judgment"]
watches: []
test: ""
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

Deleted from coder_gate.py: scoped_run, run_hit_check, scoped_result, unnamed_result_lines, scoped_test_failure, is_stale_prose_check, ScopedRun, HitCheck, the summaries field and collect_summaries argument of run_commands, and their constants. Deleted from check_output.py: failing_test_quote, failing_test_errors and the helpers only they used. Deleted from script_utils.py: write_command_outputs. Deleted from test_run_output.py: command_summaries_text. Their tests and two fixture files with no reader go with them, by the user's ruling. coder_gate.py goes from 985 to 852 lines; 765 lines deleted in all.

## Evidence

Judgment, TAO collapse pass agent-evals #116: 7 of coder_gate's 15 fix-subject commits in 90 days patched this runner, and 576af7ebe deleted its only caller. rg finds no reader of any deleted name under claude/.claude or tests.

## Result

The hook, set, summary, clear, finish and bash-hook paths are unchanged. Full suite: 6547 tests, 0 failed.

## Watch

-

## Back-out

`git revert` the commit.
