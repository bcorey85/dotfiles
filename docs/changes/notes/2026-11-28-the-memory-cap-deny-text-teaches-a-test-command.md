---
type: "Change"
change_type: "fixed"
title: "The memory-cap deny text teaches a test command that keeps the runner's exit code"
description: "The memory-cap deny text showed a test command piped into tail, which exits 0 when the runner fails. Its examples now write to /tmp/check.log with no pipe, and both deny texts tell the reader to read the log in a later call."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-28T20:21:55-06:00"}
seq: 5
kind: "fix"
components: ["script/memory-cap-scope", "script/inline-interpreter-hint"]
evidence: ["tests"]
watches: []
test: "tests/scripts/test_memory_cap_scope.py::DenyTextExamplesTest::test_every_example_exits_with_the_exit_code_of_a_failing_runner; tests/scripts/test_memory_cap_scope.py::DenyTextExamplesTest::test_every_example_command_is_in_the_text_and_none_other_is_taught; tests/scripts/test_memory_cap_scope.py::DenyTextExamplesTest::test_no_example_holds_a_pipe_or_a_later_step; tests/scripts/test_memory_cap_scope.py::DenyTextExamplesTest::test_the_hook_passes_the_named_module_in_the_foreground_and_the_full_suite_in_the_background; tests/scripts/test_memory_cap_scope.py::ExitCodeClauseTest::test_both_deny_texts_hold_the_clause_and_the_background_text_names_no_scope_where_none_runs; tests/scripts/test_memory_cap_scope.py::ExitCodeClauseTest::test_the_clause_says_to_read_the_log_in_a_later_call; tests/scripts/test_quality_check_cap.py::QualityCheckCapTest::test_only_the_full_suite_deny_text_example_may_run_again_unchanged"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`DENY_TEXT` in `claude/.claude/scripts/lib/memory_cap_scope.py` is built from one tuple, `EXAMPLE_COMMANDS`: a named test module and `bash tests/run.sh`, each capped and sending its output to `/tmp/check.log` with `> /tmp/check.log 2>&1`, with no pipe and no later step. The text says that in a main session the full suite needs run_in_background set to true. `EXIT_CODE_CLAUSE`, shared by `DENY_TEXT` and `background_deny_text()`, says to read the log in a later call because a pipe into tail or a later step can hide a failing exit. No deny or allow decision changed.

## Evidence

A new test runs each capped example from the text with stub programs that exit 3 and a stub `systemd-run`, and asserts each exits 3. Another feeds the examples to the hook and gets no output. The file's tests pass and ruff is clean.

## Result

A session that copies an example from the deny text gets the runner's own exit code.

## Watch

None: the tests are the check.

## Back-out

`git revert` the commit.
