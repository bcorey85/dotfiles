DUCK     Phase 0: Moves the File-entry reader to lib/plan_file_entries.py with wrapped lines, scopes and tree-aware listing (`listed_tree_paths`), and adds git object reads and base-commit resolution. No plan_check output change.
DUCK     Phase 1: Moves the rg word walk to lib/, runs literal `! rg` items on a copy of the base tree, fails on unlisted hits, and prints tree rows last in `check_plan`.
DUCK     Phases 2-4: other extract.

Prior findings, shard A
- BLOCKER, AC2 ruling not where the gate reads it: fixed. `plan_check.py check` and `check --final` on spec.md both exit 0 with no output. The `Ticket #2` and `Ticket #3` rulings match 03-decisions.md decisions 5 and 7.
- GAP `listing_names` suffix rule: fixed for relative paths, and the negative cases are listed. The absolute and `~` half is unreachable (GAP 1 below).
- GAP bracket paths against scopes: fixed. `PATH_IN_BACKTICKS` accepts `app/[id]/page.tsx`, `app/[...slug]/page.tsx` and `app/(g)/[id]/x.tsx`. It rejects `src/*.ts` and `app/[id]/*.tsx`.
- GAP Edge Cases vs Decision 14: fixed.
- GAP `commit()` failure steps: fixed. I ran all the rev-parse and log forms. No HEAD exits 1. A root commit's `^^{commit}` exits 1, and so does the tip of a `file://` depth-1 clone. `:(literal)` reads a bracketed name. Empty log output exits 0. `run_or_raise` (claude/.claude/scripts/lib/script_utils.py:744) raises on a missing git, a timeout or any other exit.
- GAP lint list: fixed. All 5 new modules of Phases 0 and 1 are added. Ruff C901 reports nothing today on plan_format.py, rg_path_gate.py or stale_prose.py.
- GAP AC12 copy failure: fixed.
- GAP "two entry tests": fixed. The named test is in tests/scripts/test_plan_format.py.
- NITs (`-g=` cut, comments, print order, `options_end`, wrapped shapes): fixed. rg cuts exactly one `=`: `-e==foo` matched only `=foo`, and `-g`, `-t`, `-T` and `-ng=` behaved the same. `shell_code(" rg foo  # note")` gives `rg foo`. plan.md:21 and plan.md:49 hold the wrapped shapes named.

Prior findings, shard B, only where they touch this extract
- BLOCKER (AC2): fixed, as above.
- GAP Edge Cases: fixed.
- GAP sweep box, Phase 1 instance: fixed ("each run from the plan's own repo; pass only with zero false failure rows").
- The rest belongs to the other extract.

New findings from the repair

GAP      Phase 0 §1, `listed_tree_paths` step 2 / Decision 4 detail  No absolute or `~` file path can reach step 2 through a File entry.
         Evidence: step 2 reads "when it starts with `/` or `~`: the longest tree path it ends with". The Decision 4 detail says an entry names a tree path "when absolute or `~`". Against that: "Path and list-state rules stay as they are", and a scope only "ends in `/` or holds `*` or `?`". I ran `file_entry_paths` on "**File**: `~/r/docs/R.md`, `/h/r/docs/R.md`, `./docs/R.md`" and got `{'./docs/R.md'}`. PATH_CHARS is `\w@\-$+.`, so the first segment cannot be empty or `~`.
         Reading: a plan that names its file as `~/repo/docs/x.md` still gets "no phase's File entries name them" on a hit there. The "named: absolute, `~`" tests and the `~/repo/docs/README.md` "not named" test can pass on a hand-built `Listing`, so nothing shows the gap. One coder ships the dead branch. Another widens the reader, which changes `file_entry_paths` for its three callers and fails the corpus diff ("every added path comes from a wrapped line"). Say which: drop the absolute file form, or add it to the entry reader for the new checks only, with a test that goes through `file_entries`.
         Enumerated: backticked words starting with `/` or `~` on FILE_ENTRY lines in ~/dev/*/docs/plans/**/*.md and this repo's docs/plans/**/*.md (260 files), by script -> 42, of which PATH_IN_BACKTICKS accepts 0. I did not count how many point into the plan's own repo. At least 12 of the first 15 point to another repo or a temp folder.

GAP      Phase 1 §4 test "`-g=*.py` keeps a hit" vs Phase 1 §2 not-run rule  The item as written is refused, so the test cannot pass.
         Evidence: §2 "Not run ... or an expanding raw word". I ran the named owners on `rg -g=*.py foo`: raw words `['rg', '-g=*.py', 'foo']`, and `unquoted_expanding_word('-g=*.py')` is True. The quoted forms `'-g=*.py'` and `-g='*.py'` give False, and `-g=!docs` is also False and runs.
         Reading: a coder either quotes the glob in the fixture (right) or loosens the expansion rule to make the listed case green (against AC6). Write the case as `-g='*.py'`.
         Evidence-class: exercised `unquoted_expanding_word` run through `joined_raw_words`, claude/.claude/scripts/lib/shell_expansion.py

NIT      Phase 0 §1, folder scope "by the same three steps on the folder"  Step 3 needs the path to hold `/`. Whether `components/` holds one depends on whether the trailing slash is cut first, so `components/` either names the root folder only or also `src/components/`. The "shortened folder" and `src/` vs `srcs/a.ts` tests do not decide it.
         Enumerated: folder words on FILE_ENTRY lines of the same 260 files -> 24, of which 1 is single-segment

NIT      Decision 15 vs Phase 0 §1 step 2  "a listed path never names a shorter tree path" contradicts step 2, where the tree path is always shorter. The Decision 4 detail has the right wording ("a relative listed path"). For the absolute folder scopes that do reach step 2, `~/other-repo/bin/` names this repo's `bin/`.

NIT      Phase 0 §4, "raises with its own text"  `run_or_raise` puts all of git's stderr in the error. A multi-line stderr would then break the "one printed line" of Decision 8 and AC12. Say that `not_read_line` keeps the first line, as Phase 1 already does for rg.
         Evidence-class: exercised claude/.claude/scripts/lib/script_utils.py:744-766

VERDICT: NEEDS CHANGES (0 blocker, 2 gap)