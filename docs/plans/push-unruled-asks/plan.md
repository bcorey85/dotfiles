# The push check refuses a push while the branch holds an unruled phase ask

Nothing refuses an unruled phase ask since the commit gate was removed. git-discipline-gate rule 8 gains that refusal
at `git push`. A batch that holds a user-only ask passes with a note: a session cannot accept it, so
a denial would leave a lane stuck.

Scripts live in `claude/.claude/scripts/`, tests in `tests/scripts/`.

## Scope

- In: a new `review/push_asks.py`, `gates/git_discipline_gate.py` rule 8, tests in `test_git_discipline_gate.py`, one
  change file under `docs/changes/`, the README line. Helper moves with no behavior change: `review/phase_asks.py` and
  `review/review_asks.py` (`may_reject_wanted`), `lib/script_utils.py` and `review/review_fix.py`
  (`branch_or_placeholder`), `lib/git_subcommand_options.py` (`refspecs_without_tag_pairs`).
- Out: `review/handback_store.py`, `lib/reviewed_tree.py`, the `code_wait.py` notice, any
  CLAUDE.md file, `settings.json`.

## Phase Status

- [x] Phase 1: rule 8 refuses a push while the branch holds an unruled phase ask (risk: high)

## Phase 1: rule 8 refuses a push while the branch holds an unruled phase ask

1. New `review/push_asks.py`, one function that takes the judged folder and returns what stands against a push of its
   checked-out branch: nothing, a denial text or a note text (a small NamedTuple). The gate asks it only for a call that
   sends the checked-out branch: a `git push` with no refspec, or with a refspec source of `HEAD`, `@` or that branch (a
   leading `+` counts the same). `gh pr create`, a `git push` the gate cannot place and a `git push` after a `switch` or
   HEAD-moving `checkout` earlier in the same command and folder (`git_destructive_calls.moves_head`) are not checked
   for asks. Every other form passes: a deletion, a tag
   push, `--all`, `--branches`, `--mirror`, another source, and an option form the existing
   parsing owners cannot read.
   - The repo is `script_utils.repo_root(folder)`, the batch is `handback_store.unruled_phase_asks(str(repo))`. No
     repo or no open row: nothing.
   - No entry of the row's `contexts` whose `branch` is `script_utils.branch_or_placeholder(repo)`, the value
     `phase_asks.py` stores: nothing.
   - Any ask of the open batch is user-only (`ask_outcome_words.user_only_numbers`): a note. It names those asks by
     number with `user_only_reason`, `ask_outcome_words.LIST_COMMAND`, the repo, and says: hand them to the user, and
     record an outcome as the user's only after the user gave it. It never prints a `--by user` command line.
   - Else a denial: the count of unruled asks, the branch, the repo, `LIST_COMMAND`, and that the push passes once
     each ask is ruled.
   - `PhaseAskRowError`, `OSError` and a row value of the wrong type (a list or object `branch`): print a line naming `git-discipline-gate` on stderr, and
     return nothing. A comment says it fails open on purpose.
2. `git_discipline_gate.py`: `check_push_asks` judges the folders of placed pushes that `check_push_reviewed` judges (one
   shared helper lists them), after it, for every `push_review_state`. An unplaced push passes with no ask check. A denial raises `DenyError`, unless
   `push_is_notes_only` passes the push. A note is handed to the model with `hook_input.emit_added_context`
   only after every other rule of the command passed, so stdout never holds two JSON lines. `push_asks` is imported
   inside the function, with the review folder on `sys.path`, so a Bash call that does not push never pays for it.
   Denial and note texts open with the gate tag.
3. Update the header's rule 8 and the docstrings.
4. Change file: `python3 ~/agent-evals/bin/build_changes.py new "<title>" --by claude-code/claude-opus-5-5 --root
   /home/brandon/dotfiles-push-unruled-asks/docs/changes`. The main session writes it.

Size estimate: 90 lines of code, 160 lines of tests.

### Test cases

A new class in `tests/scripts/test_git_discipline_gate.py`. Each test runs the real gate on a real repo, with rows
written by `handback_store.record_phase_asks_open` and ruled by `phase_asks.py`.

- A plain ask on the branch: `git push` is denied with `phase_asks.py list` in the text, also when
  the tree is reviewed. After the ruling it passes with no output. Fails on the current tree.
- A mixed batch (a plain ask and a user-only ask): the push passes and the additionalContext note names the user-only
  ask, `phase_asks.py list` and the user; it holds no `--by user`.
- `git push origin other` and any `gh pr create` with an ask on the checked-out branch pass.
- A push placed only by a quoted folder of another repo (`git -C "<B>" push`) passes with no output, with an ask open on
  the current folder's branch.
- `--all` and `--mirror` pass from a linked worktree.
- A command whose note stands and that another rule denies prints one JSON line, the denial.
- An ask of another branch, and of another repo: the push passes with no output.
- A damaged store row of the repo: the push passes, and stderr names the gate.
- A notes-only push with a plain ask open passes. A repo with no asks behaves as before.

