# Design Decisions — git-gate-coder-rule-1129

> Research: ./02-research.md
> Status: 18/18 resolved

## Queue

- [x] D1. Which git read says a path is dirty, and where it lives — from backend-architect
- [x] D2. Where "which pathspecs does this call discard" lives — from backend-architect
- [x] D3. The other worktree forms (`restore -s`, `checkout -m|--theirs|-p -- f`) — from backend-architect
- [x] D4. Bare `git checkout <one path>` — from backend-architect
- [x] D5. What the gate does when it cannot tell — from backend-architect
- [x] D6. Order against the index deny and rule 7 — from backend-architect
- [x] D7. One deny text or two — from backend-architect
- [x] Q1. A path deleted from the worktree — from the orchestrating session
- [x] G1. An unplaced bare-word `checkout` — design gap from backend-architect
- [x] R1. Left-out forms — from plan review
- [x] R2. AC7 limit — from plan review
- [x] 12. A call that names another work tree — ruled by agent-evals-06
- [x] 13. Finding 1 rejected — ruled by agent-evals-06
- [x] 14. Added test case — ruled by agent-evals-06
- [x] 15. A path with an escaped character — accepted by the /code run 2026-11-29 and let stand by this lane session under agent-evals-06's 2026-11-29 ruling that an unknown case is denied with its cause (WITHDRAWN by agent-evals-06, 2026-11-30; see 16)
- [x] 16. The path denies are removed — ruled by agent-evals-06, 2026-11-30
- [x] 17. The failed-read deny names the rerun — ruled by agent-evals-06, 2026-11-30
- [x] 18. The nine review asks — ruled by agent-evals-06, 2026-11-30

## Resolved

### 1. The read
- **Choice:** `git ls-files -m -- <pathspecs>` less the names `git ls-files -d -- <pathspecs>` lists, in the call's folder, through `script_utils.git_output` with a 5 s timeout, in the gate. Never run with no pathspecs.
- **Reasoning:** the forms take content from the index, so index against worktree is the right compare; git reads its own pathspecs; `ls-files` never rewrites the index. Ruled by this lane 2026-11-29, stated to agent-evals-06, which let it stand.
- **Alternatives rejected:** `diff HEAD` denies a staged-equal file that loses nothing and fails on an unborn HEAD; `diff --quiet` rewrites the index while other sessions stage; `status --porcelain` also lists staged-only and untracked files; matching pathspecs in Python reads git's globs and magic wrongly.
- **Trade-off accepted:** a file marked assume-unchanged is not listed and passes.

### 2. Where the pathspec reading lives
- **Choice:** a predicate in the gate beside `checkout_writes_index`, over `git_destructive_calls.pathspecs_of`.
- **Reasoning:** the brief limits the change to the gate and its tests, and the gate already holds the coder's checkout and restore predicates. Ruled by this lane 2026-11-29, let stand by agent-evals-06.
- **Alternatives rejected:** a new function in `lib/git_destructive_calls.py` edits a second shared file with one caller.
- **Trade-off accepted:** none.

### 3. The other worktree forms
- **Choice:** `restore -s <tree> <paths>` and `checkout -m|--merge|--theirs|--ours|-p -- <paths>` on a dirty file are denied too.
- **Reasoning:** they overwrite the same edits and fall out of `pathspecs_of` with no added condition. Ruled by this lane 2026-11-29, let stand by agent-evals-06, which also ruled `restore -p` in.
- **Alternatives rejected:** leaving them out needs extra conditions and loses the same lines.
- **Trade-off accepted:** a path named by `-s`'s value can over-match when a dirty tracked path has that name.

### 4. Bare `git checkout <one path>`
- **Choice:** denied when its one word names a dirty path. Branch creation and `--detach` are skipped. A word that is a branch or commit and not a path passes; a word that is both, with the path dirty, is denied.
- **Reasoning:** ruled by agent-evals-06 2026-11-29: the brief's "keeps today's behavior" excludes this form, since it loses the same work and is the next spelling after a deny.
- **Alternatives rejected:** leaving it lets a coder repeat the loss with one fewer word.
- **Trade-off accepted:** a branch that shares a dirty tracked path's name is denied.

