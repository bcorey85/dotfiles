## Branch recap: dotfiles @ fix/piped-check-commit

Rule 13 of the git-discipline gate refuses a `git commit` that follows `&&` behind a pipeline into tail or head, unless pipefail is set. The deny text names the rc form. Base f5f5bd98f, code head 0aaacd06b.

### Change map
23 files, 1780 added, 25 removed. Code: `git_discipline_gate.py` 41, `masked_commit_pipelines.py` 97, `shell_command.py` 30, `shell_pipelines.py` 246 changed lines, `ruff.toml` 4, the owner line in `scripts/CLAUDE.md` 1. Tests: 5 test files and 3 corpus rows. Docs: the change note, the 3 built change lists, this folder.

### Close pass
- code-reviewer: 2 fixed; 1 ask (`select` fixed, `[[ ]]` accepted as a limit).
- complexity-reviewer: 1 ask, accepted.
- smell-reviewer: 1 fixed; 1 ask, accepted as a plan reword.
- test-intent-reviewer: 5 culls and 3 WEAK, all taken; 0 REQUIRES-MUTATION.
- Test audit of the fixes: no weakened test, 3 small gaps fixed.
- plan-verifier on 83f575d50: 12 of 12 items done, AC1 to AC6 covered. Rows logged on 0aaacd06b: 13 done, 0 gaps.
- Fix-diff gate: 2 rounds, both PASS WITH WARNINGS, no critical or high. The last test-only fix was checked by the same reviewer: PASS, no new defect. Detail in `03-decisions.md`.
- Removing the `check_masked_commit` call in a scratch copy of 0aaacd06b breaks 4 tests.
- GitHub script-tests run 46275832128 on 0aaacd06b: success. Local full check skipped by the user's ruling of 2026-11-28.
- The bare `/refactor` after the last fix was not run: the orchestrating session ruled findings only after the last gate.

### Criteria changes
- `03-decisions.md:135`: not the user's sign-off (agent-evals-74, a session): the criterion stands. Listed shapes that narrow AC1 and AC2.
- `03-decisions.md:152`: not the user's sign-off (agent-evals-74, a session): the criterion stands. Three pipefail shapes.
- `03-decisions.md:158`: not the user's sign-off (agent-evals-6b, a session): the criterion stands. `[[ p || q ]]`.
- `03-decisions.md:159`: not the user's sign-off (agent-evals-6b, a session): the criterion stands. `|& { z; } > log`.

### Concentration
- Largest module `claude/.claude/scripts/lib` 362 added lines (trigger 100); branch 408 added lines (trigger 300): TRIGGERED. The triggered `/refactor simplify claude/.claude/scripts/lib --diff f5f5bd98f` ran: 1 ask, accepted. Its log ended in STOP, because added lines rose from 1734 to 1778, so it is not reported as a simplification.
- Diff split: docs 754 (42%), tests 619 (35%), code 407 (23%) of 1780 added lines.
- OVERSIZED: new docs files 42% (limit 40%). Each of the 8 files is justified in `03-decisions.md`; none cut. This recap is a ninth, written on the orchestrating session's order; the counts above are from before it.

### Deferred findings
`ledger_deferred.py` printed its header and no row.

### Companion branches
none

### Smoke-test checklist
Run these in a Claude session after the merge, in a scratch repo with one staged file.
- [ ] Ticket #1, refusal: have the session run `false | tail -2 && git commit -m x`. The gate denies it, and the text holds `cmd > log; rc=$?; tail log; [ $rc -eq 0 ] && git commit`. No commit is made.
- [ ] Ticket #1, chain: `false | tail -2 && git add . && git commit -m x` is denied the same way.
- [ ] Ticket #1, rc form: `true > log; rc=$?; tail log; [ $rc -eq 0 ] && git commit -m x` runs and commits.
- [ ] Ticket #1, pipefail: `set -o pipefail; true | tail -2 && git commit -m x` runs; with `false` in place of `true` it is not denied and makes no commit.
- [ ] Ticket #1, no chain: `true | tail -2; git commit -m x` is not denied.
- [ ] Ticket #1, tests: run 46275832128 is green on GitHub.

### Open items
- `adr: no PR yet`.
- Queued: `group-depth-change-does-not-see-a-brace-group-that` (holds the `|&` form).

### Still unstaged
Nothing: all changes are committed.
