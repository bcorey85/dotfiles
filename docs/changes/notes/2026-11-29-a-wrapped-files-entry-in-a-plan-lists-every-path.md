---
type: "Change"
change_type: "fixed"
title: "A wrapped Files entry in a plan lists every path on its wrapped lines"
description: "A File or Files entry that wraps onto lines starting with a backtick now lists every path on those lines, and the entry reader has its own module."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-11-29T00:00:00-06:00"}
seq: 1
kind: "fix"
components: ["script/plan-format"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_plan_file_entries.py::EntryPathsTest::test_a_wrapped_files_line_names_every_path_on_it"
asked: ""
proof: []
unmeasured: "The lone-star fix was not measured on real plans."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

The entry reader did not read the wrapped lines of a File or Files line that names a path, so a path on a wrapped second line was missing from the listed files. A line that starts with a backtick now belongs to the entry when the File line or wrapped line before it ends in a comma. The reader moved from `plan_format` to `plan_file_entries`, which also reads the other backticked words (folders, globs, absolute paths, extensionless files) as scopes, matches listed paths against a tree and reads `(new)` marks. `git_tree_files` reads one commit's files without a checkout, and `plan_base` finds a plan's base commit, the parent of the commit that first added the plan file, or HEAD when the plan is not committed or lies outside the repo.

## Evidence

Plans whose Files entry wraps over two lines were read by the old and the new reader: the new one adds only paths from the wrapped lines and loses none. The lone-star fix was not measured on real plans.

## Result

`file_entry_paths` and `required_structure` live in `plan_file_entries`; `expected_red`, `plan_review_shards` and `refactor_flow` import them from there. Paths on wrapped lines are listed.

A backticked word with no letter or digit, such as a lone `*`, is not a scope, so it no longer turns the ban, marked-new and importer checks off. The ban check names a backslash-escaped operator in its not-run reason.

## Watch

—

## Back-out

Revert the change; the entry reader returns to `plan_format` and does not read wrapped lines.
