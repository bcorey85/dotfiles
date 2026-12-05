---
type: "Change"
change_type: "fixed"
title: "A no-findings report reaches an empty disposition with no session"
description: "A reviewer report whose every line states no findings is read as an empty disposition and starts no Sonnet disposition session; any other content beside the statement still starts it."
generated: {"by": "opencode/glm-5.3", "at": "2026-12-04T18:58:30-06:00"}
seq: 12
kind: "fix"
components: ["script/review-loop-script"]
evidence: ["queue: review-loop-starts-no-disposition-session-for-a"]
watches: []
test: "tests/scripts/test_review_loop_script.py::ReviewLoopScriptTest::test_read_review_reaches_an_empty_disposition_without_starting_a_session"
asked: ""
unmeasured: "About 20 sessions per lane run return the empty disposition; no logged rate."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

- `review/review_loop_findings.py` gains `report_says_no_findings`: True only when every sentence of every non-blank line of a sectionless report states no findings — the no/zero-findings form, the no Fix/Ask/Nit items form, or a bare PASS — after markdown marks are stripped. One finding beside the statement, or a traceback under it, is not empty.
- `review/review_loop_script.py` `read_review`: a report that parses keeps its path; a sectionless report that says no findings returns the empty disposition records directly; anything else still starts the disposition session.

## Evidence

queue: review-loop-starts-no-disposition-session-for-a — hillclimb run 11da15ff8f47, lane agent-evals-trend-tags of 2026-11-30: about 20 Sonnet disposition sessions each returned the empty object for reports like "No Fix, Ask or Nit items.", "Zero findings." and "PASS".

## Result

A clean reviewer report costs no disposition session. The item's two example reports replay through the parser to an empty disposition with no session, and a prose report that holds one finding still starts it; the new tests fail before the change and pass after, and the file's 433 tests hold.

## Watch

None.

## Back-out

Revert the commit.
