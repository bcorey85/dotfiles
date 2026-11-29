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

- [ ] **Row tests**: handback rows - `python3 tests/parallel_tests.py test_handback.py`
- [ ] **Review-fix tests**: outcome rows - `python3 tests/parallel_tests.py test_review_fix_script.py`
- [ ] **Phase ask tests**: outcome rows - `python3 tests/parallel_tests.py test_phase_asks.py`
- [ ] **Loop tests**: packet, stop row and run rows - `python3 tests/parallel_tests.py test_review_loop_script.py`
- [ ] **Fix-induced tests**: the hand-built run row - `python3 tests/parallel_tests.py test_fix_induced.py`
- [ ] **Suite**: the script-tests CI run whose headSha is the pushed hash concludes success - `test "$(gh run list -w script-tests.yml -c "$(git rev-parse HEAD)" --json conclusion --jq '.[0].conclusion')" = success`
- [ ] **Lint**: the changed files - `bash tests/lint.sh claude/.claude/scripts/review/handback.py claude/.claude/scripts/review/review_loop_script.py claude/.claude/scripts/review/review_loop_packet.py claude/.claude/scripts/review/review_loop_intake.py claude/.claude/scripts/review/review_loop_post_cap.py claude/.claude/scripts/review/review_loop_main.py tests/scripts/test_handback.py tests/scripts/test_review_fix_script.py tests/scripts/test_phase_asks.py tests/scripts/test_review_loop_script.py tests/scripts/test_fix_induced.py`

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
  CI runs the same `bash tests/run.sh`. The orchestrator holds no user sign-off for that instruction.
