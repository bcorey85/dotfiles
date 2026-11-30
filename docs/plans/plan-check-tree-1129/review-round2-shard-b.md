DUCK     Phase 2: `plan_named_path_check.py` fails an open phase's `(new` path that equals a path in `base.paths()`. It is exempt when the `listed_tree_paths` of any earlier phase (open or done) hold it. It joins `TREE_CHECKS`.
DUCK     Phase 3: moves the declaration tables to `lib/declared_names.py` and adds `lib/import_statements.py` (statement reader plus resolver to exact or unique-tail module paths). It fails an importer that resolves to exactly one defining file and is in no listing of this or an earlier phase.
DUCK     Phase 4: `/close-branch`, with evidence lines in spec.md. Unchanged by the repair.

Prior findings, shard B:
- BLOCKER, AC2 ruling not where the reader looks: FIXED. `python3 claude/.claude/scripts/code/plan_check.py check docs/plans/plan-check-tree-1129/spec.md` prints nothing and exits 0, also with `--final`. `owner` gives `session`, which matches the recorded ruling lines `Ticket #2` and `Ticket #3`.
- GAP, Phase 2 vs Edge Cases: FIXED. Phase 2 §1, its test, decision 14 and the Edge Cases line now agree.
- GAP, importer match by stem: FIXED. Match is now RELATIVE or CRATE exact, or a unique TAIL. `chat.views` against `bookmarks/views.py`, the same stem in two folders, and ambiguous tails are pinned as exit 0. I walked these shapes through the resolver, and each resolves as the tests expect:
  - Python: level 1, level 2, and `from . import x`.
  - JS: `index`, `@/lib/<file>`.
  - Rust: `super::`, `self::`, `crate::`, `mod.rs`, and a crate-name path in a workspace.
- GAP, Phase 3 shape: FIXED. The Phase Status line carries `— atomic:` with a reason, and the plan grammar accepts it.
- GAP, Agent-run sweep: FIXED. All three boxes read "each run from the plan's own repo; pass only with zero false failure rows".
- NIT, verb forms: FIXED. Each is written out.
- NIT, `files()` vs `paths()` and repo access: FIXED. `paths()` and `repo_dir` are in the Phase 0 §4 contract, and Phases 2 and 3 use them.
- NIT, `from . import x` and dynamic `import()`: FIXED. The first is resolved and tested; the second is an accepted miss with a test.
- NIT, side-effect import run-on: FIXED. A clause holds no quote, and a test pins the line number.
- NIT, Phase 2 `test_lint_script.py`: FIXED.

Prior findings, shard A: the blocker and the Edge Cases gap are the same as the first two above, so FIXED. "Print order" is FIXED: Approach now points at Phase 1 §3. The rest lie in the other extract, and I leave their verdicts to that reviewer.

Repair claims I ran:
- `ruff check --select C901` over `code/stale_prose.py` and `gates/rg_path_gate.py` passes, so adding the moved code to `codeFlowFiles` does not turn the gate red on moved lines.
- `run_or_raise` (`lib/script_utils.py:744`) takes `check`, `ok_codes`, `timeout`, `as_bytes` and `env`, as Phase 0 §4 uses them.
- The `stale_prose` tables and `declared_names` are still where §1 says. `stale_prose.py:284` also reads `DECLARATION_PATTERNS`, and "`stale_prose` imports them" covers it.

NIT      Phase 3 §2, TAIL rule  The external-package exclusion covers bare JS names only. A one-segment Python or Rust import still matches a lone local file of that name: `from redis import Redis` with `app/redis.py` declaring `Redis`, or `use uuid::Uuid` with `src/types/uuid.rs` declaring `Uuid`. A deep scoped spec does too: `@mui/material/Button` is cut to `material/Button`. The package is not in the tree, so the local file is the only match and is not ambiguous. The row would be false, and the plan neither lists this as an accepted false hit nor pins a case. I found none in real code, so this does not block. Add one line that accepts it.
         Enumerated: scratch script over tracked `*.py` and `*.rs` in `~/dev/*` and this repo -> 467 one-segment absolute imports resolving to exactly one local file, 0 of them stdlib. The hits outside this repo are all real sibling imports. Deep scoped JS specs were not counted.

VERDICT: CLEAN