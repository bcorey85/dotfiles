---
type: "Change"
change_type: "fixed"
title: "Skip existing dated records in stale_prose and bound disposition timeout with stderr progress"
description: "Skip existing dated prose records (YYYY-MM-DD-*) in stale_prose.py so renames do not rewrite past notes, and bound review-loop disposition calls to 120 s with flushed stderr step progress."
generated: {"by": "antigravity/gemini", "at": "2026-12-04T23:25:22-06:00"}
seq: 22
kind: "fix"
components: ["script/stale-prose", "script/review-loop-script"]
evidence: ["transcript read"]
watches: []
test: "tests/scripts/test_stale_prose.py::StaleProseTest::test_removed_symbol_in_existing_dated_note_is_skipped_while_live_doc_and_comment_stay"
---

## Change

- `claude/.claude/scripts/code/stale_prose.py`: added `DATED_RECORD_NAME` and `is_existing_dated_record(path, added_files)`. `prose_hits` skips prose files whose basename starts with `YYYY-MM-DD-` unless the branch added them, while live docs and code comments still report hits.
- `claude/.claude/scripts/review/review_loop_calls.py` and `claude/.claude/scripts/review/review_loop_script.py`: added optional `timeout` to `claude_call`/`claude_call_reply`, bounded `disposition_call` to `DISPOSITION_TIMEOUT_SECONDS = 120` (instead of 1800 s), and flushed `[review-loop]` start/done/read progress lines to `stderr` so `script.log` names the active step instead of staying empty.

## Evidence

- On the ticket-criteria lane, renaming a function caused the stale-prose pass to send a coder to rewrite an older dated change note.
- On an `agent-evals` `/review` run, a stuck step after `disposition` left `review_loop_script.py` alive for 16 minutes with an empty `script.log`.

## Result

Past dated records are never rewritten by stale-prose passes, disposition calls fail within 120 s naming the stuck step, and `script.log` records live step progress.

## Watch

None: covered by deterministic unit tests in `tests/scripts/test_stale_prose.py` and `tests/scripts/test_review_loop_script.py`.

## Back-out

Revert `is_existing_dated_record` in `stale_prose.py` and the `timeout`/stderr progress lines in `review_loop_calls.py` and `review_loop_script.py`.
