DUCK     Phase 1: Moves the mmap line search into a new `lib/transcript_lines.py`. Adds a second reader to `unread_overwrite.py` that pairs a Read, Write or Edit call with its no-`toolUseResult` result by tool_use id, searching only after the last present-shape hit. Adds hook and line-search tests, a sweep over the real denials, timings and a change note.
DUCK     Phase 2: Runs /close-branch over the branch diff: touched tests, lint, CI on the final hash, findings disposed.

Claims settled (read-only; no test suite run):
- Every `unread_overwrite.py` line reference resolves as described: :30, :41, :52, :73-78, :91, :187, :209.
- `script_utils.py` :1291, :1316 and :1326 match, and the file has 1,885 lines. `transcript_time.py:8` matches.
- Test counts are 42 and 36, as stated. `test_import_guard.py` exists. `LIB_DIR` exists. No `transcript_lines.py` exists. `mmap` is used only in `unread_overwrite.py`. No copied-module list in `toolkit_paths.py` includes `unread_overwrite`, so the new import breaks no such list.
- I replayed the denials independently: 34, with 27 code-fork ones holding an absent-shape result and 7 with none (5 coder, 2 code-fork). This matches the plan exactly.
- Line shape, sampled over the newest 3,000 of 28,735 subagent transcripts:
  - Absent-shape results: 566 Read, 199 Write, 13 Edit. 0 have `is_error`, and 0 sit on a line with a second content block. The first key is `tool_use_id`.
  - The call needle `"file_path":<path>` is in 7,313 call lines and missing from 14, all `path`-alias calls.
  - Error results all have a string `toolUseResult` and `is_error: true`.
  - `api-request-blob` lines repeat both needles; `data-flow-records` lines repeat `tool_use_id`.
- `script-tests.yml` runs on push for these paths.
- `plan_check.py check` on the spec printed no error.
- Doubted but not settled: the full-corpus figure of 43,827 (sampled only), and the 8.5 ms and 467 ms timings (not re-measured).

AC1 to AC10 each have at least one named test or the 42 existing ones.

NIT      Phase 1 §3, `test_a_code_fork_write_to_a_run_folder_file_it_read_after_its_own_write_is_allowed`: the Read the ticket names does not decide the result.
         Evidence: "absent-shape Write at +1 then absent-shape Read at +30" with the file's mtime at 0.
         Reading: the Write at +1 alone already counts as seen, so a reader that pairs only Write calls passes the AC1 test. `test_a_bare_read_result_alone_lets_the_write_through` covers the Read, so no wrong code ships. A Write stamped before the mtime (for example -1) with the Read at +30 would make AC1's own test depend on the Read.

NIT      Phase 1 and 2 Success Criteria: the test commands leave out the memory-cap wrapper that Constraints require.
         Evidence: Constraints say "Touched test files run under `systemd-run --user --scope --quiet --slice=tests.slice ...`"; the criteria say `python3 tests/parallel_tests.py test_unread_overwrite.py`.
         Reading: a coder who copies a criterion may be denied by the memory-cap gate, whose deny text gives the capped form.
         Evidence-class: declared-only (`claude/.claude/scripts/lib/memory_cap_scope.py:1-10` docstring; not run)

NIT      Phase 1 Success Criteria, hook medians: no pass threshold, so this criterion cannot fail on a slow result.
         Evidence: "hook medians before and after, interleaved ... (before: 16.2 ms, 16.5 ms, not measured, 467 ms ...)".
         Reading: the deny path now makes up to two full backward scans per live candidate, so the 467 ms case may grow. The plan sets no number at which the coder should stop and report.

VERDICT: CLEAN
