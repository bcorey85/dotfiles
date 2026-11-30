# Acceptance Criteria — plan-check-tree-1129

> Written before implementation. The closing Verify phase reconciles these
> against the test suite.

- **AC1** — `plan_check.py check` runs each `! rg` item of Automated Verification on the base tree and fails when a hit lands in a file no phase lists. A test fails on a plan shaped like row 67.
- **AC2** — `plan_check.py check` fails on a plan that marks a backticked path new when that path exists in the base tree. A test pins the case, shaped on row 36. (Narrowed from the ticket's wording by decision 5: the absent-path half and the row 10 test are cut.)
- **AC3** — `plan_check.py check` greps the repo for each symbol a phase's Changes Required entry deletes, renames or re-signs, and fails when an importer sits outside every file that phase lists. A test fails on a plan shaped like row 39 and passes once the importer joins the list.
- **AC4** — A ban item whose only surviving hits are in files some phase lists passes the check.
- **AC5** — Only an item written as a literal `! rg ...` in an open, non-closing phase is run; worded bans and closing-phase items never fail the plan.
- **AC6** — A ban item that uses a program-running option (a preprocessor, a hostname command, compressed-file search), a shell operator, an expansion or a path outside the tree is printed as not run and does not fail the plan.
- **AC7** — Running the check starts no program a plan names except `rg`, never writes into the repo, and leaves no temporary copy behind.
- **AC8** — A plan with a hit on a path marked new that is absent from the base tree, or marked with a looser form (dash then new, `(create`), still passes.
- **AC9** — An importer in a file that the same phase or an earlier phase lists does not fail; an importer listed only by a later phase still fails. A test pins both orders.
- **AC10** — A symbol the entry does not define in its own files, or that appears in a list followed by `where`, `if`, `import` or `from`, is not checked for importers.
- **AC11** — Importers are found in Python, TypeScript/JavaScript (import and export-from) and Rust `use` statements; an importer under `docs/` is ignored.
- **AC12** — When the base commit cannot be read (root commit, shallow clone, no commit), when `rg` is missing, or when the base tree cannot be copied, the check prints one line starting with the plan's path that says what was not read and why, and the exit code does not change.
- **AC13** — The base tree is the parent of the commit that first added the plan; an uncommitted plan, or one outside the repo, uses HEAD; a later edit of the plan gives the same answer; the message names the commit.
- **AC14** — Every failure row starts with `<plan path>:<line>: ` and names the command or symbol, the files, and how to fix it.
- **AC15** — A `**Files**:` entry wrapped over several lines lists every path on the wrapped lines, so a ban hit or importer in a later-wrapped file does not fail the plan; folder and glob entries list the files below them.

## Manual only

- **AC17** — The plan-reviewer and CLAUDE.md are left unedited (decisions' constraint).
  Reviewing the diff for those files is a human read; no test observes an absent edit.
- **AC16** — Plans that passed `plan_check.py check` before this change still pass, except those with a true ban hit, marked-new existing path or outside importer; the real-plan sweep reports parsed N of M.
  The real plans are outside the repo; no committed test reads them.
