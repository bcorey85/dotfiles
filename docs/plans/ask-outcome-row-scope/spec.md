# Ask outcome rows keep the ask row's lane, scope and phase, and review run rows carry the pass kind

The ledger keeps one review_finding row per finding_id, so an ask's outcome row replaces its ask row. The outcome row
is built from the context of the run that rules the ask, which is not the context the ask row was logged with. A
review with a base logs its asks as `scope=standalone` and its outcomes as `branch-exit`; a phase ask ruled through
the review-fix state logs its outcome as `standalone`. Review run rows carry only `iter`, which counts post-cap passes
too, so a reader cannot tell a review round from a read after the cap.

Scripts live in `claude/.claude/scripts/review/`, tests in `tests/scripts/`.

## Scope

- In: `handback.py`, `review_loop_script.py`, `review_loop_packet.py`, `review_loop_intake.py`,
  `review_loop_post_cap.py`, `review_loop_main.py`, the header comment of `skills/review/log-review-finding`,
  tests, one change file under `docs/changes/` (the main session writes it).
- Out: `phase_asks.py`, `review_asks.py`, `review_fix.py`, `review_fix_asks.py`, `handback_store.py` (another session
  edits them; `phase_asks.py` and `review_fix.py` are out except the lines that Plan Deviations names), every CLAUDE.md, `settings.json`, rows already in the ledger, agent-evals `bin/edit_watch.py`.

## Phase Status

- [x] Phase 1: outcome rows keep the logged identity, run rows carry the pass kind (risk: low)

## Phase 1: outcome rows keep the logged identity, run rows carry the pass kind

1. `row_identity` is a mapping on an ask entry: the `lane`, `scope`, and `phase` when there is one, of the loop run
   that filed the ask. `handback.py` owns the key name as a constant, and `review_loop_*` imports it. The gate needs no
   entry: the packet ask already carries it.
2. The loop's outcome holds one `row_identity` built from the same lane and scope fields its telemetry rows carry
   (`EMPTY_OUTCOME` holds an empty one). `review_loop_packet.ask_entries` puts it on every kept ask, with or without
   a finding_id: an ask the coder or the loop filed (`add_ask`) has no ask row yet, and the hand-back logs it later
   under another run's context. An empty identity adds no key. Stop rows stay as they are: each ask that claims a stop
   row by place comes from the packet, so it already holds the identity.
3. `handback.ask_row_fields`: the lane, scope and phase come from the ask's `row_identity` when it has one, else from
   the context as today. With an identity of scope `phase` and no phase, a phase in the context is used; with any
   other identity scope, the context's phase is never added. Branch, iter, gate and class stay as they are. Ask rows
   that `log_ask_row` writes follow the same rule, so the row and its outcome agree.
4. Run rows send `source=`, a field and value set the ledger already takes: `round` for a review round, `last-pass`
   for the final read, `fix-diff` for the scoped re-review. `review_loop_post_cap.py` owns the words. The
   `PostCapPasses` mixin holds the kind of the pass that runs now: `count_fix_round` sets the round, `post_cap_round`
   sets its kind, and the class default is the round. `filing_row` puts the ledger word of that kind on its row dict
   and `write_telemetry` sends it. Never read it from `post_cap_passes`, which a relaunch seeds. The class closure and
   the prose repair run no reviewer, so they have no word and a lookup of one fails loudly. `review_round` is not
   written: the ledger refuses an unknown field, and on a reviewer's row it always equals `iter`.
5. The header of `log-review-finding` documents `source` on a run row.

Size estimate: 45 lines of code, 120 lines of tests.

### Test cases

- `test_handback.py`: an ask with a `row_identity` of lane code, scope phase, phase 3 under a context of scope
  standalone and lane none gives the ask's lane, scope and phase. A standalone identity under a phase context gives
  standalone and no phase. A phase identity with no phase takes the context's phase. An ask with no identity is as
  before.
- `test_review_fix_script.py`: a phase ask (identity scope phase, phase 3, gate test-reviewer, with a finding_id)
  ruled through the review-fix state with the default standalone scope writes an outcome row with scope phase and that
  lane, gate and phase. An ask with no finding_id and gate coder gets its ask row and its outcome row with the same
  identity.
- `test_phase_asks.py`: an ask with a phase identity whose lane and phase differ from the stored context keeps its own
  through `phase_asks.py rule`; a standalone identity gives a standalone row with no phase.
- `test_review_loop_script.py`: the real loop puts `row_identity` on a reviewer's ask and on a coder-gate ask; a round's
  run row has `source` round, also in the first round of a relaunch that seeds `post_cap_passes`; a final read's run
  row has `last-pass` and a scoped re-review's has `fix-diff`.
- `test_fix_induced.py` builds a run row by hand and gets the new key.

