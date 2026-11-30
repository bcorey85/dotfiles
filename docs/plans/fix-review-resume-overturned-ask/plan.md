# asks-done --correct opens when no fix run launched for the packet

Ticket: `00-ticket.md` beside this file.

## Changes

All in `claude/.claude/scripts/review/review_fix_asks.py` unless named. `review_fix.py` is at 1000 lines: do not make it longer, add no verb, flag or state field.

1. `correct_blocker`: `--correct` is allowed on the current packet whenever its first asks-done is finished and no fix run launched for it. Today it needs a pending printed run. Cases, in order:
   - pending line set and equal to the state's `asks_launch_line`: allowed, as now.
   - pending line set and not equal: refused as now (the run of an earlier packet).
   - no pending line and `asks_launch_line` set: refused, the fix run already launched (keep `already launched` in the text).
   - no pending line, no `asks_launch_line`, no logged `ask_outcomes`: refused, no logged answers to change.
   - no pending line, no `asks_launch_line`, `ask_outcomes` logged: allowed. No fix run was printed (every ask rejected, applied or plan-impact), or a correction left none.
   - the `stage` check stays as it is.
2. `CORRECT_OPEN_KEY` is then redundant: a correction that leaves no ask pops `asks_launch_line`, which rule 1 allows. Remove the key, its writes, its re-exports and `SAME_RUN_STATE_KEYS` entry, and update the tests that assert it. Leave `claude/.claude/scripts/CLAUDE.md` alone.
3. `repeat_done_asks` `correctable`: with no launch line on either side, the last answers may be those of a kept packet. Say correctable only when the last answered packet is the current one (`last_ask_outcomes` and `last_ask_notes` equal the state's `ask_outcomes` and `ask_notes`) besides the checks already there.
4. `command_correct_asks`: when the correction prints the packet's first fix run (no `asks_launch_line` before it), remove a stale run-folder findings file and print the same line as `command_asks_done` does. Use one helper for both calls. A later correction keeps the file, as now.
5. Update the docstrings that state the old rule, and the `--correct` lines of the `review_fix.py` usage text, with no net added line there.

Two tests pin the old refusal and change with the rule: `test_a_correction_from_applied_to_accepted_is_refused_because_no_fix_run_is_pending` in `tests/scripts/test_review_fix_ask_ruler.py` (now it logs the outcome and prints the run) and `test_a_changed_retry_with_no_pending_launch_refuses_without_naming_correct` in `tests/scripts/test_review_fix_script.py` (the run launched, so it stays refused; only its text assertion can change).

`origin/weekend-toolkit-fixes-v3` changed `held_asks.py`, `print_done_again`, the held-packet helpers and the first lines of `repeat_done_asks`. Read them with `git show origin/weekend-toolkit-fixes-v3:claude/.claude/scripts/review/review_fix_asks.py`, keep edits away from those lines, and never merge v3.

## Tests

In `tests/scripts/test_review_fix_script.py` (or a small new `tests/scripts/test_review_resume_overturned_ask.py` when that fits better):

- The walk (ticket AC 3): a launched review hands back a cap-reached packet with one `findings_remaining` entry and two asks; `asks-done --by session rejected rejected`; then `asks-done --correct --by user rejected 'modified:<reword>'` logs one new row under the ask's finding_id, withdraws that ask's rejected row, keeps the other, and prints the launch line; the open finding goes to `<run folder>/fix-findings.md`; the printed line plus `--also-fix <that file>` launches, and the fix pass runs for both findings. Prefer the real loop with the suite's fake claude, so the coder prompt is seen to hold both findings; fall back to the loop stub reading the launch's findings only if the real loop cannot run from that test file, and say so. Give the capped packet a `fix_rounds` at the round budget.
- The plain `asks-done` with the new outcome on that state refuses and names `--correct`.
- The kept-packet case of change 3 does not name `--correct`.
- The launched case still refuses, with nothing logged.
- A stale run-folder findings file is removed on the first print by `--correct`.

## Success Criteria

#### Automated Verification

- `python3 tests/parallel_tests.py test_review_fix_script.py test_review_fix_ask_ruler.py test_ruling_relay.py test_review_asks.py`
- `bash tests/lint.sh` on the changed .py files

#### Manual Verification

None.

## Plan Deviations

- 2026-11-28: the `/code` review loop was ended by SIGTERM (exit 143) with no packet, after three rounds. It had started a local full suite, and the user ruled that day that the full suite runs on GitHub, not on this machine (relayed by agent-evals-6b and land-orphaned-asks-done-lane). The round 3 docs Fix was applied by hand, so a later `/review` covers the whole branch.
- 2026-11-28: change 2's "Leave `claude/.claude/scripts/CLAUDE.md` alone" was replaced by land-orphaned-asks-done-lane's go-ahead to drop `correct_open` from its owner line.
- 2026-11-28: 9045a811f (origin/weekend-toolkit-fixes-v3, in master) was merged on land-orphaned-asks-done-lane's ruling, which ends the plan's "never merge v3" line. The base lacked 2cf6d8e60, so CI was expected to fail the fake-viewer tests in `test_lane_status.py`.
- 2026-11-28: ruling by land-orphaned-asks-done-lane on the branch review's ask: AC1's text covers a packet that holds a plain ask and a `[user only]` ask, so the current packet and its own held packet share one fix run in both answer orders. No AC is cut. An unrelated kept packet keeps its behaviour; that overwrite is queued separately. Replaced by the 2026-11-29 line.
- 2026-11-29: the user ruled (relayed by agent-evals-06) that AC1 is signed off without the mixed packet, a packet that holds a plain ask and a `[user only]` ask. This replaces the 2026-11-28 ruling above. The uncommitted change for that packet was dropped from the branch, and the case is queued as `a-packet-with-a-plain-ask-and-a-user-only-ask`.
- 2026-11-29: the plan's "do not make it longer, add no ... state field" for review_fix.py was passed by the new key `ask_findings_packet_id`, which Ask 2's ruling (agent-evals-06) needed; that ruling missed the size rule. On agent-evals-06's 2026-11-29 ruling the carry half of `new_state` moved to `review_fix_state.py`, so review_fix.py ends at 982 lines (1007 at the base).
- 2026-11-29: the user ruled (given to agent-evals-c3, recorded by agent-evals-6b) that AC1 is signed off with the limit "until that packet's fix run launches". This answers the branch review's open PLAN-IMPACT. `--correct` on a launched packet still refuses; that case is queued as `asks-done-correct-refuses-a-changed-answer-once`.
