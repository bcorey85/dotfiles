DUCK     Phase 1: no change in this repair.
DUCK     Phase 2: `missing_commit_count` fails quietly on an unresolvable side. A failed fetch with no last known ref prints one note and goes on. Two new tests.
DUCK     Phase 3: `--check` gains a label check outside tuios and the unread-herdr keep. Defines `Wording` and makes `checks` a required `RunState` field.
DUCK     Phase 4: the working-agent refusal comes first in `close_lane`. `refuse_caller_inside` accepts a removed caller directory. Label-only close under plain herdr is refused. Test and edge rows added.
DUCK     Phase 5: no change in this repair.

## Prior findings

1. GAP, label workspace under plain herdr: FIXED. `check_herdr_label` is in `--check` unless `TUIOS_SOCKET` is set and not empty. Decision 18, AC8, an edge row and tests in both files cover it.
2. GAP, gone folder with a working agent: FIXED. It is step 2, before the folder-gone step, with a guard test.
3. GAP, `pwd -P` in a removed directory: PARTIAL. The behavior is settled. I patched the planned function into a test-harness copy: exit 0 and the close ran, on the entry and entry-less paths. Its named test cannot pass as written (first GAP below).
4. NIT, `Wording` shape and stream: PARTIAL. Notes and streams are settled, but the fields do not fit the stated line (second GAP below).
5. NIT, RunState NameError: FIXED (`checks` required).
6. NIT, `--base` hash or typed value: FIXED.
7. NIT, `missing_commit_count` with no ref: PARTIAL (see NIT below).
8. NIT, `--base HEAD` test: FIXED.
9. NIT, fresh tree per subTest: FIXED for :826, wrong for :723 (see NIT below).
10. NIT, final-report lines: FIXED. The Constraints name both files.

## Findings the repair introduced or touches

GAP      Phase 4 §3 `test_a_caller_in_a_removed_directory_still_closes`  The test's stderr assertion cannot pass with the script the plan describes.
         Evidence: spec: "no stderr line from the script itself: only bash's own `shell-init:` line is allowed". I added the planned `refuse_caller_inside` (with `cd /`) to a scratch copy of herdr-lane-resume, under the EntrylessCloseTest harness with a lane entry and a removed cwd. Exit 0, but stderr also holds `chdir: error retrieving current directory: getcwd: cannot access parent directories`. `bash -x` shows its source: `bin_dir="$(cd "$(dirname "$0")" && pwd)"`, /home/brandon/dotfiles-herdr-scripts-batch/scripts/.local/bin/herdr-lane-resume:53. That line runs before any argument is read. The entry-less path prints 7 `chdir:` lines before step 5. At least some of them come from the unsilenced `cd -P` calls in main-checkout.bash:9 and :24.
         Reading: the planned `cd /` comes at step 5, too late for line 53. One coder widens the assertion to allow `chdir:`. Another silences or moves the earlier `cd` calls, and no phase schedules that. Moving `cd /` to the top breaks the plan's own relative-path rule. Decision 20 in the ledger ("bash's own startup `shell-init:` line stays") has the same omission. Allow bash's `chdir:` lines as well, or name the `cd` calls to silence.
         Enumerated: `rg -n '\bcd ' scripts/.local/bin/herdr-lane-resume scripts/.local/lib/*.bash` -> 7 lines: 4 in herdr-lane-resume (53, 69, 255, 288), 2 in main-checkout.bash, 1 in location-args.bash (not on this path). Of those that can run before step 5, only line 69 silences its `cd`.
         Evidence-class: exercised (scratch harness run, `bash -x`)

GAP      Phase 3 §4 `Wording`  The two fields cannot produce the line that the same section requires.
         Evidence: "stderr has `kept <path> (<code>): <reason>` or `failed …`" against "`Wording(keep_prefix, to_stderr)` is a frozen dataclass for `kept` and `failed` lines only". Today `remove_one` prints `kept    {path}  [{branch}]  changed since the list: {text}`. The two lines differ in structure, not only in a prefix: the remove line has `(<code>)` and a colon, no `[branch]` and no padding.
         Reading: one coder keeps the line shape and swaps the prefix text, so `--remove` prints `kept    <path>  [<branch>]  <reason>` and breaks the CLI contract. Another makes `keep_prefix` a template, or branches on `to_stderr`. The exact kept-line form has no explicitly named test. State a kept-line formatter or template in place of the prefix.

NIT      Phase 4 §3 "Subtests that close through the real prune (:723, :826)"  The tree contradicts :723. It is the loop of `test_entryless_close_refuses_the_main_checkout`; both cases refuse and close nothing (`assert_refused_changing_nothing`). Only :826 needs `add_pushed_fork`.
         Enumerated: `rg -n subTest tests/scripts/test_herdr_lane_resume.py` -> 5 (213, 308, 387, 723, 826); only 723 and 826 are in EntrylessCloseTest.

NIT      Phase 3 §5 "The label pins at :1263 and :1269 stay"  Only :1269 is a label pin. :1263 is the `set_workspaces` line of `test_a_workspace_on_the_tree_keeps_it`, a checkout-path case.

NIT      Phase 2 §2 "with no last known ref, here and for an upstream"  The upstream half appears unreachable. In a scratch repo with the tracking ref deleted, `for-each-ref` gives `%(upstream:track)` = `[gone]`, and the plan reads that before any fetch.

NIT      Phase 2 §2 `missing_commit_count`  The opposite case has no stated result: the fetch succeeds but `origin/<default>` does not exist. In a scratch repo with a narrow fetch refspec, `git fetch -q origin m` exits 0 and `rev-parse --verify origin/m` exits 1. The note is defined only for "the failed fetch". An unguarded call returning 1 would stop the script under errexit, against AC6. Make the note depend on the absent ref, not on the fetch status.

NIT      Phase 4 §3 `test_label_only_workspace_is_closed_under_tuios_only`  The stub `--remove` deletes the folder in the tuios half. The plain-herdr half must recreate it first, or the close takes step 3 (folder gone) and exits 0 in place of the pinned exit 1.

VERDICT: NEEDS CHANGES (0 blocker, 2 gap)

Hook block: one scratch git probe was denied by git-discipline-gate because it exported `GIT_CONFIG_GLOBAL`. I reran it as a scratch Python script file without that variable. It wrote only under the session scratchpad. No full suite and no live herdr script ran.