#### Automated Verification

- [x] **Gate tests**: the cases above - `python3 tests/parallel_tests.py test_git_discipline_gate.py`
- [x] **Lint**: the changed files - `bash tests/lint.sh claude/.claude/scripts/gates/git_discipline_gate.py claude/.claude/scripts/review/push_asks.py tests/scripts/test_git_discipline_gate.py`

## Plan Deviations

- Ruling by session agent-evals-6b, 2026-11-28: design A. The queue item's Done when is narrowed: a push is denied when
  the branch has an unruled phase ask and its open batch holds no user-only ask; a batch with a user-only ask passes
  with a note. Reason: 5 of 49 home repo-branches had a push attempt with unruled asks, 4 of them held user-only asks a
  session cannot accept; with the narrowing 1 of 49 is denied and none is stuck.
- Ruling by session (lane fix/push-unruled-asks), 2026-11-28: AC1 and AC4 stay as written, so the code changes and no
  criterion does. The push check judges the branch being pushed, not the checked-out branch: the sources of a push's
  refspecs (`HEAD` and a push with no refspec mean the checked-out branch, the stored placeholder on a detached HEAD;
  a leading `+` and `refs/heads/` are dropped), every local branch for `--all`, `--branches` and `--mirror`, and the
  `--head`/`-H` value of `gh pr create` with any `owner:` dropped, else the checked-out branch. A deletion and a tag
  push name no branch. A ref word that is no plain name matches no ask and passes (fails open).
- Ruling by session agent-evals-6b, 2026-11-28, replaces the ruling above on the pushed branch: AC1 and AC4 are narrowed
  to the checked-out branch when it is what is pushed. Any other form passes (fails open). Reason: reading the pushed ref
  exactly took about 240 lines against a 90-line estimate, most of it git and gh option parsing. `lib/pushed_branches.py`
  and the `git_destructive_calls.py` change are dropped, and rule 7 stays as it is. A rework over 60 code lines stops.
- Ruling by session agent-evals-6b, 2026-11-28: option A. A `gh pr create` the gate cannot place passes (fails open), and
  AC1 and AC4 are narrowed to say so; its heredoc handling is deleted and `lib/shell_steps.py` stays as it is. Option
  forms are read by the existing owners (`shell_command`, `git_destructive_calls`); a private helper there may become
  importable with no behavior change, with no new lib module. `git_discipline_gate.py` ends at most +125 net against HEAD; over it,
  the run stops. This replaces the 60-line limit. The "cannot rule" wording above and in the intro becomes "cannot accept".
  If the next review still holds a blocker on `gh pr create`, that half is dropped, `git push` stays and the ACs are
  reworded. A blocker on `git push` stops the run.
- Ruling by session agent-evals-6b, 2026-11-28, given with option A for this case: the next review held a blocker on
  `gh pr create` (a create after a `cd` that may not run is judged in the wrong folder), so the `gh pr create` half is
  dropped and `git push` stays. AC1, AC2 and AC4 are reworded. The fix rounds took the gate to +130 net, over the +125
  limit; the drop brings it under, and the limit stays. Files the fix rounds changed for that half go back.
- Ruling by session agent-evals-6b, 2026-11-28: the change note keeps `watches: []` on this branch and names
  `push-refuses-unruled-phase-asks` in its text; agent-evals-6b adds the id and the date at the merge. The watch half of
  the Done when stays open until then. The +130 overrun before the drop is accepted at +109 net. The `git push --m`
  finding on rule 7 is skipped: nobody has typed that form.
- Ruling by session agent-evals-6b, 2026-11-28: option A on unplaced pushes. A `git push` the gate cannot place passes
  with no ask check, so AC1 gains "that the gate can place" and AC4 names the form. Reason: judging it by the hook's
  folder denied pushes of another repo, which AC4 forbids; 388 of 1617 recent home push calls are unplaced. This replaces
  the part of the earlier ruling that denied such a push with a note. The reviewed-tree check's handling of unplaced
  pushes stays as it is. No more narrowing: a new finding on the ask check that needs a ruling stops the lane.
- Ruling by session agent-evals-6b, 2026-11-28 (criteria owner plan): a push after a `switch` or a HEAD-moving
  `checkout` earlier in the same command and folder passes with no ask check, because the branch at the hook is not the
  branch the push sends. AC1 and AC4 are reworded to say "the gate can place" covers the branch too. This overrides the
  "No more narrowing" line above for these two criteria only; a further ruling on the ask check drops the branch from
  this merge.
- Ruling by session agent-evals-6b, 2026-11-28: the `push_sends_checked_out_branch` limit line names the accepted
  passes: a `$(...)` or `$VAR` refspec, `:` (matching push) and a revision such as `HEAD~0`. No criterion changes.
