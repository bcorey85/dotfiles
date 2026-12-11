---
type: "Change"
change_type: "fixed"
title: "Fix churn and the collapse check count code files only"
description: "Fix churn, the concentration gate and the merge gate's collapse check leave out Markdown and data/config files."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-09T08:10:15-06:00"}
seq: 1
kind: "fix"
components: ["script/concentration"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_source_paths.py::IsGateCountedTest.test_code_counts_and_prose_and_data_files_do_not"
queue: "360"
---

## Change

`source_paths.is_code_path` leaves out lockfiles, generated files, docs folders, and `.md`, `.json`, `.jsonl`, `.yml`, `.yaml` and `.toml` files; extensionless scripts stay code. `is_gate_counted` is code that is not a test file. `concentration.net_grown_files` skips any file that is not code, so the churn lists and the collapse check read one filter; test helper sinks stay in the collapse check.

## Evidence

census

## Result

`concentration.py churn` in dotfiles and agent-evals lists no .md or .json file.

## Watch

-

## Back-out

-
