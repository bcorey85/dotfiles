---
type: "Change"
change_type: "changed"
title: "rule-anchors.sh rehash replaces the built-page merge driver"
description: "A merge or rebase conflict on docs/rule-anchors.md hashes is fixed by rule-anchors.sh rehash, so the git merge driver and .gitattributes are gone."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-08T07:24:07-06:00"}
seq: 3
kind: "fix"
components: ["script/rule-anchors"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_rule_anchors.py::RuleAnchorsTest.test_rehash_resolves_a_merge_that_conflicts_only_on_adjacent_row_hashes"
---

## Change

`rule-anchors.sh rehash` merges an unmerged `docs/rule-anchors.md` with every row hash blanked, then rewrites each row's hash from the block its section names. `check` ends a failure with the command to run, and `git_preflight.py` keeps that last line when it cuts the output. `.gitattributes` is deleted. `check` and `rehash` read rows through one parser. `rehash` skips the stage merge once the sidecar holds no conflict markers, and exits 1 naming each row it cannot rehash.

## Evidence

judgment

## Result

A merge that conflicts only on adjacent rows' hashes resolves with `rehash` and `check` passes.

## Watch

-

## Back-out

-
