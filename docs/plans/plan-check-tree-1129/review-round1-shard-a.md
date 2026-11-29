DUCK     Phase 0: Moves the File-entry reader out of plan_format into lib/plan_file_entries.py (adds wrapped lines, folder and glob scopes, and the "(new)" marks), repoints 3 callers, and adds git object reads plus base-commit resolution. No plan_check output change.
DUCK     Phase 1: Moves the rg option table and walk to lib/, runs each literal `! rg` item of open, non-closing phases on a temp copy of the base tree, and fails on a hit that no phase's File entries name. Wires tree_check_failed into check_plan.
DUCK     Phases 2-4: in the other extract. Read only for spans.

BLOCKER  Decision 5 / AC2 / spec has no `## Plan Deviations`  The plan's own write-time gate is red, so the handoff gate refuses it.
         Evidence: `python3 claude/.claude/scripts/code/plan_check.py check docs/plans/plan-check-tree-1129/spec.md` prints one row: "ticket criterion 2 reads ... no AC in the criteria file carries this wording and no sign-off or ruling names it". `rg -n "Deviation" spec.md` finds only line 121, "Deviations from existing patterns". skills/eng-spec/phases/7-handoff.md: "Exit 1 is an unresolved planning gate".
         Reading: `plan_check.py owner` says owner `session`, so the session may cut the absent-path half. 03-decisions.md line 112 rules "decisions 2 to 14" in general. But `ac_drift_failures` (lib/plan_format.py:1814) reads only the criteria file and the spec's `## Plan Deviations`, and needs a ruling that names `Ticket #2`. The AC2 parenthetical "Narrowed ... by decision 5" holds no ruling word and no `Ticket #2`. As written, the cut is unrecorded where the gate reads it.
         Evidence-class: exercised lib/plan_format.py:1814 and the check command above

GAP      Phase 0 §1, `listing_names`  The suffix rule excuses files that no phase lists, against AC1 "fails when a hit lands in a file no phase lists".
         Evidence: "when both differ, the listed path holds `/` and one ends with `/` plus the other".
         Reading: "one ends with `/` plus the other" runs both ways. Listed `docs/README.md` ends with `/README.md`, so it names the repo-root `README.md`. Listed `packages/a/src/x.ts` names the tree path `src/x.ts`. Listed `src/index.ts` names every `packages/*/src/index.ts`. A ban hit in any of those files passes. `entry_tree_paths` uses the same rule, so it also returns wrong defining files. The stated aim (shortened and absolute forms) needs listed-ends-with-tree only for an absolute or `~` path. The tests list "shortened, absolute and bare names" but no negative case. The ban check's false pass would be found in no test.

GAP      Phase 0 §1, Scope rule  It contradicts the existing path rule for bracket paths.
         Evidence: "Scope: a backticked word with no blank ... that holds `*`, `?` or `[` ... `file_entry_paths` never returns one", against "Path and list-state rules stay as they are". Ran `plan_format.file_entry_paths(["**File**: `app/[id]/page.tsx`"], {"start":0,"end":1})` -> `{'app/[id]/page.tsx'}`: PATH_IN_BACKTICKS allows `[]()` in folder parts.
         Reading: one coder drops every Next.js or SvelteKit `[param]` path from `file_entry_paths`, which regresses expected_red, plan_review_shards and refactor_flow. Another keeps it in both sets. The Phase 0 corpus diff cannot tell them apart: 0 File-entry paths with `[`, `*` or `?` are in the local plans. If it is only a scope, `fnmatchcase("app/[id]/page.tsx", "app/[id]/page.tsx")` is False, so the real file reads as unlisted and a sound plan fails.
         Enumerated: file_entry_paths over every phase of ~/dev/*/docs/plans/**/*.md and docs/plans/**/*.md, paths matching `[\[*?]` -> 0

GAP      Edge Cases (uncommitted plan) vs Decision 14 / Phase 2  The same case is described two ways.
         Evidence: Edge Cases: "An open phase that marks new a path an earlier phase already landed does fail. Commit the plan first." Decision 14: "a path marked new that an earlier phase names is not flagged". Phase 2: "unless a phase earlier in Phase Status order names it" and test "a mark on a path an earlier phase names exits 0".
         Reading: an earlier phase that landed a path normally names it, so the Edge Cases line demands a failure where Phase 2 pins exit 0. At most it holds when the earlier phase landed an unnamed file, and it does not say so.

GAP      Phase 0 §4, `commit()`  The failure steps have two readings and one reason cannot be produced.
         Evidence: "Run `git log ...` through `git_output`; `None` raises unless HEAD itself does not resolve, which also raises (`HEAD`)." and "Reasons: ... or the git error."
         Reading: "raises unless X, which also raises" says nothing a coder can branch on: probe HEAD first, or probe after the None? `(HEAD)` could be the reason text or a lookup. `git_output` (lib/script_utils.py:357) returns None for every failure and drops stderr, so "the git error" is unavailable by the named route. A timeout or a missing git would come out as "the repo has no commit". The plan also does not say that the `HEAD` fallback is resolved to a full id, though `commit()` must return one.
         Evidence-class: exercised lib/script_utils.py:357-369