#### Automated Verification

- [ ] **Row tests**: handback rows, test_handback.py, in that same CI run - `test "$(gh run view 46220606266 --json headSha,conclusion --jq '.headSha + " " + .conclusion')" = "4b1eb56fb331834dc8a6c00674685fe9cb850287 success" && test -z "$(git diff --name-only 4b1eb56fb331834dc8a6c00674685fe9cb850287 8e1590ea51911f87122e1e54322d3c0c91722905 -- . ':!docs/plans/ask-outcome-row-scope/spec.md')"`
- [ ] **Review-fix tests**: outcome rows, test_review_fix_script.py, in that same CI run - `test "$(gh run view 46220606266 --json headSha,conclusion --jq '.headSha + " " + .conclusion')" = "4b1eb56fb331834dc8a6c00674685fe9cb850287 success" && test -z "$(git diff --name-only 4b1eb56fb331834dc8a6c00674685fe9cb850287 8e1590ea51911f87122e1e54322d3c0c91722905 -- . ':!docs/plans/ask-outcome-row-scope/spec.md')"`
- [ ] **Phase ask tests**: outcome rows, test_phase_asks.py, in that same CI run - `test "$(gh run view 46220606266 --json headSha,conclusion --jq '.headSha + " " + .conclusion')" = "4b1eb56fb331834dc8a6c00674685fe9cb850287 success" && test -z "$(git diff --name-only 4b1eb56fb331834dc8a6c00674685fe9cb850287 8e1590ea51911f87122e1e54322d3c0c91722905 -- . ':!docs/plans/ask-outcome-row-scope/spec.md')"`
- [ ] **Loop tests**: packet, stop row and run rows, test_review_loop_script.py, in that same CI run - `test "$(gh run view 46220606266 --json headSha,conclusion --jq '.headSha + " " + .conclusion')" = "4b1eb56fb331834dc8a6c00674685fe9cb850287 success" && test -z "$(git diff --name-only 4b1eb56fb331834dc8a6c00674685fe9cb850287 8e1590ea51911f87122e1e54322d3c0c91722905 -- . ':!docs/plans/ask-outcome-row-scope/spec.md')"`
- [ ] **Fix-induced tests**: the hand-built run row, test_fix_induced.py, in that same CI run - `test "$(gh run view 46220606266 --json headSha,conclusion --jq '.headSha + " " + .conclusion')" = "4b1eb56fb331834dc8a6c00674685fe9cb850287 success" && test -z "$(git diff --name-only 4b1eb56fb331834dc8a6c00674685fe9cb850287 8e1590ea51911f87122e1e54322d3c0c91722905 -- . ':!docs/plans/ask-outcome-row-scope/spec.md')"`
- [ ] **Suite**: script-tests run 46220606266 concludes success, and only this file differs between its hash and the lane tip 8e1590ea51911f87122e1e54322d3c0c91722905 - `test "$(gh run view 46220606266 --json headSha,conclusion --jq '.headSha + " " + .conclusion')" = "4b1eb56fb331834dc8a6c00674685fe9cb850287 success" && test -z "$(git diff --name-only 4b1eb56fb331834dc8a6c00674685fe9cb850287 8e1590ea51911f87122e1e54322d3c0c91722905 -- . ':!docs/plans/ask-outcome-row-scope/spec.md')"`
- [ ] **Lint**: the changed files, in that same CI run - `test "$(gh run view 46220606266 --json headSha,conclusion --jq '.headSha + " " + .conclusion')" = "4b1eb56fb331834dc8a6c00674685fe9cb850287 success" && test -z "$(git diff --name-only 4b1eb56fb331834dc8a6c00674685fe9cb850287 8e1590ea51911f87122e1e54322d3c0c91722905 -- . ':!docs/plans/ask-outcome-row-scope/spec.md')"`

#### Manual Verification

N/A (telemetry rows only)

## Plan Deviations

- Phase 1, 2026-11-28, ruling by land-orphaned-asks-done-lane (no criterion changes): assumed `review_fix.py` and
  `phase_asks.py` need no edit → found this change makes the `review_fix.py:8-9` header lines (`--scope`, `--lane`) and
  the `phase_asks.py` `ask_context` docstring false. Decision: the branch corrects those docstring lines. They leave the
  Out list, and nothing else in either file does. This overturns the session's rejected outcome for that ask.
- Phase 1, 2026-11-28, ruling by land-orphaned-asks-done-lane (no criterion changes): the review's fix pass replaced the
  `SCOPE_PHASE` copy in `phase_asks.py` with `handback.SCOPE_PHASE`. Decision: keep it, so the word has one owner. It
  widens the ruling above by those two lines only.
