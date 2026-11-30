## Branch recap: plan-check-tree-1129 on weekend-toolkit-fixes-v3

`plan_check.py check` reads the plan's base tree. It fails a plan whose ban grep hits an unlisted file, that marks an existing path new, or that breaks an importer outside its file list. v3 also carries other merged work, which this recap leaves out.

### Change map
Run `git diff --stat` against the plan's base. The product files are `plan_ban_check.py`, `plan_named_path_check.py`, `plan_importer_check.py`, `plan_base.py`, `plan_check.py`, `plan_file_entries.py`, `git_tree_files.py`, `declared_names.py`, `import_statements.py`, `rg_arguments.py`, `code_text.py`.

### Close pass
- Fix-diff gate: PASS WITH WARNINGS, 385 targeted tests, 0 failed. It did not read every file: decision 36 lists those left out.
- Branch review on `87006111c`: PASS, no finding. One low finding, the redundant assertion, is an open ask for the user (decision 37: keep it, as recommended).
- Phase 1's closing review was denied and never run (decision 20). A test edit was denied and dropped (decision 30).

### Criteria changes (session rulings, none the user's)
- Ticket #2: the absent-path half and its row 10 test are cut (decision 5).
- AC15: covers wrapped File lines, not wrapped bullets (decision 34).
- AC16 and the four corpus rows: overridden on one measured run of 100 plans; its hash could not be confirmed (decision 35).

### Known limits
A sound plan can fail: an unread second file on a bullet, a lone `*` on a File line, a brace list, or import text inside the three shapes of decision 32. An unread second file that declares the symbol silences the importer check.

### Concentration
Largest module `claude/.claude/scripts/lib` 1026 added lines (trigger 100), branch 1734 (trigger 300), counted before the close pass fixes.

### Deferred findings
`ledger_deferred.py` printed its header and no row.

### Companion branches
none

### Smoke-test checklist
Run in a scratch repo with a committed tree; the plan file is uncommitted, so the base is HEAD.
- [ ] Ticket #1: commit `src/a.py` holding `old_name`. In an open phase, list another file and add the item `! rg old_name src`. `plan_check.py check <plan>` exits 1 and its row names `src/a.py`. Add `src/a.py` to the phase's Files: the row is gone.
- [ ] Ticket #2 (marked-new half): mark the existing `src/a.py` `(new)` in a File entry. The check fails and names the path. Mark an absent path: no row.
- [ ] Ticket #3: commit `src/b.py` that imports `old_name` from `src/a.py`. In a phase that lists only `src/a.py`, write that it deletes `old_name`. The check fails and names `src/b.py`. List `src/b.py`: the row is gone.
- [ ] AC17: read `git diff` of `agents/plan-reviewer.md` and each CLAUDE.md. Any edit there comes from a merged branch, not from this plan.

### Open items
- The user's ruling on the redundant assertion.
- The smoke checklist and AC17 are the user's.
- `adr: no PR yet`.

### Still unstaged
none