GAP      Phase 0 §5 / Phase 1 §4, `tests/lint.sh`  The complexity limit is unchecked on new modules, and the Phase 0 wording is ambiguous.
         Evidence: Phase 0: "Add the two new `code/` and `lib/` entry modules to `codeFlowFiles`", but the phase creates three (plan_file_entries, git_tree_files, plan_base). Phase 1 adds only plan_ban_check. tests/lint.sh runs `--select C901` only on gated files. Constraint: "Complexity at most 10".
         Reading: git_tree_files.py and rg_arguments.py (which gets the new `walk`) are in no gate, so the "Lint-verified: lint and complexity" items pass at any complexity for them.
         Enumerated: new modules of Phases 0 and 1 against the plan's codeFlowFiles additions -> 2 of 5 omitted (git_tree_files, rg_arguments)
         Evidence-class: exercised tests/lint.sh (gatedFiles loop and `complexity gate` runStep)

GAP      AC12, copy failure  No criterion or test owns "when the base tree cannot be copied".
         Evidence: the Phase 1 cases cover `rg` absent, a bad regex and no HEAD. Phase 1 says "Copy failure is `base_not_read`", but no case in §4 makes a copy fail. The missing-blob case in Phase 3 goes through `read_blobs`, not the ban check. Phase 1 tests neither a root commit nor a shallow clone through check 1.
         Reading: a coder can ship an uncaught copy error (a traceback, exit 1) with every listed test green.

GAP      Phase 0 §5, "Move the two entry tests out of `test_plan_format.py`"  The tree holds one.
         Evidence: `rg -n "required_structure|file_entry" tests` -> only tests/scripts/test_plan_format.py:56-59 touches the moved functions. The sibling test in that class reads PATH_IN_BACKTICKS and PLAN_CHANGE_MARK, which stay. No test names `required_structure` or `FILE_ENTRY`.
         Reading: the coder hunts for a second test, or moves the PATH_IN_BACKTICKS test away from its owner.
         Enumerated: rg -n "required_structure|file_entry_paths|FILE_ENTRY|_collect_entry_paths" tests -> 1 call site

NIT      Phase 1 §2, argument list  The `(name, value)` pairs re-emit `-g=!docs` as `-g`, `=!docs`. Ripgrep 15.2.0 strips the `=` in the attached form: ran `rg -l -g='!docs' foo .` -> `./b`; `rg -l -g '=!docs' foo .` -> exit 1, no hits. The ban passes silently. The same would hold for `-e=`. Say that `walk` cuts a leading `=` from an attached short value, or pass the original words.
         Evidence-class: exercised the two commands above

NIT      Phase 1 §2, comments  `shell_command` does not cut them: `! rg foo  # note` parses to words `rg foo # note`. `#` and `note` become paths, are "left out", and "All left out means no hit", so a hanging or whole-tree ban passes. `shell_statements.shell_code` is the named owner for cutting comments, and the Reuse table omits it.
         Evidence-class: exercised parse_simple_commands("! rg foo  # note")

NIT      Approach vs Phase 1 §3, print order  "`plan_check` prints them after its present rows" against "`check_plan` calls it after `red_failure`". The warning, AC and criteria rows print after `red_failure` in check_plan.

NIT      Phase 1 §1, `RgWords.options_end`  No step in Phase 1, or in the rest of the spec, reads it.

NIT      Phase 0 §5, "both real wrapped shapes"  The spec never shows them. A local scan finds two File lines ending in a comma with a backticked continuation (docs/plans/tests-gate-state/plan.md:21, docs/plans/toolkit-batch-3/plan.md:49). Name them.

Claims settled and holding: plan_format.py 1851 lines; the three callers of the moved names (expected_red, plan_review_shards, refactor_flow) are the only non-test ones; FILE_ENTRY and the other moved symbols at plan_format.py:42, 200, 220, 235; plan_check callers (6-finalize, 7-handoff, spec-criteria agent; spec rows start with the spec path as that agent needs); PlanCheckVerdictTest repo has no commit and asserts empty output; quoted `\|`, `\(`, `\;` raise ValueError in shell_command; `--files-with-matches` overrides `-c` and `-o`, and `-I`, `-H`, `-N`, `-U -P` still print names; `run_or_raise` takes as_bytes, timeout, env, ok_codes and inherits stdin with none; tree_sitter_xml.py:67 uses DEVNULL; named test files exist; git 2.56.1, rg 15.2.0. Cannot settle from this tree: `--no-config` and `GIT_NO_LAZY_FETCH` (declared-only in the plan); `build_changes.py` is outside the tree (found at ~/agent-evals/bin). Corpus scan: literal `! rg` Automated items in local plans -> 2 (one has an absolute path, which would print not run).

VERDICT: NEEDS CHANGES (1 blocker, 7 gap)
