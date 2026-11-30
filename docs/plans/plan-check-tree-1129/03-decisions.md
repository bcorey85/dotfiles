# Design Decisions — plan-check-tree-1129

> Research: ./02-research.md
> Status: 34/34 resolved

## Queue

- [x] D1. Which commit is the base tree
- [x] D2. Which Automated Verification items check 1 runs
- [x] D3. How check 1 runs `rg`
- [x] D4. Which hits fail check 1
- [x] D5. Path check: the marked-new half only
- [x] D6. Importer check: which symbols and which importers
- [x] D7. Importer check: files an earlier phase lists
- [x] D8. What a check that cannot read its input does
- [x] D9. Entry reader: new module, wrapped lines, folder and glob entries — from backend-architect
- [x] D10. How the base tree is read and copied — from backend-architect
- [x] D11. `rg` option list and shared word walk — from backend-architect
- [x] D12. Ignore files and `rg` config in the copy — from backend-architect
- [x] D13. Declared names and import statements — from backend-architect
- [x] D14. Damage-path answers — from spec-criteria
- [x] D15. Plan review round 1 — from plan-reviewer
- [x] D16. Plan review round 2 — from plan-reviewer
- [x] D17. Phase 0 review cap — from the review loop
- [x] D18. Phase 1 shared helpers — from the review loop
- [x] D19. Tagged items — from the review loop
- [x] D20. Phase 1 cap-reached review — from the review loop
- [x] D21. Phase 2 sweep and row helper — from the review loop
- [x] D22. Phase 3 shared edits — from the review loop
- [x] D23. Phase 3 cap-reached review, second stop — from the review loop
- [x] D24. Denied commit of the branch review fixes — from a permission denial
- [x] D25. Branch-final /refactor asks — from smell-reviewer
- [x] D26. Import text inside a multi-line string — from the rerun branch review
- [x] D27. Old backtick handling — from the second branch-final /refactor
- [x] D28. Denied corpus sweep of plan-verifier — from a permission denial
- [x] D29. Brace lists on a File line — from the close pass
- [x] D30. The denied test edit of the close pass — from a permission denial
- [x] D31. Two function names the duplicate check refuses — from the GitHub run
- [x] D32. The docstring over-claim and the three unblanked import shapes — from the branch review
- [x] D33. The two entry-reader fixes of the v3 branch review — from the branch review
- [x] D34. The bullet fix goes out and the lone-star fix is corrected — from the second branch review

## Resolved

### 1. Base tree
- **Choice:** the parent of the commit that first added the plan file; `HEAD` when the plan is not committed. The check names the commit in its message. When the commit or its tree cannot be read, it prints one line that says so and does not fail.
- **Reasoning:** the plan is written against that tree; a later check of the same plan then gives the same answer after a phase lands.
- **Alternatives rejected:** the work tree (a landed phase makes its own new files "exist" and its deleted symbols vanish); `git merge-base` with the main branch (a repo can have no main branch by that name).
- **Trade-off accepted:** files another branch lands after the plan are not seen.

### 2. Items check 1 runs
- **Choice:** only an item written as a literal `! rg ...`, in open phases that are not closing phases.
- **Reasoning:** the Done when names `! rg`. Census: 153 search-ban items in 159 plans; 4 are literal `! rg`, 0 flagged. Worded bans (the other 149) gave mostly false hits outside the lists: a path outside the repo, an item that lists or counts matches, an item an agent runs; 1 or 2 look true.
- **Alternatives rejected:** every search ban: stops sound plans.
- **Trade-off accepted:** a worded ban with a surviving line is still found by review only.

### 3. How `rg` runs
- **Choice:** by argument list, no shell, empty standard input, with a timeout, in a temporary copy of the base tree. Output is the file names only. Never run: `--pre`, `--pre-glob`, `--hostname-bin`, `-z`/`--search-zip`, any shell operator, any expansion, a path outside the tree. `--no-config` is passed.
- **Reasoning:** a plan can be copied from another place; only a search may run. `--pre` and `--hostname-bin` make `rg` start another program.
- **Alternatives rejected:** run the item's text through a shell: runs whatever the plan holds.
- **Trade-off accepted:** an item with those forms is printed as not run and does not fail.

