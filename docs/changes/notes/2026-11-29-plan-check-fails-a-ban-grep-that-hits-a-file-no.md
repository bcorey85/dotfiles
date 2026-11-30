---
type: "Change"
change_type: "added"
title: "plan_check fails a ban grep that hits a file no phase lists"
description: "plan_check.py check runs each literal `! rg` item that is not marked N/A or none, in an open, non-closing phase, on a copy of the plan's base tree and fails the plan when a hit lands in a file no phase's File entries name."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-11-29T03:10:43-06:00"}
seq: 2
kind: "fix"
components: ["script/plan-check"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_plan_ban_check.py::BanHitTest::test_a_hit_in_an_unlisted_file_fails_and_names_it"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

A plan could carry a `! rg` ban whose match survives in a file no phase edits, so the ban failed only when the phase ran. The check now runs each literal `! rg ...` Automated Verification item of an open, non-closing phase that is not marked N/A or none on a copy of the base tree (an item tagged Agent-run, CI-verified or human-only runs like any other) and fails the plan, naming the files, when a hit lies in a file no phase lists. An item with an option off an allowlist (a preprocessor, a hostname command, compressed-file search), a shell operator, an expansion or a path outside the tree is printed as not run and never fails. The `rg` option table and word walk moved from the rg path gate to `lib/rg_arguments.py`, which both read.

## Evidence

Tests run the command on real git repos with a real `rg`, and a marker file proves that no program a plan names ran.

## Result

A ban that hits an unlisted file exits 1 with a row that names the command and the files; listing the file in any phase, by path, folder, glob or wrapped line, passes. A tree or copy that cannot be read gives one not-read line and keeps the failures already found; an item `rg` cannot run gives one not-run line and no failure.

## Watch

—

## Back-out

Revert the change; the option table returns to the gate and the plan check reads no tree.
