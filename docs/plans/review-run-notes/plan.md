# The review loop gives the caller's run notes to every reviewer and fix coder

A `/code` run's notes reach the phase's coders only. The review loop's reviewers and fix coders never see them, so a
caller's run limit (start no real client, run no whole test file) is broken there. Criteria owner: session (queue item
`review-loop-gives-the-caller-run-notes-to-every`).

## Scope

- In: the files Phase 1 lists.
- Out: the loop's other model calls (disposition, class closure, ruling check, check finder). `/review` and `/fix` text.
  `settings.json` and every CLAUDE.md.

## Phase Status

- [x] Phase 1: carry the run notes into the review loop (risk: medium)

## Phase 1: carry the run notes into the review loop

**Files**: `claude/.claude/scripts/review/review_launch.py`, `claude/.claude/scripts/review/review_fix.py`,
`claude/.claude/scripts/review/review_loop_main.py`, `claude/.claude/scripts/review/review_loop_script.py`,
`claude/.claude/scripts/review/review_loop_prompts.py`, `claude/.claude/scripts/review/review_loop_prompt_file.py`,
`claude/.claude/scripts/code/code_review_start.py`, `claude/.claude/scripts/code/phase_start.py`,
`claude/.claude/scripts/lib/stop_file_names.py`, `claude/.claude/skills/code/SKILL.md`, `docs/rule-anchors.md`,
`tests/scripts/test_review_loop_script.py`

1. A new header key `run-notes: <file>` in `review_loop_prompt_file.py` (the header holds one line per key, the notes
   hold many). One function there reads the file the header names and returns its text, or "" with no key. A named file
   that cannot be read, or is blank, raises `PromptFileError` naming the file. Document the key in the docstring.
2. `build_loop` sets the notes on the loop; `reviewer_prompt` and `coder_prompt` append them, when there are any, as the
   last block (in `review_request` a lens may still follow): the heading line
   `Run notes from the user. They bind this run; the plan stays the spec:`, then the text word for word. One
   helper in `review_loop_prompts.py` builds that block for both. With no notes both prompts stay byte-identical.
3. `review_fix.py launch --run-notes <file>`: copy the text to `run-notes.txt` in the new loop dir, name the copy in the
   header, and put `--run-notes <copy>` in `relaunch_args` (before `--lane`; `--handoff` stays last), so each printed
   resume launch line carries it. A missing, unreadable or blank file is a `LaunchError` naming the file, raised before
   earlier loops are stopped. `consume_run_folder_inputs` leaves the file. Update the `launch` usage docstring in
   `review_fix.py`.
4. `code_review_start.py --run-notes <file>`: the same copy and header key, beside `--coder-model`; it stops naming the
   file when it is missing, unreadable or blank, and the detached child still gets the flag. `--dry-run` prints the
   header line with the given file's path. Update the docstring. The copy and the checks live in one shared function
   that steps 3 and 4 both call.
5. `lib/stop_file_names.py` names `run-notes.txt` and `run-notes.prev.txt`; `phase_start.py --new-run` moves the first
   to the second with `move_aside`. `--resume` and a plain phase start leave it: the file carries the notes through the
   run.
6. `skills/code/SKILL.md`: in **Run notes**, cut the sentence `The review loop's own fix coders do not get it.` and say
   that, when there are run notes, after `phase_start.py --new-run` the fork writes them word for word to
   `<run folder>/run-notes.txt`. Add that file to the list of files the fork may write. In step 5 and in **Resume**'s
   `launch` line, add `--run-notes <run folder>/run-notes.txt` when that file exists. State only the flag and the file.
7. `docs/rule-anchors.md`: update the hash of each changed skill block (`rule-anchors.sh list <file>`, then `check`).

Size estimate: 90 lines of script, 70 lines of test, 6 of prose.

### Test cases

One test, in `tests/scripts/test_review_loop_script.py`, through the commands a caller runs, with its fake `claude`. Add
no other test, and change no assertion of an existing one.

- `code_review_start.py ... --run-notes <file>` with a two-line notes file, then `review_fix.py launch --fix <file>
  --run-notes <file>` (the resume launch), then the launch of the stored `relaunch_args` with `--fix`: the notes text is
  in every reviewer prompt file and in every fix coder prompt of each run, word for word. The same test shows that
  `code_review_start.py` with no flag writes prompts without the heading. If this harness cannot host
  `code_review_start.py`, put the test where it can and say so.

#### Automated Verification

- [x] **review loop tests**: the changed test file - `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=8G -p MemorySwapMax=0 python3 tests/parallel_tests.py test_review_loop_script.py` — 515 tests OK
- [x] **launch tests**: `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=8G -p MemorySwapMax=0 python3 tests/parallel_tests.py test_review_launch.py` — 105 tests OK
- [x] **review start tests**: `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=8G -p MemorySwapMax=0 python3 tests/parallel_tests.py test_code_review_start.py` — 93 tests OK
- [x] **phase start tests**: `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=8G -p MemorySwapMax=0 python3 tests/parallel_tests.py test_phase_start.py` — 67 tests OK

#### Manual Verification

- [x] agent-verified: The new test fails on the base commit's scripts and passes on this tree. — /code run: the base `launch` rejects `--run-notes`
- [x] agent-verified: With no notes, a reviewer prompt and a coder prompt built by this tree equal the base commit's, byte for byte. — /code run: `cmp` equal

## Plan Deviations

- Ruling by session agent-evals-c3, 2026-11-30: Phase 1 accepted, with the `run_notes=""` fixture edit to one existing
  test's `mock.Mock`.
- Ruling by session agent-evals-c3, 2026-11-30: no skill text change on this branch for two review asks on
  `skills/code/SKILL.md`: on a resume the loop gets run-notes.txt and the phase's coder gets only the task text's notes;
  and a fresh run that stops before `phase_start.py --new-run` leaves an older run-notes.txt for its resume. That
  session queues the follow-up item.
- Three files outside the Phase 1 list changed: `review/reviewer_dispatch.py` (its `LOOP_FOLDER` moved to
  `review_loop_prompt_file.py` and is imported back), `gates/fork_write_scope.py` (its docstring names the run notes
  file), and `tests/scripts/test_review_loop_nearest.py` (`run_notes=""` in the shared review-run fixture, which
  `test_review_loop_census.py` also uses).
