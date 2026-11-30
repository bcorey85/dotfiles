# pull_keep_index names the untracked files that block a pull

A pull fails when an untracked local file is also added upstream. `pull_keep_index.py` then ends on "git pull failed
in <repo>; the local changes are back in place." with no path. Git's own stderr lists the paths, but nothing says
whether a local file matches the upstream copy. A file equal to the upstream copy blocks the pull too.

The script is `claude/.claude/scripts/tools/pull_keep_index.py`, its tests `tests/scripts/test_pull_keep_index.py`.

## Scope

- In: the failed-pull stop on the solo route (`run_pull`) and on the shared route (`fast_forward`), tests, one change
  file under `docs/changes/`.
- Out: every other stop, deleting or moving the untracked file, a file that blocks a directory or a directory that
  blocks a file (git's own text still names it and the stop prints as today), any CLAUDE.md file, `settings.json`.

## Phase Status

- [x] Phase 1: the failed-pull stop lists each blocking file (risk: low)

## Phase 1: the failed-pull stop lists each blocking file

1. A helper returns the blocking files for an incoming commit, each with whether it matches that commit's copy. Read
   them with git plumbing, never from git's message text, which is localized:
   - Blocking paths: the paths added between HEAD and the incoming commit (`--diff-filter=A`, renames off) that are
     also untracked and not ignored (`git ls-files --others --exclude-standard -z`). Git overwrites an ignored file
     without a stop, so an ignored file never blocks.
   - Matches: a scratch index holding the incoming commit's tree (`GIT_INDEX_FILE`, `read-tree`, as `staged_tree`
     does), then a `git diff --name-only -z` of the work tree against it. A blocking path the diff lists differs. This
     reads filters, symlinks and modes as git does.
   - A git command that fails, or an incoming commit that does not resolve, gives no list at all. Never report
     "matches" from a failed command.
2. The helper's text: one line for each path, sorted: `<path>: matches the upstream copy` or
   `<path>: differs from the upstream copy`, after one heading line that says the untracked files block the pull. No
   blocking file, or no list, gives an empty text, and the stop prints exactly as today.
3. Solo route: the text ends the "git pull failed in" stop. The incoming commit is `FETCH_HEAD`, which the failed pull
   just wrote (empty after a failed fetch, so no list). Read it after the local changes are back.
4. Shared route: the text ends the "git merge --ff-only failed" stop. The incoming commit is `incoming.commit`.
5. The script only reports: the untracked files, the index and the local changes stay as they are today.
6. Add one sentence to the module docstring.
7. Change file (kind fix): `python3 ~/agent-evals/bin/build_changes.py new "<title>" --by
   claude-code/claude-opus-5-5 --root /home/brandon/dotfiles-pull-keep-index-untracked/docs/changes`, then rerun
   `build_changes.py` with the same `--root`. Name each new test as `file::test`.

Size estimate: 40 lines of code, 90 lines of tests. Over 60 code lines outside tests: stop and report.

### Test cases

- Solo, branch behind, a staged change, two untracked files (one equal to the upstream copy, one different): exit 1,
  each path on a line with its verdict, the untracked files and the staged change unchanged. Fails on the current tree.
- Solo, diverged branch: the same lines.
- Shared route (`share_the_checkout_with_a_dirty_file`): the same lines, the dirty file unchanged.
- A path with a space and a non-ASCII letter is printed as it is, not quoted by git.
- A failed pull with another cause beside an unrelated untracked file prints today's stop with nothing added.
- A branch with no upstream setting whose origin has the branch (the targeted pull): the file is listed.

#### Automated Verification

- [x] **Script tests**: the cases above - `python3 tests/parallel_tests.py test_pull_keep_index.py`
- [x] **Lint**: the changed files - `bash tests/lint.sh claude/.claude/scripts/tools/pull_keep_index.py tests/scripts/test_pull_keep_index.py`

## Plan Deviations

- Ruling by session agent-evals-6b, 2026-11-28: git's stderr already names the paths, and the lane goes on anyway,
  since the match line is missing. The list goes only on the failed-pull stop, on both routes, with the shared route
  run in a test. A list that cannot be computed leaves the stop as it is today.
- Ruling by session (lane fix/pull-keep-index-untracked), 2026-11-28: script_utils.py is put back as HEAD has it; the scratch index diff runs through `git diff-files` in pull_keep_index.py.
- Ruling by session (lane fix/pull-keep-index-untracked), 2026-11-28: the regenerated docs/changes pages are accepted.
- Ruling by session (lane fix/pull-keep-index-untracked), 2026-11-28: the helper stays in pull_keep_index.py; lib/worktree_snapshot.py is out of the touch list.
- Ruling by session (lane fix/pull-keep-index-untracked), 2026-11-28: file/directory collisions stay unlisted (plan Scope).
- Ruling by session (lane fix/pull-keep-index-untracked), 2026-11-28: the index refresh and the detached HEAD skip are accepted.
- Ruling by session (lane fix/pull-keep-index-untracked), 2026-11-28: the solo route reads FETCH_HEAD and the untracked list before the put-back, not after (step 3), since the put-back can change the ignore rules; the scratch index refreshes and compares only the blocking paths; an unreadable blocking file gives no list.
