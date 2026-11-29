DUCK     Phase 2: adds `plan_named_path_check.py`. It fails an open phase's `(new` path that exists in the base tree, unless an earlier phase's File entries name that path. One wiring line in `plan_check.py`.
DUCK     Phase 3: moves the declaration tables from `stale_prose.py` to `lib/declared_names.py`, adds a Python/JS/Rust import-statement reader, then fails when a base-tree file outside this and earlier phases' listings imports a symbol the entry deletes, renames or re-signs.
DUCK     Phase 4: runs `/close-branch` and writes evidence lines into spec.md.
(Phases 0 and 1 were read only for their contracts.)

BLOCKER  Header / Decision 5 (AC2)  The plan fails its own write-time check: the ruling that cuts half of ticket criterion 2 is not where the reader looks.
         Evidence: ran `python3 claude/.claude/scripts/code/plan_check.py check docs/plans/plan-check-tree-1129/spec.md`, with and without `--final`. Both print the same single row: "ticket criterion 2 reads ... no AC in the criteria file carries this wording and no sign-off or ruling names it. Copy it verbatim into one AC, or add a line under `## Plan Deviations` that holds `ruling` and names `Ticket #2`, with who and when". `plan_check.py owner` gives `session`. The ruling is in 03-decisions.md:51 (agent-evals-c3-owner, 2026-11-29) but does not say `Ticket #2`. `plan_format.ac_drift_failures` reads only the criteria file and the spec's `## Plan Deviations`, a section the spec does not have.
         Reading: eng-spec `7-handoff.md:7` runs `check --final` first, so the plan cannot be handed off as written. This phase set edits that same command, and its Agent-run sweep would show this plan failing. The cut itself is ruled. Only its recording is missing.
         Evidence-class: exercised (command above; `claude/.claude/scripts/lib/plan_format.py`, `ac_drift_failures`)

GAP      Phase 2 §1 vs Edge Cases  The same case has opposite outcomes.
         Evidence: Phase 2 §1: "is a failure, unless a phase earlier in Phase Status order names it (`listing_names`): an uncommitted plan is compared with HEAD, which holds what earlier phases landed." Phase 2 tests: "a mark on a path an earlier phase names exits 0". Decision 14: "a path marked new that an earlier phase names is not flagged." Edge Cases: "An open phase that marks new a path an earlier phase already landed does fail. Commit the plan first."
         Reading: one coder keeps the exemption; another honours the edge case and drops or limits it for done phases. The edge-case line holds only for a landed path that no earlier phase lists, and it does not say so. Phase 2 and its test outnumber it, so the likely guess is right.

GAP      Phase 3 §2/§3, importer match  Matching on the module's last segment or stem fails a sound plan when two folders hold the same stem and the same symbol.
         Evidence: "a statement whose `names` hold the symbol and whose `modules` hold `module_stem` of a defining file". For JS, modules is only "the last segment of the spec". For Python it is any "components of `module`". Constraints: "A check that fails a sound plan is worse than a miss."
         Reading: a phase deletes `EventStreamRenderer` from `backend/bookmarks/views.py`. A base file with `from chat.views import EventStreamRenderer` has `views` among its components, so it is reported as an importer of the bookmarks file. The only way to clear the row is to list an unrelated file. The listed exit-0 regressions ("a local copy of the same name; a same-named import from another module") do not name the same-stem module, so a suite passes without covering it. The plan neither accepts this false hit nor narrows it, although a relative JS spec or extra Python package components would tell the two files apart.
         Enumerated: scratch script over `git ls-files '*.ts' '*.tsx' '*.py'` of every `~/dev/*` repo, counting exported or top-level (symbol, stem) pairs declared in 2 or more files -> 15 (llm-verifier-playground 13 of 2448 pairs, tldr 2 of 197). These are collisions, not proven false rows; I did not count importers of each.

GAP      Phase 3 (shape)  The phase is past 10 files with no `— atomic:` reason.
         Evidence: Phase Status line: "Phase 3: An importer outside the file list fails the plan (risk: low)". `grep -n atomic spec.md` hits only line 18 (Phase 0). The phase moves a table out of a shipped script, adds a standalone parser with its own tests, and adds the check.
         Reading: §1 (declared names move) and §2 (import statements) are each testable alone. Either split them off or state the reason.
         Enumerated: distinct entries in Phase 3's **Files** lines -> 12 files plus the generated `docs/changes/` pages (declared_names, stale_prose, test_stale_prose, test_declared_names, import_statements, plan_importer_check, plan_check, test_import_statements, test_plan_importer_check, test_plan_check, lint.sh, change note)

