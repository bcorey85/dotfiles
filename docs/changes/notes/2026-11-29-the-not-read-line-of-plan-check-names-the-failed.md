---
type: "Change"
change_type: "fixed"
title: "The not-read line of plan check names the failed git read"
description: "plan_check.py check labels a failed git read of the base tree as a git read of the base, no longer always as the base commit."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-29T05:20:39-06:00"}
seq: 5
kind: "fix"
components: ["script/plan-check"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_plan_base.py::NotReadTextTest::test_base_not_read_gives_no_failure_and_one_line"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

When the file list, the word search or a blob of the base tree could not be read, `plan_check.py check` printed that the base commit was not read, also when it was. The line now says `git read of the base`, then the failed command's first error line.

## Evidence

The branch-wide review reproduced it in a temp repo with one blob removed: the line named the very commit it said was not read.

## Result

Three tests pin the new label: the shared line, the ban check after a failed read and the importer check on a root commit. The exit code does not change.

## Watch

—

## Back-out

Revert the change; the line says `base commit` for every failed git read.
