---
type: "Change"
change_type: "fixed"
title: "Skip shared prompt groups in hillclimb_reads check and scrub large base64 payloads"
description: "hillclimb_reads check skips shared prompt-block groups and transcript_pages replaces large base64 payloads with a short quotable placeholder."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-04T21:36:49-06:00"}
seq: 15
kind: "fix"
components: ["script/hillclimb-reads"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_hillclimb_reads.py::HillclimbReadsCase.test_check_passes_without_opening_shared_group"
queue: "hillclimb-reads-hands-shared-prompt-boilerplate"
---

## Change

Batched three `hillclimb_reads` fixes across `tools/hillclimb_reads.py` and `lib/transcript_pages.py`:

- Skip shared prompt-block items and shared-only groups in `hillclimb_reads check` (unread check, missing moments list, and group count) so a run passes without dispatching readers on shared boilerplate groups.
- Scrub large base64 data URIs and bare base64 binary payloads in `transcript_pages._emit_block` into a short quotable placeholder (`[base64 payload, N bytes, not printed]`) so readers never stall on unquotable base64 pages.
- Added behavioral coverage verifying `next` prints group-done only after the last page of a multi-page group and `check` flags any unprinted page as unread.

## Evidence

judgment

## Result

`hillclimb_reads check` exits 0 without opening shared groups, base64-heavy rows render as short quotable placeholders, and multi-page group traversal is verified in `test_hillclimb_reads.py`.

## Watch

-

## Back-out

Revert the branch commit on `fix/hillclimb-reads-batch`.
