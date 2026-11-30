---
type: "Change"
change_type: "fixed"
title: "Frontend package folders and caller-skipped receipts"
description: "Every non-notes, non-Python file under a nested package folder counts for the package part only, and a caller-skipped full check counts as checked only for the review loop's hand-back gate."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-27T18:34:19-06:00"}
seq: 7
kind: "fix"
components: ["script/check-discovery", "script/full-check", "script/review-loop"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_check_discovery.py::FrontendInSubfolderTest::test_other_files_of_the_frontend_folder_beside_a_plan_doc_discover_the_frontend_command_only"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`check_discovery.parts_to_run` counts every non-notes, non-Python path under a folder that holds its own `package.json` as the package kind only. That covers locale JSON, `index.html`, lock files, `tsconfig.json` and `.eslintrc`. Before this, those files pulled in the Python part or every part.

A caller-skipped full check now writes `skipped: true` on its receipt row. `valid_receipt`, `receipt_problem` and `verify_common.full_check_state` read it as not checked, with the reason "the caller skipped the full check". Only `loop_transcript.missing_receipt_reason`, the hand-back gate, accepts it.

`code_review_start.py` reads every `--skip-gate` flag and checks each one through `review_loop_prompt_file.skippable_gate_problem`. A bad notes-paths list prints each error once per process. The help text of `--skip-gate` and the `skip-gates:` header say a `--ci-gate` wins over it, and `parts_to_run` tests a package folder through `script_utils.path_is_under`. The `discovered_parts` docstring names when full_check reads no command as not run.

## Evidence

The test above covers the folder rule. `CallerSkippedReceiptTest` in `tests/scripts/test_full_check_receipt.py` covers the skipped receipt. `test_code_review_start.py` covers a repeated flag.

## Result

A frontend diff that changes a lock file or a locale file runs no backend suite. `/verify-branch` no longer reports a skipped check as valid.

## Watch

None: tests pin it.

## Back-out

`git revert` the commit.