### 5. What the gate cannot tell
- **Choice:** an unplaced call that names paths, a failed git read and a timeout are denied. The deny text names the cause.
- **Reasoning:** a missed deny loses work for good, a false one costs an Edit; rule 7's `is_linked_worktree` fails closed the same way. This lane 2026-11-29; agent-evals-06 added that the text names its cause, 2026-11-29.
- **Alternatives rejected:** failing open drops the work with no sign.
- **Trade-off accepted:** a `$VAR` path word matches nothing and passes (no sighting).

### 6. Order
- **Choice:** index deny, then discard deny, both in rule 6 before rule 7.
- **Reasoning:** `restore --staged` and `checkout <tree> -- f` keep today's text. This lane 2026-11-29.
- **Alternatives rejected:** after rule 7, a whole-tree discard by a coder would be told to ask the user instead of using Edit.
- **Trade-off accepted:** a coder's `git restore .` in a dirty main checkout gets the new text.

### 7. Texts
- **Choice:** two constants that share one way-out sentence: undo your own edit with Edit; report it when Edit cannot.
- **Reasoning:** "may not write the index" is false of a discard, and tests key on that prefix. This lane 2026-11-29.
- **Alternatives rejected:** one constant tells a coder that a restore writes the index.
- **Trade-off accepted:** none.

### 8. A deleted path
- **Choice:** a path deleted from the worktree passes, with a test.
- **Reasoning:** ruled by agent-evals-06 2026-11-29: restoring it loses nothing and Edit cannot bring it back.
- **Alternatives rejected:** denying it leaves a coder with no way to bring the file back.
- **Trade-off accepted:** a coder can undo an earlier call's deletion.

### 9. An unplaced bare-word `checkout`
- **Choice:** `cd $D && git checkout main` by a coder is denied.
- **Reasoning:** decisions 4 and 5 read together: in a folder the gate cannot read, a path and a branch look the same. Both unplaced bare words in the real calls were paths. This lane 2026-11-29.
- **Alternatives rejected:** passing it lets a bare-word discard through in an unread folder.
- **Trade-off accepted:** a coder's branch switch in a folder the gate cannot read is denied, with the cause named.

### 10. Left-out forms (plan review)
- **Choice:** the forms listed under `## Direction & Constraints` still pass, and AC2, AC5 and AC9 do not cover them.
- **Reasoning:** no sighting; the toolkit rule adds code only for a seen case. Ruled by agent-evals-06 2026-11-29.
- **Alternatives rejected:** denying them, code for cases nobody hit.
- **Trade-off accepted:** a coder can still spell these discards.

### 11. AC7 limit (plan review)
- **Choice:** AC7 holds in a folder the gate can read. In an unread folder the deny text says to rerun with a literal folder (`git -C <dir> ...`), and a test shows that form passes for a branch switch.
- **Reasoning:** ruled by agent-evals-06 2026-11-29.
- **Alternatives rejected:** passing every unplaced bare word.
- **Trade-off accepted:** one rerun for a coder in an unread folder.

### 12. A call that names another work tree
- **Choice:** `check_coder_discard` denies when `not call.placed or call.work_tree`, with its own cause: the call names another work tree (`--work-tree`), which the gate does not read. A test: a clean file in the cwd, an edited file under `--work-tree`, denied. `--git-dir` stays left out under decision 10.
- **Reasoning:** ruled by session agent-evals-06, 2026-11-29: the gate lists edits in the call's folder, so `--work-tree` would be judged against the wrong files. The folder-cause text would mislead, so the cause is its own.
- **Alternatives rejected:** reading the `--work-tree` folder for edits (a second reader); passing the call.
- **Trade-off accepted:** a coder's discard under `--work-tree` is denied even when that tree is clean.

