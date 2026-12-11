---
type: "Change"
change_type: "fixed"
title: "A green run on a commit that differs only in notes paths covers a HEAD with no run"
description: "ci_run head_run_reason accepts, when HEAD has no run of the workflow, the newest counted run on a commit of the branch that differs from the work tree only in notes paths."
generated: {"by": "claude-code/claude-fable-5-2", "at": "2026-12-07T11:31:36-06:00"}
seq: 15
kind: "fix"
components: ["script/ci-run", "script/github-run"]
evidence: ["incident"]
watches: []
test: "tests/scripts/test_ci_run.py::HeadRunTest.test_a_newer_failed_run_refuses_a_head_that_differs_only_in_notes_from_its_commit"
queue: "227"
---

## Change

A push that changes none of a workflow's paths starts no run. head_run_reason now lists the branch's runs of the workflow when HEAD has none and takes the newest push or workflow_dispatch run whose commit equals the work tree apart from notes paths. A newer failed run on such a commit still refuses. A skipped run on such a commit is left out, as head_tree_run_state leaves it out. github_run gains `counted_event_runs`.

## Evidence

incident: one lane, a plan-doc commit after a green run left HEAD with no suite run and credit was refused (#227).

## Result

Replay on a scratch repo (a green push run on a commit, then a docs/plan.md commit on top; `head_run_reason(repo, "suite.yml")`): this branch returns the empty reason; master returns `no push/workflow_dispatch suite.yml run on HEAD <sha>`. The match is by notes paths, not by the workflow's `paths` list, which no script reads.

## Watch

-

## Back-out

Revert this commit.
