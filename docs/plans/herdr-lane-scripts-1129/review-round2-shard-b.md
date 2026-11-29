DUCK     Phase 1: not in this extract. The repair does not touch it.
DUCK     Phase 2: not in this extract. I read only the repaired lines: an unresolvable ref returns 1, one `not checked` note, the typed base goes to `worktree add`, two new tests.
DUCK     Phase 3: adds `--remove`, the pushed and process modules, and the close checks. `--check` now reads herdr and refuses a label-only workspace outside tuios.
DUCK     Phase 4: the close refuses in this order: working agent, gone main checkout, caller inside, `--check`. It then closes, waits, removes the tree and drops the entry. A gone folder branches off after the agent refusal. An unreadable cwd counts as outside.
DUCK     Phase 5: close-branch pass and CI gate. The repair does not touch it.

PRIOR FINDINGS
1. GAP label-only workspace: fixed. Under plain herdr `check_herdr_label` refuses before any close. It is tested in CheckVerbTest, RemoveVerbTest and against the real prune in `CloseRemovalTest`. AC8 and D18 agree with it.
2. GAP gone folder with a working agent: fixed. The refusal is step 2 and the gone folder is step 3. Guard named; D19 agrees.
3. GAP caller in a removed directory: partial. The rule is now stated, but the test and D20 cannot hold as written (first GAP below).
4. NIT `Wording` shape and stream: partial. The streams and the fields are defined, but the fields cannot produce the stated output (second GAP below).
5. NIT RunState default raises NameError: fixed (`checks` is required).
6. NIT `--base` value handed on: fixed ("`worktree add` gets the value the caller typed").
7. NIT `missing_commit_count` with no ref: fixed (returns 1, `not checked` note, test named).
8. NIT `--base HEAD` test: fixed (G test named).
9. NIT two subTests over one worktree: fixed for :826. The added `:723` is a wrong claim (NIT below).
10. NIT guarded files not named: fixed. `/home/brandon/dotfiles-herdr-scripts-batch/claude/.claude/orchestration.md:37` and `/home/brandon/dotfiles-herdr-scripts-batch/CLAUDE.md:48` both still hold the old text.

GAP      Phase 4 §3 `test_a_caller_in_a_removed_directory_still_closes` / Decision 20  The test allows only bash's `shell-init:` line, but the script itself also prints a `chdir:` error line that no planned change removes.
         Evidence: Plan: "no stderr line from the script itself: only bash's own `shell-init:` line is allowed". D20: "no error line from the script". I ran the unmodified script under the HerdrLaneResumeTest harness with stubs, from a removed directory, bash 5.3.20. It exited 0 and stderr held two `shell-init:` lines and two `chdir: error retrieving current directory: getcwd: …` lines. Tracing a scratch script with the same line shows that `bin_dir="$(cd "$(dirname "$0")" && pwd)"` (herdr-lane-resume:53) prints `chdir:` before any function runs. The planned `cd /` comes at step 5, so it cannot suppress that line. It does cover the later `(cd "$main" && …)` calls.
         Reading: the test fails on a correct implementation. One coder widens the test to allow `chdir:`, against D20. Another silences or rewrites line 53, which the plan never lists. The entry-less path has the same property: its "today's checks first" also run unsilenced `cd` subshells in main-checkout.bash before step 5. State whether `chdir:` is allowed, or have the script leave a removed directory before its first `cd`.
         Enumerated: `rg -n "cd " scripts/.local/bin/herdr-lane-resume scripts/.local/lib/main-checkout.bash`, unsilenced `cd` lines that run before step 5 -> 3 (herdr-lane-resume:53; main-checkout.bash:9 and :24, entry-less path only)
         Evidence-class: exercised (harness run from a removed directory; scratch script with the same `cd` forms)

GAP      Phase 3 §4 `Wording(keep_prefix, to_stderr)`  The two fields cannot produce both `kept` line formats the same section requires.
         Evidence: `--remove` contract: "`kept <path> (<code>): <reason>`". Today's `--apply` line, which must stay (herdr-worktree-prune `remove_one`): `kept    {path}  [{branch}]  changed since the list: {keep.text}`. They differ in spacing, in `[branch]` against `(<code>)`, and in the separator, not only in a prefix before the reason.
         Reading: one coder prints `kept    <path>  [<branch>]  <keep_prefix><reason>` for both, so `--remove` loses the code and breaks its contract. Another ignores the stated dataclass shape and adds a format field, or branches on `to_stderr`. The explicit contract line probably wins, but the repair quotes both.

NIT      Phase 4 §3  "Subtests that close through the real prune (:723, :826)": :723 is in `test_entryless_close_refuses_the_main_checkout`. Both its cases refuse and never reach the prune, and `add_pushed_fork(<name>)` does not fit a main-checkout refusal. Only :826 closes.
         Enumerated: `rg -n "subTest" tests/scripts/test_herdr_lane_resume.py`, limited to EntrylessCloseTest -> 2 (:723, :826); closing ones -> 1 (:826)

No other defect found in the repair text. The pins at :1263 and :1269 resolve. Lab's and the lane-resume harness's herdr-api stubs answer both lists, so `check_herdr_read` inside `--check` does not break the existing `--check` callers I read.

VERDICT: NEEDS CHANGES (0 blocker, 2 gap)
