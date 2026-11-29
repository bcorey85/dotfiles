# CI gate run check: a named CI run counts only when GitHub reports it green on the reviewed head

`--ci-gate` writes a satisfied full-check receipt for any text, so a red, pending or unknown run counts as a verified
tree. Source: agent-evals `queue/ci-gate-records-a-satisfied-full-check-without.md`.

## Scope

- In: new `claude/.claude/scripts/lib/ci_run.py`; `review/full_check.py` (`caller_ci_result`, `run`, the docstrings);
  the docstring of `lib/full_check_receipt.py`; the docstring lines on `ci_run` in `review/full_check_gate.py`; one
  owner line in `claude/.claude/scripts/CLAUDE.md`; tests; one change file under `docs/changes`.
- Out, other lanes hold them: phase_asks.py, review_asks.py, review_fix.py, review_fix_asks.py, review_fix_state.py,
  review_loop_intake.py, review_loop_main.py, review_loop_packet.py, review_loop_post_cap.py, review_loop_script.py,
  script_utils.py (import only), plan_format.py, handback.py, quality_check_cap.py, memory_cap_scope.py. Also out: any
  settings.json, every other CLAUDE.md, bash-safety-gate.
- No full suite and no full_check.py run on this machine, by any agent: GitHub runs them. Run touched test files only,
  as `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=8G -p MemorySwapMax=0 python3
  tests/parallel_tests.py <test file name>`.
- Size estimate: 120 lines of code, 250 lines of tests. Stop and report at more than twice that.

## Phase Status

- [x] Phase 1: check the named CI run before the receipt is satisfied (risk: medium)

## Phase 1: check the named CI run before the receipt is satisfied

Commit: ci-gate: satisfied only by a green run on the reviewed head

1. `lib/ci_run.py` reads a named CI run. One public function takes the repo, the caller's text and the log, and returns
   an empty string when the run verifies the tree, else a one-line reason. It is read-only: it runs `gh` and git
   reads, and reads no credential file and no token.
2. Run id: `run <digits>`, `/runs/<digits>` or the whole stripped text as digits. No id, or more than one distinct id,
   is a reason and makes no `gh` call. Real texts: `script-tests run 46218310372 on <sha>: success`, `46218565054`,
   `https://github.com/<owner>/<repo>/actions/runs/46218310372`, and with no id: `run-42`, `<run>`,
   `script-tests on the pushed hash, not yet run`.
3. One call in the repo: `gh run view <id> --json status,conclusion,headSha`, stopped after 30 seconds, through
   `script_utils.run_process` or `run_or_raise` (keep stdout apart from stderr). gh missing, a non-zero exit (logged
   out, offline, unknown run), a timeout, output that is not a JSON object with three string fields, and no readable
   HEAD are each a reason that says what happened.
4. The run verifies the tree only when status is `completed`, conclusion is `success`, headSha equals
   `full_check_receipt.current_head(repo)`, and the work tree equals HEAD apart from the log and the notes paths
   (`full_check_receipt.notes_free_tree` against the HEAD read before the `gh` call, equal to `reviewed_tree.NO_CHANGE_FINGERPRINT`). A fix
   round that leaves the tree dirty is a reason of its own.
5. `full_check.run` with `ci_run`: no local command starts in any case. The result is `not run (CI gate: <text>)` when
   verified, else `not run (CI gate: <text>); not verified: <reason>`, with the receipt row unsatisfied. The text in
   the parentheses stays the caller's, since /code resume reads it back. The row's result carries the reason. The loop
   neither repairs nor stops on it.
6. With no `ci_run`, no gh call is made and nothing else changes.
7. Fail closed on the receipt, and say so in a comment. The owner line in `claude/.claude/scripts/CLAUDE.md` names
   `lib/ci_run.py` as the owner of whether a named CI run verifies the reviewed tree.
8. Change file: `python3 ~/agent-evals/bin/build_changes.py new "<title>" --by claude-code/claude-opus-5-5 --root
   <worktree>/docs/changes`, kind `fix`, naming each test as `file::test`; then run `build_changes.py` with the same
   `--root`.

#### Automated Verification

- `python3 tests/parallel_tests.py test_ci_run.py`: a green run on the sha, a green run on another sha, a pending run, a
  red run and an unreadable run (missing gh, non-zero exit, timeout, bad JSON), each id form, text with no id and with
  two ids, a dirty tree and a notes-only dirty tree. Each test uses a fake `gh` on PATH, never GitHub.
- `python3 tests/parallel_tests.py test_full_check.py`: the five states each write the finished row with the right
  `satisfied` value and the reason in `result`; each red state fails before the change. No ci_run makes no gh call.
- `python3 tests/parallel_tests.py test_full_check_gate.py` and `python3 tests/parallel_tests.py test_producer_packets.py`
  pass with a fake `gh` where a CI run is named.
- `bash tests/lint.sh` on the changed Python files.

## Plan Deviations

- Ticket AC1, ruling (session, 2026-11-28, no criterion changed): the no-id packet tests in `test_review_loop_script.py` expect `; not verified: the text names no CI run id`, and the review still converges.

- 2026-11-28: Keep plan as written. Ruled by the session, not the user at 2026-11-28 22:08.

  The ruling: Keep the plan as written: review_loop_script.py stays out of scope, another lane holds it; its docstring needs the not-verified form added there.

  The disagreement:
  PLAN-IMPACT: claude/.claude/scripts/review/review_loop_script.py:32 [docs] — The module docstring lists the packet's `full_check` values and gives only `not run (CI gate: <run>)`. The value can now also be `not run (CI gate: <run>); not verified: <reason>`. The plan's Scope puts this file out because another lane holds it. Pass the one-phrase update to that lane.

- 2026-11-28: Adopt plan change. Ruled by the session, not the user at 2026-11-28 22:16. Phase 1 item 4 now reads "against the HEAD read before the `gh` call" because ci_run.py:88 fingerprints the work tree against `head`, read before the `gh` call; no acceptance criterion changes.

- Ruling (session agent-evals-6b, 2026-11-28, no criterion changed): the reword of the /code skill's `--ci-gate` resume sentence and its rule-anchors row stay out of this branch, with no rule-meter run; agent-evals-6b queues the resume gap and the `review_loop_script.py` docstring as one follow-up.
- Ruling (session dotfiles-ci-gate-run-check, 2026-11-28, no criterion changed): the two findings left open at the review cap, the long docstring and the temp folders left by `fake_gh.py`, are accepted and fixed.
- Ruling (session agent-evals-6b, 2026-11-28, no criterion changed): the push of the two refactor nits goes out on a branch review logged with `verify-log review`, then a green script-tests run on the pushed head ends the lane, with no closing /review and no second /refactor unless that review changes more than docs, comments or test wording.
