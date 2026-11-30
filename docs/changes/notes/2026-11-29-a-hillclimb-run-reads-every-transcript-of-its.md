---
type: "Change"
change_type: "added"
title: "A hillclimb run reads every transcript of its sessions whole"
description: "A script lists every transcript of a hillclimb run, subagents included, prints each in uncut pages, and refuses a run with a page that was not printed and quoted."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-29T00:00:00-06:00"}
seq: 12
kind: "user-rule"
components: ["script/hillclimb-reads", "script/transcript-pages"]
evidence: ["tests", "judgment"]
watches: []
test: "tests/scripts/test_hillclimb_reads.py::HillclimbReadsCase::test_check_walk, tests/scripts/test_transcript_pages.py::PageTests::test_page_bodies_join_to_the_rendered_text, tests/scripts/test_read_run_store.py::StoreTests::test_read_needs_print_and_quote, tests/scripts/test_lane_sessions.py::LaneSessionTests::test_lane_found_from_call, tests/scripts/test_run_transcripts.py::RunTranscriptsTests::test_worker_and_bench"
asked: "2026-11-29: the user asked that a hillclimb run read every transcript of its sessions, subagents included, whole, with no shortcut on cost"
---

## Change

`tools/hillclimb_reads.py` lists the transcripts of a session, its lane sessions and its workers, prints each in pages that join to the whole text, and records a print and an exact quote for each page. `check` exits 0 only when every page of every transcript has both.

## Evidence

The rule is the user's. The script is the check that a run kept it.

## Result

Phase 1 of the plan: the script and its tests. The live runs come with the skill text.

## Watch

None.

## Back-out

Revert the commit.
