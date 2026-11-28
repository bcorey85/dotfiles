# Plan review round 1 (plan-reviewer, 2026-11-28)

VERDICT: NEEDS CHANGES (0 blocker, 4 gap)

GAP 1 — Phases 0–2 / Phase 3: every commit before Phase 3 is refused by `.githooks/pre-commit` (change-file-check), because the change file is scheduled only in Phase 3. The Phase 1 Agent-run kind-fields item assumes a note the branch lacks.

GAP 2 — Phase 0 `EXCLUDED_FILES` vs Phase 1 trusted files: files the gate trusts or that launch the push gate can land through the gate. Left in the class: `tools/hook-python` (settings.json:355 launches git_discipline_gate through it), `tools/pull_keep_index.py`, `tools/rule-anchors.sh`, `review/verify_common.py`, `tools/repo-name`. A lane editing one lands with no user step and weakens every later run (AC17).

GAP 3 — Phase 1 tests: "a failing pull of main after the push (a stub `PULL_SCRIPT` exit code)" has no working mechanism. `PULL_SCRIPT` has no env override; a stub in main trips the dirty-trusted-file stop; the same script runs on the lane in step 5. `test_land_lane.py:478` makes the real pull conflict through a local commit in main.

GAP 4 — Phase 1 tests vs AC14: neither AC14 case is a listed test; the listed "lane commit pushed from another clone is in the landed commit" case cannot exit 0, because the credit is read after the pull and fingerprints the pulled tree.

NIT — `rule-meter` and `rule-anchors` never fail without `paths` under the shipped class.
NIT — AC24 is checked against 3 test files; consumer tests test_check_discovery, test_reviewed_tree, test_reviewed_tree_shared_record, test_source_paths, test_verify_prep_* run only in the Phase 2 full suite.
NIT — "every failure case asserts origin/master unchanged" cannot hold for the mover case.
NIT — AC19 "a missing target" is ambiguous; a bare gate call with no lane is plain and exits 2.
NIT — the Phase 1 Agent-run kind-fields item does not depend on Phase 1.
NIT — the `path_list` direct tests and the land_lane hook-point test test internal functions.
