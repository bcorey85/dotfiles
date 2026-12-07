---
type: "Change"
change_type: "changed"
title: "One strict PLAN-IMPACT reader replaces the prose regexes"
description: "One strict PLAN-IMPACT reader; code_wait asks a coder once for a missing block, then stops."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T19:53:15-06:00"}
seq: 32
kind: "fix"
components: ["shared/plan-impact", "script/code-wait", "script/coder-report", "skill/code", "skill/coder-core", "script/review-core", "shared/standing-rulings", "agent/code-reviewer", "shared/reviewer-calibration", "script/handback-store", "shared/plan-format"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_code_wait.py::WaitAgentTest.test_a_coder_report_that_only_says_yes_is_asked_once_then_stops"
---

## Change

`lib/plan_impact.py` reads a PLAN-IMPACT block with fixed keys and refuses any other shape, quoting the fixed form. `code_wait.py agent` reads each coder report with it: records print as `PLAN-IMPACT-RECORDS:`, an unreadable report is sent back to the coder once (`PLAN-IMPACT-REFUSED:`), and a second refusal prints `PLAN-IMPACT-STOP:` and records nothing. The /code and coder-core prompts teach the one form. The refusal's rerun line names `code_wait.py` by its resolved path, and coder-core states the format rule in one short bullet (the `PLAN-IMPACT: none` line lives in the hand-off section only). The reader's marked-line detector skips `code_wait.py`'s own `PLAN-IMPACT-RECORDS:`, `-REFUSED:` and `-STOP:` labels. The /code skill never adopts a record whose `cause` is `toolkit`: the phase ends on a STOP quoting its `found` and `changes`, and no Plan Deviation is written.

A review finding can carry an optional `plan_impact` object, checked by `review_core.py record` through `plan_impact.record_from_fields` (a bad object fails the record loudly), and the findings schema embeds `plan_impact.JSON_SCHEMA`. The standing reword ruling reads the record (`standing_rulings.impact_rewords_criterion` takes records) in place of the finding's prose, and the reviewer-calibration and code-reviewer prompts state the object form and drop the claim that the loop scans a prefix.

The prose readers are deleted: the block reader and the `yes (block not found…)` fallback in `coder_report.py` (`has_plan_impact_block` now asks `plan_impact.read`, False on a refusal), the plan-change, answer, cause and ruling regexes in `plan_sections.py`, their helpers and the dead `decide` scaffolding in `plan_format.py`, and the plan-ruling, ruled-impact and applied-ruling rows and readers in `handback_store.py`. Tests of the deleted regexes go with them. The `coder-plan-impact.txt` packet fixture is re-captured from a real coder report that holds a fixed-form block. Three coder-core plan-impact lines lose words to keep coder-core under its word cap.

## Evidence

census: 6892 coder hand-back reports in the local transcripts, old `coder_report.plan_impact_block` against new `plan_impact.read`. Old block and new records 151; old block and new refuses 40; old fallback and new refuses 73; old None and new records 0; old None and new refuses 472; old None and new `[]` 6156. The first ten old-None refusals are lines that open with `PLAN-IMPACT:` and read `none.`, `none found.` or `none` followed by prose; none is a mid-sentence mention.

## Result

A coder report holding only `PLAN-IMPACT: yes` is asked once for its block; a second such report stops the run.

## Watch

unmeasured: the prompt wording only states the fixed format; no intake metric reads it.

## Back-out

-
