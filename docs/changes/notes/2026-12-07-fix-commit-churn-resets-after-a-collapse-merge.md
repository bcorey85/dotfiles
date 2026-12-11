---
type: "Change"
change_type: "fixed"
title: "Fix-commit churn resets after a collapse merge"
description: "fix_churn counts only fix commits newer than the file's last collapse merge, so a landed collapse pass clears the Collapse pass line."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T17:30:57-06:00"}
seq: 29
kind: "fix"
components: ["script/concentration"]
evidence: ["session"]
watches: []
test: "tests/scripts/test_concentration.py::ConcentrationGateTest.test_churn_counts_only_fix_commits_after_the_last_collapse_merge"
queue: "259"
---

## Change

`lib/fix_churn.py` `fix_commit_counts` reads each merge in the 90-day window whose subject is `Merge ... into collapse/<name>`, takes the files that branch changed (`git diff --name-only <merge>^2 <merge>`), and counts a file's fix commits only when they are newer than the newest such merge. Every caller (concentration.py, review_loop_plan.py, the churn summary, tao_scoreboard, gh_queue) gets the reset from this one function. The marker is git's own merge subject: every collapse lane of the last 90 days (#115 collapse/plan-format, #116 collapse/coder-gate, #141 collapse/code-loop-batch, #197 and #247 collapse/scripts-lib) works on a `collapse/<name>` branch and merges master into it before landing, while the landed commit subjects share no word.

## Evidence

session

## Result

On master, `concentration.py churn` on script_utils.py and review_driver.py prints no fix commits; the repo-wide list drops from 13 files at 5 or more (script_utils 19) to 2.

## Watch

-

## Back-out

Revert the commit.
