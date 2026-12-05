---
type: "Change"
change_type: "fixed"
title: "piped_stdin_text returns empty when an open stdin pipe has no data"
description: "script_utils.piped_stdin_text checks readability with select before reading stdin so review_fix.py packet returns immediately when stdin is an open, empty pipe or socket."
generated: {"by": "antigravity/gemini-4", "at": "2026-12-04T20:11:47-06:00"}
seq: 13
kind: "fix"
components: ["script/review-fix", "script/script-utils"]
evidence: ["tests"]
watches: []
test: "tests/scripts/test_review_fix_script.py::ReviewFixScriptTest::test_open_empty_stdin_pipe_returns_within_five_seconds_and_reads_saved_handback"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`lib/script_utils.py` `piped_stdin_text()` now checks `select.select([descriptor], [], [], STDIN_READY_TIMEOUT_SECONDS)` (`0.1` s) before calling `sys.stdin.read()`. When stdin is an open pipe or socket with no bytes ready (such as in a background or harness shell), it returns `""` instead of blocking forever, letting `review_fix.py packet` (via `saved_handback.read_message()`) fall through to the saved hand-back. Regular files, `/dev/null`, closed pipes, in-process streams without a `fileno()`, and piped input still read as before.

## Evidence

Unit test `test_open_empty_stdin_pipe_returns_within_five_seconds_and_reads_saved_handback` in `tests/scripts/test_review_fix_script.py` timed out after 5 s before the fix and passes in 0.47 s after it, verifying both an open empty pipe reading the saved hand-back and a piped packet on stdin.

## Result

The new test passes in 0.47 s, `tests/lint.sh` and `tests/duplicate_code.py` pass, and the full script test suite (`bash tests/run.sh`) passes.

## Watch

Next `/code` or `/review` run in a background or harness shell: `review_fix.py packet` returns immediately without needing `</dev/null`.

## Back-out

Revert the `select.select` guard in `claude/.claude/scripts/lib/script_utils.py` and the test in `tests/scripts/test_review_fix_script.py`.
