---
type: "Change"
change_type: "changed"
title: "Built change pages are untracked and land_lane lands agent-evals"
description: "The six docs/changes pages are untracked local output, and land_lane picks the lane repo's CI workflow."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T20:51:24-06:00"}
seq: 36
kind: "user-rule"
components: ["script/land-lane", "script/merge-built-page"]
evidence: ["agent-evals #158"]
watches: []
asked: "2026-12-06: stop tracking built pages and use one landing path for both repos"
---

## Change

docs/changes/{index,what-worked,ruled-out,changelog,in-progress,fixes-by-script}.md are gitignored and built locally by
agent-evals bin/build_changes.py; its --check validates notes only. github_run picks script-tests.yml or suite.yml from
the lane, so land_lane lands an agent-evals branch with --main ~/agent-evals.

## Evidence

agent-evals #158: built-page merges stopped lanes on 2026-12-06; bench-base drifted 338 commits from master.

## Result

A merge never touches a built change page. Dotfiles suite 6564 tests, 0 failed; lint clean.

## Watch

-

## Back-out

Revert this branch and re-track the six pages with a build.
