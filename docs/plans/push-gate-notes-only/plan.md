# The push check passes a push whose commits change only notes paths

git-discipline-gate rule 8 (`check_push_reviewed`) compares HEAD's whole tree with the trees a converged review
recorded. A branch rebased on other sessions' code never matches, so a push of a notes-only commit is denied. A
second cause: a push after `cd $var/...` has a folder the gate cannot read, and rule 8 judges the fallback folder
without saying so.

Scripts live in `claude/.claude/scripts/`, tests in `tests/scripts/`.

## Scope

- In: a new `lib/notes_only_push.py`, `lib/notes_paths.py` (read the list at a commit), `gates/git_discipline_gate.py`
  rule 8, their tests, one change file under `docs/changes/`.
- Out: `lib/git_calls.py` placement (a variable such as `$sp` stays unread; rule 7 uses the same placement),
  `reviewed_tree.push_review_state` and `review/review_launch.py` (unchanged), sharing review records across
  worktrees, any CLAUDE.md file, `settings.json`.

## Phase Status

- [x] Phase 1: a notes-only push passes and an unplaced denial says which repo it judged (risk: high)

## Phase 1: a notes-only push passes and an unplaced denial says which repo it judged

1. `notes_paths.committed_notes_list(top, timeout=None, commit="HEAD")`: read the list at `commit`. Every present
   caller keeps its behavior, error text included; an error at another commit names that commit.
2. New `lib/notes_only_push.py`, `pushes_only_notes(call)`: True only when all of these hold, else False. It fails
   closed (False keeps today's check), and a comment says so.
   - The call is `placed`, has no `--git-dir`, no `--work-tree`, no `-c` config and no environment config.
   - The push words are only `-u`, `--set-upstream`, `-q` or `--quiet`, then exactly `<remote> <refspec>`. The
     source is `HEAD` or the current branch name; the destination is the part after `:`, else the current branch.
     A `refs/heads/` prefix on the destination is read. Anything else (a `+`, a glob, a tag, a variable, an extra
     word) is False. Read the push words through the owner in `lib/git_destructive_calls.py` (`push_arguments`).
   - `refs/remotes/<remote>/<destination>` resolves to a commit, the target.
   - `<target>..HEAD` holds at least one commit and no merge commit.
   - Every path each of those commits changes, judged commit by commit and never by the net diff, is a notes path.
     Renames are off, so a moved file counts at both paths. Read the diffs with git plumbing and
     `git_raw_diff.raw_entries`, with the module's git timeout. A git failure is False.
   - The notes list is read from the target commit, never from HEAD or the pushed commits. A bad list gives no
     entries (docs/ Markdown still counts).
3. `check_push_reviewed`: when `push_review_state` is `PUSH_CHANGED` for a `git push`, pass it when the push is the
   command's only step besides `cd`/`pushd`/`popd` (the existing `is_sole_git_command` check, and no code runner
   text) and `pushes_only_notes(call)` is True. An earlier step can commit after the hook reads HEAD, so a longer
   command keeps today's check. `is_sole_git_command` is called today only on a command `git_commit_dirs` could
   parse: a command it cannot parse keeps today's check and never raises. `gh pr create` keeps today's check.
4. A denial of an unplaced push adds: the gate could not read the push's folder, the folder it judged instead, and
   the form `git -C <literal path> push <remote> <refspec>`. The placed denial text stays as it is.
5. Update the gate header's rule 8 and the docstrings.
6. Change file (kind fix): `python3 ~/agent-evals/bin/build_changes.py new "<title>" --by
   claude-code/claude-opus-5-5 --root /home/brandon/dotfiles-push-gate-notes-only/docs/changes`. Name each new test as
   `file::test`.

Size estimate: 120 lines of code, 200 lines of tests.

### Test cases

All tests go in `tests/scripts/test_git_discipline_gate.py` (class `PushReviewedTreeTest` or one beside it) unless
named. Each runs the real gate on real repos with a bare remote.

- Notes-only: worktree B holds its own older review record, sits on an upstream with unreviewed code from other
  commits, commits only `docs/*.md` and `.claude/notes-paths` Markdown, and runs
  `git -C <B> push -q origin HEAD:<base>`: allowed. This fails on the current tree. The same from `cd <B> &&`.
- Code: B commits a code change on the same upstream: denied.
- A code commit and its revert, then a notes commit: denied.
- The pushed commits add an entry to `.claude/notes-paths`, and one adds a file only that entry covers: denied.
  Also with the list widened in an unpushed state of HEAD only: the entry grants nothing.
- A code file moved into a notes path: denied.
- Denied, each on notes-only commits: a push after another step in the command (`git commit ... && git push ...`), a
  second refspec, `--all`, `--tags`, a source that is neither HEAD nor the current branch, a destination with no
  remote-tracking ref, a merge commit in the range, a `-c` config.
- `sp=<dir>; cd $sp/B && git push origin HEAD:<base>` run from a main checkout in state changed: denied, with text
  that names the folder judged and the literal-path form. A placed denial keeps the old text exactly.
- `tests/scripts/test_notes_paths.py` (or the file that tests notes_paths): the list at a commit other than HEAD.

#### Automated Verification

- [ ] **Gate tests**: the push cases above - `python3 tests/parallel_tests.py test_git_discipline_gate.py`
- [ ] **Lint**: the changed files - `bash tests/lint.sh claude/.claude/scripts/gates/git_discipline_gate.py claude/.claude/scripts/lib/notes_only_push.py claude/.claude/scripts/lib/notes_paths.py tests/scripts/test_git_discipline_gate.py`

## Plan Deviations

- Ruling by session agent-evals-6b, 2026-11-28: the queue item's two Done-when tests are reworded. Worktree B holds
  its own older review record; notes-only commits on its upstream pass and a code commit is denied. Records are not
  shared across worktrees, and `$sp` is not expanded in git_calls. The notes list is read from the target's upstream
  tree, and every commit is judged.
- Ruling by session (lane fix/push-gate-notes-only), 2026-11-28: the Phase 1 review stopped at its cap three times
  with no blocker. Each time its remaining findings were applied, and the ask to strengthen the notes-list test was
  accepted. The test now uses an upstream that dropped an entry the lane's HEAD still lists.
- Ruling by session (lane fix/push-gate-notes-only), 2026-11-28: the review loop's own closing `bash tests/run.sh` is
  allowed under its memory cap, since no other full suite ran.
- Scope note, 2026-11-28: the review loop also added `script_utils.configured_value` (used by `git_commit_calls.py`)
  and `shell_steps.has_wordless_command`. Neither changes an existing caller's behavior.
- Ruling by session (lane fix/push-gate-notes-only), 2026-11-28: the branch review showed that no production caller
  passes `commit` to `committed_notes_list`, so the parameter in step 1 is dropped. The list at a commit is read by
  `read_notes_list`, which the push check uses through `target_notes_entries`. No criterion changes.