### 13. Finding 1 rejected
- **Choice:** the change note `docs/changes/notes/2026-11-13-deny-coder-git-calls-that-write-the-index.md` line 36 goes back to its base text; the file leaves the diff.
- **Reasoning:** ruled by session agent-evals-06, 2026-11-29: the file is outside the edit list.
- **Alternatives rejected:** keeping the back-out text updated.
- **Trade-off accepted:** the note's back-out list omits the discard functions.

### 14. Added test case
- **Choice:** `git restore clean && git restore f` stays denied by the existing `test_a_clean_discard_before_a_dirty_one_is_denied`; no second test is added.
- **Reasoning:** ruled by session agent-evals-06, 2026-11-29 (test nit); an identical test already covers it.
- **Alternatives rejected:** a duplicate test.
- **Trade-off accepted:** none.

### 15. A path with an escaped character
- **Withdrawn** by agent-evals-06, 2026-11-30. Decision 10 stands; AC2 and AC7 stay whole. See decision 16.
- **Choice:** `check_coder_discard` denies, after the placed and work-tree checks, when any named path ends with a backslash, with the cause: the gate cannot read a path with an escaped character; quote the path. Tests: `git restore my\ file` and `git restore \(g\).ts` denied; `git restore "my file"` is still read as before.
- **Reasoning:** accepted by the /code run 2026-11-29 and let stand by this lane session under agent-evals-06's 2026-11-29 ruling that an unknown case is denied with its cause: the shared shell reader cuts `my\ file` to `my\` and `file`, and `\(g\).ts` to `\`, so `ls-files` matches nothing and a dirty file's discard would pass.
- **Alternatives rejected:** a second unescape reader in the gate; passing the call.
- **Trade-off accepted:** a coder must quote a path that holds a space or a shell character.

### 16. The path denies are removed
- **Choice:** `check_coder_discard` keeps the `--work-tree` deny, the unplaced deny and the failed-read deny. The three path denies (backslash, backtick, `<` or `>`) and their tests are deleted. A path word with an escape, a joined redirection or an expansion is named and left out, and passes.
- **Reasoning:** ruled by session agent-evals-06, 2026-11-30: decision 10 stands, and a new deny form is out of scope. All findings of the cap stop on that code are rejected as moot for this reason.
- **Alternatives rejected:** keeping the three denies.
- **Trade-off accepted:** a coder's discard of a dirty file named by such a path word passes.

### 17. The failed-read deny names the rerun
- **Choice:** the failed-read cause adds that, when the command itself creates the folder, the call goes in its own call, `git -C <dir> ...`, after the folder exists. Text only: which calls are denied stays the same. The close pass's eight WEAK test findings, and any finding on this edit's review outside it, are listed, not fixed.
- **Reasoning:** ruled by session agent-evals-06, 2026-11-30: AC7 asks the deny in an unreadable folder to name that form.
- **Alternatives rejected:** listing the gap with AC7 partial.
- **Trade-off accepted:** none.

### 18. The nine review asks
- **Choice:** the `--work-tree` deny stays as it is and does not name `git -C <dir> ...`. The eight WEAK test findings stay listed and unfixed (decision 17).
- **Reasoning:** ruled by session agent-evals-06 as the criteria-owner session, 2026-11-30. The user ruled on none of the nine asks. `git -C <dir>` is not the same call as `--work-tree`, and the deny fails closed with a true cause.
- **Record corrected:** the verify log on 61c646314 credited agent-evals-06 with a ruling on the ninth ask, the `--work-tree` one, before agent-evals-06 had ruled on it.
- **Alternatives rejected:** naming `git -C <dir> ...` in the `--work-tree` deny.
- **Trade-off accepted:** a coder denied under `--work-tree` gets no rerun form.

## Direction & Constraints

- The gate and its test file only; no other gate. `review/handback.py` stays (agent-evals-06, 2026-11-29).
- Named and left out, no sighting: paths from a runner (`xargs git checkout --`, `xargs git restore`), `git checkout-index -f`, `--pathspec-from-file`, `-p` with no path, `restore <path> --`, the `--git-dir` base, a path word with an escape, a joined redirection or an expansion other than a glob, aliases, assume-unchanged files.
