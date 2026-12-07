---
type: "Change"
change_type: "fixed"
title: "Credit a round-capped review whose suite runs on GitHub"
description: "review_driver credits a round-capped review when a green local suite run or GitHub test run covers the tree the suites-on-GitHub setting kept from a local check."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T19:27:47-06:00"}
seq: 32
kind: "fix"
components: ["script/review-driver"]
evidence: ["sighting"]
watches: []
test: "tests/scripts/test_review_driver.py::ReviewDriverFailureClassesTest.test_round_cap_on_a_setting_skipped_check_is_credited_only_once_a_suite_run_covers_the_tree"
---

## Change

- At the round cap, `review_driver.py` credits a tree whose full check the suites-on-GitHub setting skipped once a green `tests/run.sh` suite receipt names the tree, or a successful script-tests run on HEAD verifies it (`ci_run.head_run_reason`). With neither, it refuses and says to push, wait for the run, and rerun with `--resume`.
- A tree no check covers is still never credited.

## Evidence

sighting

## Result

The new test reaches the round cap with a setting-skipped receipt: the driver refuses credit, then records it on `--resume` once a green suite receipt covers the tree.

## Watch

-

## Back-out

Revert the commit.
