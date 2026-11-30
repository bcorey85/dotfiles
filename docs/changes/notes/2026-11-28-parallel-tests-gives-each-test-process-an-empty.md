---
type: "Change"
change_type: "fixed"
title: "parallel_tests gives each test process an empty stdin"
description: "parallel_tests starts each test process with a null stdin, so a test that reads stdin no longer waits on the runner's open stdin."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-28T17:14:35-06:00"}
seq: 5
kind: "fix"
components: ["script/parallel-tests"]
evidence: ["test"]
watches: []
test: "tests/scripts/test_parallel_tests.py::WorkerStdinTest::test_a_test_that_reads_stdin_ends_although_the_runner_stdin_stays_open"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

parallel_tests starts each test process with a null stdin

## Evidence

test

## Result

A test file that reads stdin to its end now finishes when the runner's own stdin stays open, as the socket of a foreground call that holds a heredoc does; before, the worker waited until the file timeout killed it

## Watch

—

## Back-out

—
