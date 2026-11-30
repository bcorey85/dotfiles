# Research Questions

1. What does `land_lane.py` do today? Trace its flow from argument parsing through base merge, suite rerun, and exit, and list the checks, receipts, and stop reasons it produces.
2. How are the full-check result and its receipt recorded and validated (`review/full_check.py`, `lib/full_check_receipt.py`, `suite_receipt.py`), and how does a caller learn whether the suite passed on a given tree?
3. How does `/verify-branch` record that it is done (`verify-log`, `review/verify_common.py` `branch_review_covers`), and where is that saved context stored and read?
4. What is a change file in this repo, where do change files live, and what kind fields does each carry? Which scripts read or check them?
5. How do rule-meter counts in a Result section and the rule-anchor check work today? Which scripts implement them, what do they take as input, and what do they print and exit with?
6. How do `bash-safety-gate`, `git-discipline-gate`, and the write/edit gate decide on a `git push` to master or a merge into master? What do they allow or deny, and how do they identify the caller?
7. Which files are protected by existing gates or rules (`settings.json`, `CLAUDE.md` files, `orchestration.md`, the safety gate scripts)? Where is that list defined, and what helpers read it?
8. How do `pull_keep_index.py` and the push step work, and where do lane-merge and push flows (herdr-lane-resume `--close`, handback, `suite_receipt.py check`) currently call them?
9. What error-handling, exit-code, and `check`-command conventions do toolkit scripts follow, and which shared `lib/` modules cover git calls, state writes, and ledger access?
10. What test patterns exist in `tests/scripts/` for `land_lane` and for the gates, including fixtures that build temporary git repos, and how are paths resolved via `toolkit_paths.py`?
11. Where do the user-approval step for dotfiles commits and the global and agent-evals CLAUDE.md rules appear in the repo's rules, skills, and docs (including `docs/glossary.md`)?

## Exploration Map

- `claude/.claude/scripts/` — land-lane helper, review, code, tools, and lib modules
- `claude/.claude/scripts/gates/` and the top-level security hooks — push and merge gating
- `claude/.claude/scripts/lib/` — shared receipts, git, shell-parsing, and path helpers
- `claude/.claude/skills/` — verify-branch and related skills
- `claude/.claude/settings.json` — hook wiring and permissions
- `tests/scripts/` — existing script and gate tests, `toolkit_paths.py`
- `docs/` — glossary, toolkit script rules, plan and change-file formats
- `scripts/.local/bin/` — lane helper commands (herdr-lane-resume, herdr-worktree-prune)
