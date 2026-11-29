# Research Questions

1. How is plan text parsed and represented? Trace how `lib/plan_format.py` reads phases, Changes Required entries, file lists and Automated Verification items, and which structures it returns to callers.
2. What does `plan_check.py` do today? List its verbs, the checks `check` runs, how each failure is reported (file, line, expected form), and its exit codes.
3. How does `coder_packet.split_named_paths` work? Describe how it finds a phase's backticked paths, how it decides a path is existing or new, and where it is called.
4. How do plans mark a Changes Required entry as new versus existing, and what shapes of that marking appear in real plans and in test fixtures?
5. How are Automated Verification items written in existing plans, including negated `! rg` commands, and does any code already run or interpret those commands against a tree?
6. How do existing toolkit scripts search a repo or a base tree (rg or git calls, base tree resolution, untracked files), and which shared modules under `lib/` own that, such as `lib/shell_command.py`, `lib/check_scope.py` and `lib/merge_free_base.py`?
7. How does existing code find importers or references of a symbol, or extract the symbols a diff or plan entry deletes, renames or changes? Where does that logic live?
8. What do the plan-reviewer agent and its skill instructions currently tell the reviewer to do about path existence lookups, ban-grep runs and importer sweeps, and which toolkit files consume those instructions?
9. What test patterns exist for `plan_check.py` under `tests/scripts/`? Describe the fixtures, how plan files are built, how the script path is set, and how the `REAL_PLANS` sweep works.
10. How does `plan_check.py` handle errors and unparseable input, and what are the size and structure of the script and its neighbouring modules (line counts, split by concern)?

## Exploration Map

- `claude/.claude/scripts/code/` — plan_check.py, coder_packet and related plan and coder helpers
- `claude/.claude/scripts/lib/` — plan_format.py, shell and check-scope modules, shared search and tree helpers
- `claude/.claude/agents/` — plan-reviewer instructions
- `claude/.claude/skills/` — skills that write or check plans
- `tests/scripts/` — plan_check tests, fixtures, toolkit_paths.py
- `docs/plans/` — real plan shapes for Automated Verification and Changes Required
