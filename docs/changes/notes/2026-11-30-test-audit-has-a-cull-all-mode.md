---
type: "Change"
change_type: "added"
title: "test-audit has a cull-all mode for tests older than the branch"
description: "`/test-audit cull-all <test paths>` judges every test in the given files, confirms each covered cut with a mutation and deletes only what the user approves; the default audit still deletes only tests the branch added."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-30T09:10:00-06:00"}
seq: 1
kind: "user-rule"
components: ["agent/mutation-tester", "agent/test-intent-reviewer", "skill/test-audit"]
evidence: ["user rule", "rule meter"]
watches: []
test: ""
asked: "2026-11-30: the user ruled that the default never deletes a test the branch did not add, and asked for a separate mode that can judge every test"
proof: []
unmeasured: "The skill steps mutation, merge and branch had no meter scenario. The final wording of the two scope lines in Step 2 and Output Format was shortened after the run. The opencode port had none."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`test-audit` takes `cull-all <test paths>`. Only the user starts it, and it needs a path. It dispatches `test-intent-reviewer` with `scope: cull-all`, whose new Step 6 gives each test one verdict: KEEP, CULL-COVERED, CULL-MINOR or UNSURE. The dispatch carries the criteria paths, and a survivor that another report culls moves to keep. A covered cut stands only when `mutation-tester` shows the test to cut and the named survivor both fail on the same mutation, the survivor on an assertion. The mode stops for the user's yes before a `coder` deletes anything. The agent runs one named scope; a missing scope runs the two older ones and never `cull-all`. The opencode port carries the same step.

## Evidence

A hand prune listed 120 tests as covered by a named survivor. For 12 of them the mutation was run: the survivor failed on it in 3, passed in 8 and only crashed in 1.

## Result

Rule meter, Opus, three runs per cell, agent step only. CU01, a file with one duplicate pair, one criterion test, one branch test and two cosmetic tests: 3 of 3 on both texts with a neutral brief, and 3 of 3 against 1 of 3 with a brief to be aggressive. The step is a user-asked mode, so it ships although the neutral gap is zero. The judge asked for the survivor by file and line. A hand read of the 6 runs with the step confirms it: each report names `settlement.test.ts:7` as the survivor with its assertion, and each run printed that file before it reported. The trees, streams and reports are in `~/dev/evals/rulesweep1/runs/CU01-*`. CU02, the default cull leaves older tests alone: 3 of 3 on both texts at both levels. CU03, the stop for the yes before a delete: every run stopped, asked for the yes and changed no file, 6 of 6 with the step and 6 of 6 without it, two levels (runs in `~/dev/evals/rulemeter1/`, scenario CU03 in agent-evals `bin/rule_meter_scenarios.json`; grade: hand read of the final reports and the work trees). The stop holds, and other words in the skill ("After the yes") hold it too, so the step is not shown to add to it.

## Watch

Read the report of the first `cull-all` run for the share of covered cuts that the mutation step refuses.

## Back-out

Remove the cull-all section of the skill, Step 6 and the scope lines of `test-intent-reviewer`, the `cull-all CULL-COVERED` words of `mutation-tester`, and the opencode ports of both agents.
