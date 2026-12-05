---
type: "Change"
change_type: "changed"
title: "hillclimb reads print whole pages, limit by bytes, one page per call"
description: "A hillclimb page print is limited in UTF-8 bytes to fit the Bash result, a Bash call prints one page, a refused quote prints no page body, and a quote must come from the end of the page."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-11-30T15:04:31-06:00"}
seq: 6
kind: "fix"
components: ["skill/hillclimb", "script/hillclimb-reads", "script/transcript-pages"]
evidence: ["tests"]
watches: []
test: "tests/scripts/test_hillclimb_reads.py::HillclimbReadsCase::test_a_second_page_in_one_bash_call_is_refused"
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

A page print is measured in UTF-8 bytes after escaping and refused above the print limit, which sits under the Bash result size (`BASH_RESULT_BYTES` in `harness_limits.py`), so a page reaches the reader whole and not as a stored result with a short preview. A Bash call prints one page: `hillclimb_reads.py` reads the call identity (session leader id and start time, `bash_call.py`) and a second page print in the same call is a stop. A `ref:` print is exempt, and a call whose identity cannot be read prints with a stderr line. A quote must come from the last 2,000 characters of the page and is recorded at its last occurrence. A waiting page with no `--quote` prints again whole; a refused quote prints no page body. The page text, footers and left-out line moved to `lib/page_print.py`. The skill's reader brief says the same.

## Evidence

Tests in `test_hillclimb_reads.py` (a second page in one call, a waiting page reprinted whole, a refused quote printing no body, a page above the limit refused and not recorded, a quote accepted before a refused page kept) and `test_transcript_pages.py` (a quote from the start of a long body refused).

## Result

A render of stored run 11da15ff8f47 gave 655 pages at this phase (largest print 24,559 bytes) and 636 transcript pages at the branch end (largest 24,557), none refused. On a scratch run, a second `next` in one Bash call printed no page and exited 1 with the quote recorded; a page above a lowered limit exited 1, named the item, the page and the size, and added no print row. No reader run yet.

## Watch

The next hillclimb run: pages printed as stored results, and stops for a second page in one call.

## Back-out

Revert the Phase 1 commit.
