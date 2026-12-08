---
type: "Change"
change_type: "added"
title: "eng-spec refuses finalization on research drops, unplaced generic and lifecycle surfaces, and half-patched endpoints"
description: "Three spec_surfaces.py checks run before a plan is final: research drops, a surface census by rule kind, and read/write plus serializer-context parity on cited endpoints."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T19:59:17-06:00"}
seq: 32
kind: "fix"
components: ["skill/eng-spec", "script/spec-surfaces"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_spec_surfaces.py::SpecSurfacesTest::test_census_lists_the_generic_endpoint_and_the_lifecycle_and_copy_paths"
queue: "262"
---

## Change

New `scripts/code/spec_surfaces.py` (spec side, any language) over `scripts/lib/python_surfaces.py` (Django and Django REST code reader). `research` flags a row-writing model method that `02-research.md` cites with a line, or a cited view or serializer that reaches one, when no phase names it or anything it reaches; outside Python it flags any cited View or Serializer name no phase names. `census --access` lists endpoints that pick their model from a ContentType or model_type field; `census --lock <models>` lists the models' row-writing methods and the pk-clearing copy paths in their app. `parity` flags a phase that changes an endpoint's read handlers when no phase changes its create handler, or, when the change skips get_queryset and get_object, its update and destroy handlers, and a cited function that builds a serializer with no context. A surface is settled when a phase names it in backticks or cites a line in it, or a `What We're NOT Doing` item names it with a reason. eng-spec step 16 runs research and census after plan_check; step 19 runs parity before the plan-reviewer dispatch, each line a GAP.

## Evidence

census

## Result

On the frozen WH-200 plan1 files (no model call) the checks flag all 5 plan gaps the blind grade named: research flags DisassembleStockItemSerializer; census flags InstanceInfoView, disassemble and clean_line_item; parity flags NotesImageList's perform_create and format_matched_response's missing serializer context. Of 21 lines, 3 more are graded misses (importer session list, barcode assign and unassign). False positives: 12 of 21 lines are not graded issues (research 3, census 9, parity 0), unchanged after parity gained the update and destroy check.

## Watch

-

## Back-out

Revert the commit.
