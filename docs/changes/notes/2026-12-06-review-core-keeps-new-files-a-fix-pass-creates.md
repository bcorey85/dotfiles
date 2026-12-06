---
type: "Change"
change_type: "fixed"
title: "review_core keeps new files a fix pass creates"
description: "The stray-file gate now matches live keep_needed_files: files the pass created stay; a changed out-of-scope file is kept only when the check needs it, else it stops the loop."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T09:51:03-06:00"}
seq: 12
kind: "fix"
components: ["script/review-core"]
evidence: ["none"]
watches: []
test: "tests/scripts/test_review_core.py::ReviewCoreFailureClassesTest::test_new_file_the_fix_creates_stays"
---

## Change

`guard_outside_writes` reads only modified, deleted and type-changed tracked files, and judges each with the check
command as live does. The old test that expected a new file deleted now asserts it stays.

## Evidence

None: the parity audit found the gate erased files a fix needs.

## Result

Not measured.

## Watch

None.

## Back-out

Restore the untracked-file deletion in `guard_outside_writes`.
