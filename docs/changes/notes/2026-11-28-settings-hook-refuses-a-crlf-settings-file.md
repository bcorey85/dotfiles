---
type: "Change"
change_type: "fixed"
title: "settings_hook refuses a CRLF settings file unchanged"
description: "settings_hook.py reads the settings file as bytes, so a CRLF file fails the exact-form check and is left unchanged."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-28T16:09:32-06:00"}
seq: 4
kind: "fix"
components: ["script/settings-hook"]
evidence: ["review", "tests"]
watches: []
test: "tests/scripts/test_settings_hook.py::SettingsHookTest::test_crlf_file_is_refused_unchanged"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`load_settings` in `claude/.claude/scripts/tools/settings_hook.py` reads the file with `read_bytes().decode("utf-8")` in place of `read_text`.

## Evidence

The branch-wide review found that `read_text` turns CRLF into LF before the exact-form check, so `add` and `remove` accepted a CRLF file and rewrote every line ending. The new test fails before the fix for both verbs and passes after.

## Result

A CRLF settings file exits 1 with its bytes unchanged, as the script's contract says.

## Watch

None: the test is the check.

## Back-out

`git revert` the commit.
