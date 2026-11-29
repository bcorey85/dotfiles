# Acceptance criteria

- **AC1** — In a repo whose push state is changed, worktree B with its own older review record commits only notes-path files on top of its upstream and pushes; the gate allows it. (Phase 1)
- **AC2** — In the same repo, worktree B commits a code change and pushes; the gate denies it. (Phase 1)
- **AC3** — The notes list comes from the push target's upstream tree: a push that adds an entry and a file only that entry covers is denied. (Phase 1)
- **AC4** — Every commit in the push is judged: a code commit later reverted, beside a notes commit, is denied. (Phase 1)
- **AC5** — A push whose folder the gate cannot read keeps today's check, and its denial says so, names the folder judged and gives the literal-path form. (Phase 1)
- **AC6** — A push with no resolvable target, a merge commit in the range, a git failure, or another step in the command keeps today's check. (Phase 1)
- **AC7** — `bash tests/run.sh` passes.