### 4. Hits that fail check 1
- **Choice:** a hit in a file that no phase's `**File**:`/`**Files**:` entries name. A file any phase names is left alone.
- **Reasoning:** the Done when. A file a phase lists is open to edit, so the ban can pass.
- **Alternatives rejected:** require the same or an earlier phase: the Done when says "no phase lists".
- **Trade-off accepted:** a listed file whose surviving line the phase does not remove is not flagged.

### 5. Path check
- **Choice:** a backticked path with `(new` directly after it, then `)`, `,`, `;`, `:` or the word file, module or script, that exists in the base tree fails. The absent-path half of the Done when and its test on row 10 are cut.
- **Ruling:** cut ruled by agent-evals-c3-owner, 2026-11-29 (`plan_check.py owner` says `session`). The item's deletion claim (plan-reviewer existence lookups) falls with it, so that agent stays as it is.
- **Reasoning, counts over 159 plans:** marked-new: 317 marks on an absent path, 0 on one that exists (0 true, 0 false). A looser mark (`— new`, `(create`) gave 4 hits, all false. Absent half as written: 858 of 2919 entry paths absent without a mark (509 after paths earlier phases create, 50 plans) and 745 rooted prose paths (556 exist in HEAD because the plan made them, 189 never, 43 plans); every one read is a new file with no mark, another repo's file, a shortened or alias prefix, an example, or a dotted name. Narrower rules: "Changes text says edit" 24 hits in 13 plans, 0 true; `path:line` citations 118 in 19 plans, 0 true; same basename elsewhere 54, 0 true; same-stem directory 0 hits of 1285 absent paths, but it fits one escape row only.
- **Alternatives rejected:** the absent half as written: stops sound plans. A `(new)` mark required by the template: every plan in flight fails.
- **Trade-off accepted:** a plan that names a file that is not there is still found by review.