GAP      Phases 2 and 3, Agent-run sweep box  The only owner of AC16 has no failing outcome, and its working directory is unstated.
         Evidence: "the check over every real plan; report parsed N of M, each failure row ruled true or false." AC16 requires that passing plans "still pass, except those with a true ban hit, marked-new existing path or outside importer". `check_plan` uses `script_utils.repo_root(os.getcwd())`, and AC13 makes a plan outside that repo use HEAD.
         Reading: a run with false rows satisfies the box once they are reported as false. Also, a coder who sweeps `~/dev/*/docs/plans` from this repo compares those plans with the dotfiles HEAD: few marks or symbols can hit, so the sweep is clean for the wrong reason. A coder who runs each check from the plan's own repo gets the real result. State "zero false rows" and "run from each plan's own repo".
         Enumerated: `grep -n "Agent-run.*real plan" spec.md` -> 3 (lines 344, 383, 467; 344 is Phase 1, in the other shard)

NIT      Phase 3 §3 verbs  `delete(s|d)`, `remove(s|d)`, `rename(s|d)`, `drop(s|ped)`, `re-sign(s|ed)` and `change(s|d)` read literally as a regex drop the bare verb, which Decision 6 and a "Delete `x`" entry use. The optional `?` is meant. Say so. `dropping`, `re-signing` and `changing` are missing while `deleting`, `removing` and `renaming` are present.

NIT      Phase 2 §1, Phase 3 §3 vs Phase 0 §4  "equal to a path in `base.files()`" and "`entry_tree_paths(entry, base paths)`" treat the result as paths. Phase 0 says `files()` is `list_files(...)`, a list of `TreeFile(mode, oid, path)`. Phase 3 also calls `read_blobs(root, ...)` and `files_naming(root, commit, ...)`, but `importer_rows(plan_lines, plan, plan_path, base)` gets no root and `PlanBase` declares no repo attribute or path accessor.

NIT      Phase 3 §2 Python  `from . import x` has `module` None, so "components of `module`" is empty and a symbol defined in a package's `__init__.py` is missed for sibling importers. Dynamic JS `import()` is missed too. Neither is in "Accepted misses exit 0".

NIT      Phase 3 §2 JS  `import ... from '<spec>'` scanned multi-line can run from a side-effect `import './a.css'` into the next statement and give the wrong line. Say a statement stops at its own quoted spec.

NIT      Phase 2 Success Criteria  Phase 2 edits `tests/lint.sh` but, unlike Phase 3, does not run `test_lint_script.py`.

Settled claims with no finding:
- `plan_format.py` is 1851 lines.
- `FILE_ENTRY`, `file_entry_paths`, `_collect_entry_paths`, `required_structure`, `PATH_IN_BACKTICKS`, `TOP_LEVEL_BULLET`, `automated_verification_rows` and `parse_plan_with_closing_phases` exist there.
- Every Phase 3 §1 table and `declared_names` is in `stale_prose.py`, and no other file uses them. `test_stale_prose.py:667` is the only direct `declared_names` test. `stale_prose.py:284` also reads `DECLARATION_PATTERNS`, which the planned import must cover.
- `code_text.imported_names` exists. `codeFlowFiles` is at `tests/lint.sh:22`. The existing test files named in Phases 2 and 3 that I looked up exist (`test_plan_check`, `test_stale_prose`, `test_spec_ac_check`, `test_plan_finalization_checks`, `test_verify_prep_shared_rules`, `test_toml_file`, `test_lint_script`), and `test_toml_file.py:131` holds the 3.10 import rule.
- `docs/changes/` and its notes folder exist. The close-pass Phase Status title matches `closing-phases.md`. The escape rows 36, 39 and 45 fit the planned test shapes.
- Not settled here: External Contracts versions and behaviors.

VERDICT: NEEDS CHANGES (1 blocker, 4 gap)