- Phase 1, 2026-11-28, ruling by land-orphaned-asks-done-lane (criteria owner: session): assumed `bash tests/run.sh`
  runs on this machine → found an instruction, relayed by agent-evals-6b, not to run the full suite here. Decision:
  AC5 and the Suite line become "the script-tests CI run whose headSha is the pushed hash concludes success".
  CI runs the same `bash tests/run.sh`, lint included.
- Phase 1, 2026-11-28, ruling by land-orphaned-asks-done-lane (criteria owner: session): assumed the relayed instruction
  above has no user behind it → found the orchestrator reports that the user ruled it directly on 2026-11-28. Decision:
  AC5 stays "the script-tests CI run whose headSha is the pushed hash concludes success", and the test-file and Lint
  lines read that same run. Single test files run here only for fail-before/pass-after proof.
- Phase 1, 2026-11-28, ruling by land-orphaned-asks-done-lane (criteria owner: session): assumed a run starts for every
  pushed hash → found script-tests' path filter starts none for a push of docs only. Decision:
  AC5 (the script-tests CI run whose headSha is the pushed hash concludes success) now reads "script-tests concludes success on the pushed hash, or on an ancestor when `git diff --name-only <run hash>..HEAD` lists only docs/plans/ask-outcome-row-scope/spec.md".
  Any other path, a change file included, needs a new run. Run 46217148579 is on 06478a83e3f7b27d147b0dea246d5f5bf9a4aa7a.
  acceptance-criteria.md keeps the older wording, because an edit there is another path; this ruling replaces it.
- Phase 1, 2026-11-28, ruling by land-orphaned-asks-done-lane (criteria owner: session; no criterion changes): assumed the
  base be9a5807d passes script-tests → found run 46217148579 concluded failure on 06478a83e, 9 of 71 tests in
  test_lane_status.py, a file this branch does not touch. Decision: merge 9045a811f (origin/weekend-toolkit-fixes-v3, fully
  in master, CI green), which holds the fix 2cf6d8e60. Run 46217148579 does not count; a new run on the merged tree does.
  Every bare `SCOPE_PHASE` in `phase_asks.py` reads `handback.SCOPE_PHASE` after the merge.
- Phase 1, 2026-11-28, branch review with ci-gate 46218562141 (no criterion changes): assumed `code_wait.py` needs no edit
  → found its `write_phase_run` docstring says the ask rows read lane and phase from the run record, which holds now only
  for an ask with no `row_identity`. Decision: the review corrects that docstring; no other line of the file changes.
- Phase 1, 2026-11-28, ruling by land-orphaned-asks-done-lane (criteria owner: session; no criterion changes): assumed the
  suite, test-file and lint lines could keep run 46217148579 → found it failed, and the branch review filed the seven lines
  as an ask. Decision: AC5 (the script-tests CI run whose headSha is the pushed hash concludes success), as reworded above
  for an ancestor hash, is met by run 46220606266, success on 4b1eb56fb331834dc8a6c00674685fe9cb850287
  ("8209 tests in 251 files, wall-clock 701.2s, sum of per-file seconds 2795.0s, 0 failed"); later commits change spec.md only.
  The earlier run 46218562141 was success on 3585bb644, before the last two code commits, and does not count for this tree.
  The review loop ran 5 changed test files locally (1328 tests, 399.0s, 0 failed); no further local test run followed.
- Phase 1, 2026-11-28, ruling by agent-evals-74 (criteria owner: session; no criterion changes): assumed the seven
  Automated Verification lines can diff the run hash `4b1eb56fb` against `HEAD` → found the merge into this branch makes
  `HEAD` differ from that hash in files other than spec.md, so each line is false. Decision: each line diffs
  `4b1eb56fb331834dc8a6c00674685fe9cb850287` against the lane tip `8e1590ea51911f87122e1e54322d3c0c91722905`, and the
  Suite line says the comparison is with that lane tip.
- Phase 1, 2026-11-28, ruling by agent-evals-74 (criteria owner: session; no criterion changes): the branch-wide smell
  pass widened the change past the Out list. The branch-exit and standalone scope words moved from `handback.py` to
  `lib/review_scope_names.py`, and `review_fix.py`, `review_launch.py`, `review_loop_main.py`, `verify-log`
  and `refactor_flow.py` import them. Decision: accept it, so the Python scripts have one owner for each word. The
  /review of it stopped at its cap with one open finding, the new module's docstring; it was accepted and fixed by hand.
- Phase 1, 2026-11-28, ruling by agent-evals-74 (criteria owner: session; no criterion changes): the branch review asked
  whether an approval or wanted ask that a resumed run files again keeps the identity of the run that first filed it.
  Decision: it does. `approval_asks_store.py` saves the identity, and `review_loop_ruled.py` restores it, so both files
  are in scope.