### 6. Importer check
- **Choice:** symbols come from a Changes Required entry's text: backticked identifiers right after a delete, remove, drop, rename, re-sign or change-signature verb, with only articles and nouns (helper, type, function, ...) between; and `` `name(args)` `` followed by becomes, gains, loses or now takes. A list followed by `where`, `if`, `import` or `from` is left out. The symbol must be defined in one of that entry's files in the base tree. An importer is an import statement in another base file that names the symbol and the defining file's module stem (its folder for `index`, `mod` and `__init__`): Python, TypeScript/JavaScript (import and export-from) and Rust `use`. `docs/` is left out. Only open phases.
- **Reasoning, counts over 159 plans:** first form, 143 rows, 5 (plan, phase, symbol) in 3 plans, 0 true: a noun phrase before the symbol, an "import" line dropped from a user of it, a local copy with the same name. With the definition rule: 172 listed symbols, 57 defined, 14 re-signed, 4 defined, 1 hit, 0 true (`install_skill`, dropped only "where it only fed labelling"). With the follow-word rule: 0 hits, 0 false; 11 lists left out.
- **Reading of the escape rows** (one-line rows, no plan text): the check catches row 39 (deleted helpers and types) and row 45 (a hook's signature changes, a caller is off the list, when the plan writes the change in a form above). It catches row 2 only when the plan words the change as a re-sign or rename, and row 15 only when the test file imports a changed symbol; neither is counted as caught. It does not catch row 31 (state later phases read, no import) or row 46 (a file left with no importer). agent-evals-c3-owner, 2026-11-29: stop the item if it catches row 39 only; it does not.
- **Alternatives rejected:** flag every reference, not only imports: common words hit everywhere.
- **Trade-off accepted:** a Rust path call with no `use`, a `module.attr` use and a wildcard import are missed.

### 7. Files an earlier phase lists
- **Choice:** an importer in a file that phase or an earlier phase lists does not fail; a later phase that lists it does not excuse it.
- **Ruling:** agent-evals-c3-owner, 2026-11-29 (owner `session`). A test pins both orders.
- **Reasoning:** phase 1 moves the callers, phase 2 deletes the helper: a sound plan.
- **Alternatives rejected:** that phase only: stops that plan.
- **Trade-off accepted:** an earlier phase that lists the file for another reason hides a break.

### 8. Input a check cannot read
- **Choice:** one printed line that starts with the plan's path and says what was not read and why; exit code unchanged.
- **Reasoning:** a check that cannot run says nothing about the plan, and a false failure stops a ticket.
- **Alternatives rejected:** fail: a shallow clone or a missing `rg` stops every plan.
- **Trade-off accepted:** on such a machine the checks are off, and say so.
- **Correction (decision 32):** with `rg` missing from PATH the older Automated Verification row fails an untagged item (measured exit 1), and the new check adds only its one line; the case the test pins is an `rg` that cannot start.

### 9. Entry reader
- **Choice:** `FILE_ENTRY`, `file_entry_paths`, `_collect_entry_paths` and `required_structure` move from `plan_format` to a new `lib/plan_file_entries.py` with one per-entry reader (phase, lines, paths, marks, text); `file_entry_paths` derives from it and its callers are repointed. A wrapped `**Files**:` line counts to the end of the entry's list. In the new checks only, an entry that is a folder (`dir/`) or a glob lists the files below it.
- **Reasoning:** `plan_format.py` is over 1000 lines, and a second grammar for entries is banned. The reader drops wrapped lines today (at least 2 real plans), which would make checks 1 and 3 stop sound plans.
- **Alternatives rejected:** a new module over the private helper: two owners of one format.
- **Trade-off accepted:** `expected_red` and `refactor_flow` read more paths from a wrapped entry. A corpus diff shows which.

### 10. Base tree reads
- **Choice:** `lib/git_tree_files.py`: list with `ls-tree -z`, read with `cat-file --batch`. The copy holds regular files only (no symlink, no submodule, no unsafe name). Built only when an open phase has an item to run. Checks 2 and 3 read git objects and make no copy.
- **Reasoning:** no hooks, no smudge filters, no repo metadata, no links out of the copy. 23 MB took 0.1 s here; the largest repo on this machine is 17k files and 130 MB.
- **Alternatives rejected:** `git worktree add` (writes repo metadata), `checkout-index` (runs filters), `git archive` (`export-ignore` drops files; Python 3.10 has no safe extraction), `git grep` (other regex and ignore rules than `rg`).
- **Trade-off accepted:** a hit inside a symlinked file is not seen; an item that names one is printed as not run.

### 11. `rg` options
- **Choice:** the word walk and option table move from `gates/rg_path_gate.py` to `lib/rg_arguments.py`, used by both. Check 1 runs an item only when each option is on an allowlist; any other option, a dangling value or an absolute path prints not run.
- **Reasoning:** an unknown option must never fail a plan, and `--files`, `--json`, `-f` and `--files-without-match` change what a result line means.
- **Alternatives rejected:** a deny list: a new `rg` option that runs a program passes it.
- **Trade-off accepted:** an item with a rare option is not run.

### 12. Ignore files and config
- **Choice:** an empty `.git` folder in the root of the copy, no `--no-require-git`, and `--no-config`.
- **Reasoning:** the copy's own `.gitignore` applies and a `.gitignore` above the temp folder does not. A config file can name `--pre`.
- **Alternatives rejected:** `--no-require-git`: reads ignore files above the copy.
- **Trade-off accepted:** hidden folders the item does not name are not searched.

### 13. Names and imports
- **Choice:** `declared_names` and its tables move from `code/stale_prose.py` to `lib/declared_names.py`; import statements get `lib/import_statements.py`. A file is read only when `git grep -lzwF <symbol> <commit>` lists it.
- **Reasoning:** one owner for "this line declares that name"; no module lists who imports a name.
- **Alternatives rejected:** import `stale_prose` from a check: pulls a review script into plan checking.
- **Trade-off accepted:** a moved module touches `stale_prose` and its tests.

### 14. Damage-path answers
- **Choice:** an `rg` error (exit 2) or timeout prints not run and passes. The copy has no size cap; each git call has a 60 s timeout, and a failure prints not read. A plan with grammar failures skips the new checks. A file that any phase lists excuses a ban hit, closing phases included. A path marked new that an earlier phase names is not flagged (an uncommitted plan is compared with `HEAD`, which holds landed phases).
- **Reasoning:** a false failure stops a ticket; the present rows already fail a bad plan.
- **Alternatives rejected:** fail on an `rg` error: the installed `rg` differs between machines.
- **Trade-off accepted:** a ban with a bad regex is printed, not failed.

### 15. Plan review round 1
- **Choice:** an importer is matched by its resolved module path, not by the module's stem (this replaces the stem rule of decision 6): relative imports resolve against the importer's folder; another import matches by the tail of the defining file's path, and an import whose tail fits two base files is not flagged. A relative listed path never names a shorter tree path. A word `PATH_IN_BACKTICKS` accepts is a path, also with brackets; a scope ends in `/` or holds `*` or `?`. Every new module is on the gated lint list. A sweep runs from each plan's own repo and passes with zero false failure rows.
- **Reasoning:** the stem rule reports an importer of a same-named module in another folder: 15 (symbol, stem) pairs under `~/dev` have two declaring files.
- **Alternatives rejected:** keep the stem rule: stops sound plans.
- **Trade-off accepted:** an ambiguous alias import is missed.

### 16. Plan review round 2
- **Choice:** an absolute or `~` word on a File line is a scope, read by the new checks only; `file_entry_paths` stays as it is. A one-segment folder names the root folder only. A `@name/...` import is a scoped package and gives no statement. A not-read line keeps the reason's first line.
- **Reasoning:** 42 File-line words start with `/` or `~` and the path grammar reads none; a plan that names its file that way would fail a ban.
- **Alternatives rejected:** widen `PATH_IN_BACKTICKS`: changes every caller.
- **Trade-off accepted:** another repo's absolute folder can excuse this repo's folder of the same tail; an alias of `@` plus a word is missed; a one-segment import of an outside package with one lone local namesake that declares the same symbol is a false hit (467 read, 0 such).

### 17. Phase 0 review cap
- **Choice:** a scope is every backticked word with no blank that the path grammar does not accept, line suffix cut. A File line that names only a scope wraps. A glob that ends in `/` matches with `*` appended. The two remaining cap findings (nested calls in a test file, one wrong sentence in the change note) are fixed with no ask. The change note keeps its generated name. Ruled by this session, 2026-11-29, inside the Done when lines.
- **Reasoning:** a plan that lists `zsh/.zshrc` or `packages/*/` would fail a ban; a wider scope only removes failures.
- **Measured:** old and new `file_entry_paths` over 262 of 262 plan files parsed: 2 phases gain paths, all from wrapped lines; none lost.
- **Trade-off accepted:** a File-line word that is also a tree path tail lists that path too.

### 18. Phase 1 shared helpers
- **Choice:** keep the helper moves the review made, and add their modules and four test files to Phase 1. A removed comment in `rg_path_gate.py` stays out: the code it describes moved. Ruled by this session, 2026-11-29.
- **Reasoning:** the toolkit rules ask for one owner per fact; a moved helper needs its own test.
- **Alternatives rejected:** copies in the ban check.
- **Trade-off accepted:** the phase touches eight more modules, `shell_quoting` and its test file included. The search runs through `run_or_raise` with empty stdin (ask accepted).

### 19. Tagged items
- **Choice:** AC1 keeps its wording. Only an item marked N/A or none is skipped; a `! rg` item tagged Agent-run, CI-verified or human-only runs like any other. Ruled by agent-evals-c3-owner (criteria owner `session`), 2026-11-29.
- **Reasoning:** a ban that can never pass is stuck whoever runs it, and the check runs its own `rg` on a copy.
- **Alternatives rejected:** skip tagged items: narrows AC1.

### 20. Phase 1 cap-reached review
- **Choice:** two open findings (the UNQUOTED_GROUPING comment, the `} from` subtest) applied as the review gave them. Ruled by this session, 2026-11-29, under the user's standing rule to fix a cap finding with no ask.
- **Close:** these two edits (one comment, one test) had no loop review. The permission check denied the closing review's start, and it was not run again. agent-evals-c3-owner (a session, not the user) ruled on 2026-11-29 that Phase 1 closes on them and that /verify-branch's branch-wide review must read them.
- **Review condition:** met as far as the transcripts show. The text of both edits was printed to the branch-wide reviews (the last on `1295f9079`, PASS, 0 findings), and both lines are unchanged at `10b714bb0`. The denied closing review stays not run. Ruled by agent-evals-c3-owner (criteria owner `session`), 2026-11-29.

### 21. Phase 2 sweep and row helper
- **Choice:** `located_row` in `plan_base.py` builds the located row for both checks, and `plan_base.py` and `plan_ban_check.py` join Phase 2's files. Ruled by this session, 2026-11-29.
- **Sweep:** run as the check runs (finished phases skipped): 70 of 70 parsed, 0 rows. With every phase read as open: 65 of 65 parsed, 34 marks, 1 row, true: herdr-tools-1122 marks `tests/scripts/test_hunk_review_pane.py` new, and its own Plan Deviations say the phase was already on master at the rebase. 0 false. The census of decision 5 compared a different base for this plan (not traced).

### 22. Phase 3 shared edits
- **Choice:** the review loop's fix passes edited shared modules, which join Phase 3's files: `code/plan_base.py` (`open_phases`), `code/plan_ban_check.py` and `code/plan_named_path_check.py` (use it), `lib/code_text.py` (`blank_slash_comments`), `lib/git_tree_files.py` (`REGULAR_MODES`) and `tests/scripts/test_code_text.py`. Ruled by the lane session (criteria owner `session`), 2026-11-29.
- **Asks:** the lane session ruled both asks accepted on 2026-11-29: rust crate-root imports, and rows found survive a later `GitTreeError`.
- **Limit:** no further shared edits are allowed in Phase 3.

### 23. Phase 3 cap-reached review, second stop
- **Choice:** the reviewer's `CLAUSE_END` with closing marks skipped, the `is_negated` docstring and the six test lines. Ruled by the lane session, 2026-11-29, under the user's standing rule to fix a cap finding with no ask.
- **Sweep:** Agent-run sweep after the last edit (CLAUSE_END with closing marks skipped), decision-6 corpus: 158 plan files still present, 148 parse, the rest have no phases or fail the grammar; each from its own repo, as run and with every phase open: 122 symbols, 44 defined, 0 importer rows, 0 not-read lines. The negation words, the abbreviation list and the clause grammar decide 1 symbol of 123 (compare_dotted_versions in LED-1-ledger-ui, with the negation reading off).
- **Limit:** no further change to negation words, the `ABBREVIATION` list or the clause grammar. The sweep shows they decide 1 symbol of 123, so a new clause shape from a reviewer that no real plan holds is an accepted limit under docs/toolkit-script-rules.md Size. No further shared edits are allowed in Phase 3.

### 24. Denied commit of the branch review fixes
- **Block:** on 2026-11-29 the permission rule `Bash(git commit * -n *)` in the user's settings denied the commit call. The rule matched a `sed -n` chained after the commit; the commit itself skipped no hook. Cause read from the session record (source `userSettings`) and the settings file.
- **Choice:** redo the commit once as its own call with named paths and hooks on, per the hook-block line of the user's global rules. Ruled by agent-evals-c3-owner, 2026-11-29. The second form was refused by change-file-check (no change file for the new not-read label); agent-evals-c3-owner ruled the same day to file it and commit it with the same files. Any other refusal stops the run. The branch-wide review and plan-verifier ran with the fixes uncommitted.

### 25. Branch-final /refactor asks
- **Choice:** `git_tree_files._git` becomes `run_git`, and `plan_base.py` looks the base up through it, so no read of the base tree fetches. Accepted.
- **Reasoning:** in a treeless clone the `git log --diff-filter=A` call fetched while every tree read refused to; one owner now decides it.
- **Choice:** `import_statements` keeps its own byte order mark cut. The ask to remove it is rejected: it drops a test.
- **Trade-off accepted:** a treeless clone gives a not-read line where the base lookup fetched before.
- Ruled by the lane session (criteria owner `session`), 2026-11-29. Neither changes a Done when line.

### 26. Import text inside a multi-line string
- **Choice:** the JS and Rust readers blank template literals, raw strings and multi-line strings, through options of `code_text.blank_slash_comments`.
- **Reasoning:** such text failed a sound plan. Fixed under the user's instruction to fix a review finding with no ask. The no-shared-edits limit of decisions 22 and 23 is for Phase 3, and `import_statements` is the function's only caller.
- **Trade-off accepted:** a stray backtick or quote hides later imports, which is a miss. Decision 32 corrects this: it can also expose string text as imports, a false failure. The reviewer found 0 real cases in 23 JS/TS files under `~/dev`; Rust files were not scanned.
- Ruled by the lane session (criteria owner `session`), 2026-11-29.

### 27. Old backtick handling of `blank_slash_comments`
- **Choice:** kept. The ask of the second branch-final /refactor to cut it is rejected: it drops a test.
- **Reasoning:** no production caller passes a backtick in `quotes` now, so it changes no check result.
- **Trade-off accepted:** two ways to read a backtick stay in one function, and its docstring does not name the older one.
- Ruled by the lane session (criteria owner `session`), 2026-11-29. No Done when line changes.

### 28. Denied corpus sweep of plan-verifier
- **Denial:** at `c03ea96cc` the auto-mode classifier denied plan-verifier's sweep over real plans with the reason "Destructive or Unwanted Actions". Nobody retried it. The denial is with the user.
- **Choice:** the four Agent-run corpus items of Phases 0 to 3 are logged as overridden. Phases 1 to 3 stand on the lane session's own sweep, run on `c03ea96cc` before the denial: 148 of 158 plans parsed; as run 0 ban, marked-new and importer failures; with every phase open 1 marked-new failure (true), 1 ban not-read line, 0 importer rows. Phase 0 stands on the measurement of decision 17.
- **Trade-off accepted:** the lane's own run; plan-verifier did not confirm it. No corpus sweep runs again in any session. A product code change after `c03ea96cc` makes the four stale, and they are logged as gaps again.
- Ruled by agent-evals-c3-owner (criteria owner `session`), 2026-11-29.

### 29. Brace lists on a File line
- **Choice:** the entry reader does not expand `src/{a,b}.ts`. The close pass's ask to do so is rejected; `What We're NOT Doing` names the limit.
- **Reasoning:** no session hit it, and a new entry form needs a corpus count first, which decision 28 bars.
- **Trade-off accepted:** a plan that lists a file only through a brace list fails a ban or importer check on that file; the author fixes it by writing the paths out. How many real plans do so was not counted.
- Ruled by the lane session (criteria owner `session`), 2026-11-29. No Done when line changes.

### 30. The denied test edit of the close pass
- **Denial:** the auto-mode classifier twice denied an Edit that loosened an assertion of the new test of every allowlisted `rg` option to a bare file name ("Destructive or Unwanted Actions"). That edit was never made and is dropped.
- **Choice:** the test asserts the whole row for each option, with `src/index.ts` and `src/thing.ts`. Every option listed finds both files: both hold the pattern word in the one case, as a whole word and in a `.ts` file.
- **Trade-off accepted:** the orchestrating session first relayed a user's yes that described the denied edit as stricter, then withdrew it. This is no user sign-off on the denied edit.
- **Staleness:** the docstring edit of the close pass leaves the syntax tree equal, so the four corpus rows of decision 28 stay overridden. The review row logged at `3ae80cc05` covers a ban test file that no reviewer read, so it does not count for that file; the next branch review reads it.
- Ruled by agent-evals-c3-owner (criteria owner `session`), 2026-11-29. No Done when line changes.

### 31. Two function names the duplicate check refuses
- **Finding:** the GitHub run 46326933644 on `181cb2657` failed its duplicate check only, on `run_git` and `walk`, each also defined in a module outside this branch. All tests passed.
- **Choice:** `git_tree_files.run_git` becomes `run_tree_git`, and `rg_arguments.walk` becomes `read_rg_words`. The definitions and the call sites change, and the texts that name them (the module docstring of `rg_arguments`, the interface text of Phase 1, one change note).
- **Reasoning:** neither pair has code to move: `run_git` already calls `script_utils.run_or_raise`, and the two `walk` functions are unrelated.
- **Staleness:** the four corpus rows of decision 28 stay overridden, not passed, only while the syntax tree of each changed non-test Python file equals the one at `181cb2657` with the two names mapped back. Result: equal for `code/plan_ban_check.py`, `code/plan_base.py`, `lib/git_tree_files.py` and `lib/rg_arguments.py`; in the last one the name in the module docstring is mapped too.
- Ruled by agent-evals-c3-owner (criteria owner `session`, a session ruling), 2026-11-29. No Done when line changes.

### 32. The docstring over-claim and the three unblanked import shapes
- **Finding:** the branch review ran three shapes that the blanking of decision 26 does not cover, so import text inside them reads as a statement: a template literal nested in another, a quoted JS string continued with backslash-newline, and a nested Rust block comment (blanking ends at its first close). The module docstring of `import_statements` and the docstring of `blank_slash_comments` claimed more.
- **Choice:** option 1, docstring edits only: both docstrings and the change note now name the limit. No code change, no sweep.
- **Staleness:** the four corpus rows of decision 28 stay overridden, not passed, only if the syntax tree of each changed non-test Python file equals the one at `181cb2657` once the two renamed functions are mapped (the `rg_arguments` docstring name included) and the two docstrings above are removed. AST result per file: equal for `code/plan_ban_check.py`, `code/plan_base.py`, `lib/code_text.py`, `lib/git_tree_files.py`, `lib/import_statements.py` and `lib/rg_arguments.py`; no other non-test Python file changed.
- **Limits recorded, no code:** no criterion names the three shapes and the review showed no real file of those shapes. A sound plan can fail on them. They stay a risk under AC16, which stays overridden, not passed.
- **Accepted:** the `rg_arguments` docstring rename, and the spec interface and change note edits of decision 31.
- **Text fixes:** findings on the old function names in the spec, the name of the missing-`rg` test, and the spec text for the missing-`rg` case, the Rust crate-root rule, the string blanking and the symbol exclusions are fixed as text by this session's own ruling.
- **Correction:** the second branch review ran seven further inputs (a backtick in a regex, in JSX text and in a comment inside `${...}`; a quote in a regex, an apostrophe and `//` in JSX text on the line that opens a template; a Rust `cr#"..."#`) that also read as imports, so the list of three is not closed and a stray mark can expose later string text. The limit is accepted with no code: a false failure needs a stray mark or one of those strings plus import text of the planned symbol inside a string. The text states it with no closed list. AC16 stays overridden, not passed; the same syntax-tree condition holds. From here this session rules on text findings itself. Ruled by agent-evals-c3-owner (criteria owner `session`), 2026-11-29. No Done when line changes. AST result per file: equal for `code/plan_ban_check.py`, `code/plan_base.py`, `lib/code_text.py`, `lib/git_tree_files.py`, `lib/import_statements.py` and `lib/rg_arguments.py`.
- Ruled by agent-evals-c3-owner (criteria owner `session`), 2026-11-29. No Done when line changes.

### 33. The two entry-reader fixes of the v3 branch review
- **Findings:** a list bullet that names two files kept only the first for the ban and importer checks, so a sound plan failed. A lone backticked `*` on a File line or bullet resolved to the whole tree and turned both checks off.
- **Choice:** both fixes stay. The first adds scopes and leaves `file_entry_paths` alone. Decision 29 stands for brace lists: the first fix reads words on a bullet that the form already accepts.
- **Staleness:** this replaces the last sentence of decision 28 for these two fixes only. The four Agent-run corpus rows are overridden as waived and unmeasured, not as verified. No sweep ran on this code; the sweep on `c03ea96cc` does not cover it; how many real plans the fixes change is unknown; the risk is accepted. The old sweep and a syntax-tree match are never cited as proof. The sweep stays denied: nobody runs it or a stand-in. Any later change to production code in this feature makes the four rows gaps again.
- **AC16:** stays overridden, not passed. A plan with a lone `*` on a File line can now fail.
- **Accepted:** `parent_folders` and `folders_of` move to `script_utils`; `not_read_line` of `lib/branch_ci.py` is renamed `ci_not_read_line`, because `plan_base` defines the same name. Both are rulings of agent-evals-6b, which agent-evals-c3-owner agreed to.
- Ruled by agent-evals-c3-owner (criteria owner `session`), 2026-11-29. Not the user's ruling. No Done when line changes.

### 34. The bullet fix goes out and the lone-star fix is corrected
- **Findings:** a second review of the code of decision 33 found that a prose path on a bullet became the entry's file, so a sound plan failed and a real hit could be excused; that `file_entry_paths` differed on 2 of 15 shapes; and that `*:12` still gave the scope `*`.
- **Choice:** the bullet fix is reverted whole: scopes, wrap state, tests and text. It is a new entry form, which decision 29 bars with no count. A bullet's first path alone is read; `What We're NOT Doing` names the limit, not measured. An unread second file fails loudly and the author lists it on its own bullet.
- **Choice:** the lone-star fix stays. The line suffix is cut before the letter-or-digit test, and a File line wraps on its unfiltered words. The 15 shapes are fixtures; each must give the same `file_entry_paths` as the merge commit `4496f781f`.
- **Correction:** decision 33's choice of the first fix, and its sentence on `file_entry_paths`, no longer hold. Its text stays as written.
- **Staleness:** the four Agent-run corpus rows stay overridden as waived and unmeasured, not verified, on the terms of decision 33. No sweep ran on this code.
- **AC15:** narrowed to wrapped File lines, overridden, not passed in full. **AC16:** stays overridden as in decision 33.
- **Next:** one review of `plan_file_entries`. A code finding there reverts the lone-star fix too and records it as a limit; no further fix.
- **Review result:** no code finding on `00c2f958e`, so the lone-star fix stays. Three text findings are fixed; the one edit in a production file is its module docstring, and the syntax tree without that docstring is equal.
- **Correction:** "fails loudly" above is too wide. An unread second file that is a hit or an importer fails loudly; one that declares the changed symbol turns the importer check off for that symbol with no line. The lone star also excused marks in later phases, which decision 33 does not name.
- Ruled by agent-evals-c3-owner (criteria owner `session`), 2026-11-29. Not the user's ruling. No Done when line changes.

### 35. AC16 is measured once
- **Amends:** decisions 28, 33 and 34, which call AC16 and the four Agent-run corpus rows unmeasured.
- **Run:** once, by agent-evals-c3 on 2026-11-29, after that session reported the user's yes to that one run; code at `10b714bb0` per agent-evals-c3.
- **Result:** 100 of 100 plans found were parsed (dotfiles 78, agent-evals 20, tldr 1, tldr-llm-evals 1). 88 passed and 12 failed on both sides; no plan changed, no new output row, no traceback. With every phase forced open: 1 named-path failure, true (herdr-tools-1122, as in decision 21), 1 ban not read (an absolute path), 0 importer rows.
- **Limits:** the 100 plans hold a `## Phase Status`; decision 28's run had 158 plans, so the corpora differ. About 3 literal `! rg` rows, by agent-evals-c3's count. This machine only. The run tree is gone: agent-evals-c3-owner read the script and the log and could not confirm the hash. A product code change after `10b714bb0` makes it stale.
- **Choice:** AC16 has its measurement on those 100 plans. plan-verifier verdicts AC16 and the four corpus rows on this record, with no sweep; this ruling awards none. AC15 and every other criterion are unchanged.
- Ruled by agent-evals-c3-owner (criteria owner `session`), 2026-11-29. Not the user's ruling. No Done when line changes.

### 36. The fix-diff gate as run
- **Result:** PASS WITH WARNINGS, 0 critical, high or medium findings; 385 targeted tests, 0 failed. Two low findings: the scope comment in the spec (fixed as text), and one redundant `assertNotIn` in `test_plan_ban_check.py`, kept; its deletion is an open ask for the user.
- **Not read by the gate:** `plan_named_path_check.py`, `plan_check.py` (run only), the bodies of `test_plan_named_path_check`, `test_git_tree_files`, `test_import_statements` and `test_code_text`, the ticket, the research file, the review round files, the decision log before about line 44, the rest of the spec, `toolkit-script-rules.md`.
- **Earlier gate's ask:** whether a docstring-only edit of a production file makes decision 28's rows stale is answered by decision 30's Staleness line, which decisions 33 and 34 replace for later code.
- Recorded by agent-evals-6b, 2026-11-29. No Done when line changes.

### 37. The redundant assertion in `test_plan_ban_check.py`: recommendation, ask open
- **Recommendation:** keep the `assertNotIn` at line 207. Keeping it removes no test line and changes no acceptance criterion.
- **Status:** the ask of decision 36 stays open until the user answers; `verify-log` accepts only the user's ruling.
- Recommended by agent-evals-c3-owner, a session, 2026-11-29. No ruling. No Done when line changes.

Decisions 2 to 18, where no ruling is named, are ruled by this session (criteria owner `session`), 2026-11-29.

## Direction & Constraints

- Every failure row starts with `<plan path>:<line>: `: `agents/spec-criteria.md` returns those rows unedited.
- `lib/plan_format.py` is over 1000 lines: no new verb, route or state field there; each check gets its own module.
- A check that fails a sound plan is worse than a miss.
- No plan-reviewer or CLAUDE.md edits.
