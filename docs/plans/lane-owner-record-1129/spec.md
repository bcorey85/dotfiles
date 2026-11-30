# The lane file records the live owner, and cut-off lanes go on after a crash

> Ticket: ./00-ticket.md (three queue items)
> Research: ./02-research.md (goal-blind, produced before design began)
> Decisions: ./03-decisions.md (the design-resolution ledger)
> Date: 2026-11-29

<!-- Source precedence: on anything concrete, THIS file wins over the ledger (which records why, not what). A disagreement between them is a spec bug — report it. -->

## Summary

The lane file gains an optional `orchestrator` session id. `herdr-worktree` writes it, `herdr-lane-resume --reown` rewrites it, and `lane-status --git` resolves it to a live name at read time. A transcript classifier feeds a new command, `herdr-lane-continue`, which lists each lane's last turn and then prompts each cut-off lane once.

## Phase Status

- [x] Phase 1: The lane file records its owner, reown rewrites it, the listing follows it — contracts folded in, independent slice — atomic: an older reader refuses the new field, so writer, reader, reown and listing land together (risk: low)
- [x] Phase 2: herdr-lane-continue lists each lane's last turn — atomic: the classifier has no observable result without the listing (risk: low)
- [x] Phase 3: Each cut-off lane is prompted once (risk: high)
- [x] Phase 4: Close pass — /close-branch parallel review, one fix, fix-diff gate, recap (risk: high)

## Decisions

1. Field grammar — optional `orchestrator`, non-empty text, absent when unknown.
2. Who supplies the id — `session_pane.py sender` prints `session_id` beside `name`; `herdr-worktree` passes it.
3. Reown command — `herdr-lane-resume --reown <lane> <session>` over a `lanes.py set-orchestrator` verb; live id or name; refusals change nothing; no herdr call, no message.
4. Listing — `lane-status --git`.
5. `reports_to` after a reown — rewritten with the new owner's current name in the same locked write; an unnamed new owner is refused.
6. Owner liveness — a row in `live_session_rows`.
7. Classifier home — new `lib/cut_off_turn.py`.
8. Crash evidence — record shapes only. Trade-off: a hand-stopped background task on a finished lane costs one needless prompt.
9. Mid-turn cuts — decided by the ordered list in Phase 2.
10. Command — new `scripts/.local/bin/herdr-lane-continue`, no flags.
11. Safe prompts — idle or done, cut off, clean screen, re-checked before each send; screen helpers move to `lib/claude_pane_screen.py`.
12. Once-only state — `herdr-lane-continue.prompted`, saved after each send, under a lock.
13. Which pane — superseded by 23.
14. Shared bash helpers — none changes.
15. Name source — registry `name`.
16. Owner clear, phase change, replayed brief — not tracked.
17. Backfill — none.
18. Corrupt once-state — stop before any send, exit 2.
19. Exit codes of `herdr-lane-continue` — 0, 1 when a send failed, 2 when it could not run.
20. Prompt text — the `PROMPT` constant in Phase 3.
21. API error under a stopped notification — listed, prompted by neither tool.
22. Shared predicate — `script_utils.is_api_error_record`, extracted from `last_api_error`; `is_waiting` and `herdr_api` move to `herdr_agents.py`.
23. Pane fallback — the single agent in the worktree counts only when the lane's `session_id` is empty.
24. Unanswered records — a trailing prompt, peer message, meta record or notification is cut off; a command or shell echo and a compaction summary are not judged.
25. Prose question — an `end_turn` whose last line holds a `?`, or an unanswered question tool, is question pending. A later typed prompt or peer message answers a prose question, never a question tool.
26. Typed-prompt readers — same standing as `RESUME_PROMPT`.
27. Torn line — not judged after the decided record, ignored before it.
28. Failures in the send step — named per lane, the run goes on, exit 1; the state write merges one key.
29. The record below a trailing notification or meta record decides; only a finished `end_turn` below one turns cut off (line 11).
30. Own prompt — while the command's own prompt is the last record, the lane is not judged.

## Approaches Considered and Not Taken

Three.

- Store the owner's name and fix it on rename: no rename event reaches a script, and names are reused, so the record points at the wrong live session.
- Put the crash resume in the `herdr-wake-limited` timer: it prompts within two minutes of a restart, before anyone sees a list.
- Classify from herdr status and idle time: a finished and a cut-off lane are both idle.

## Constraints

- One lane file writer: `lib/lane_entries.py`. One malformed lane file breaks the listing of all lanes, so every write goes through `_write` under `_locked`. `exercised` (read in the tree)
- Existing lane files lack the field and stay readable. Reader and writer land in one commit. `exercised`
- `lib/lane-env.zsh` reads the `worktree` line of the indent-2 form, which stays. `exercised`
- Text sent by `herdr agent prompt` reads as typed input to the transcript readers, so the prompt holds no approval and no git word. `declared-only`
- The transcript shapes are in `03-decisions.md` under "Transcript shapes at a real crash". `exercised` (labels-only scan). Phase 3 states the prompt rules.
- Python 3.10, standard library only; bash 3.2 forms; all four platforms. No new dependency.
- Never edit a CLAUDE.md, `settings.json`, `orchestration.md`, or a skill or agent prompt. Proposed lines go in the final report.
- Fixtures hold made-up text only. No test touches the real herdr server, lane files, session registry, transcripts or origin. No live `herdr-worktree`, `herdr-lane-resume` or `herdr-lane-continue` run.
- No full suite on this machine (user ruling 2026-11-28). Every test command below runs under `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=8G -p MemorySwapMax=0`, after `free -g` shows 8 GB available. The GitHub script-tests run on the pushed hash covers the rest.
- Each phase adds one change file made with `build_changes.py new`, regenerates the pages with `--root <worktree>/docs/changes` (`~/agent-evals/bin/build_changes.py`), and commits both.

## External Contracts

- herdr agent rows: `agent_status` values `idle` and `done` mean waiting; `blocked` means a permission answer or a question. Broken: a prompt lands in a dialog. `exercised` (wake-limited runs on it)
- `herdr-api agent prompt <pane> <text>` submits text; failure prints nothing usable and returns None through `herdr_api`. `exercised` (wake-limited)
- Claude Code transcript records after `claude --resume`: the three shapes in `03-decisions.md`. A changed shape reads as not judged and is never prompted. `exercised`
- Registry rows `~/.claude/sessions/*.json`: `sessionId`, `name`, `pid`. `exercised`

## Approach

- Owner: `lane_entries` stores, `session_registry` resolves, `lane_status` prints, `lanes.py` joins them for a reown.
- Cut-off: `cut_off_turn` judges a transcript, `herdr-lane-continue` lists and prompts.
- CLI contracts:
  - `lanes.py add ... [--orchestrator ID]`: output and exits as today; a refused value exits 2.
  - `lanes.py set-orchestrator NAME SESSION`: prints `{"changed", "orchestrator", "reports_to", "previous", "previous_name"}`; exit 1 for no such lane, a session not resolved, or an unnamed session; 2 as today.
  - `session_pane.py sender`: `{"name", "session_id"}` when found; not found is unchanged.
  - `herdr-lane-resume --reown LANE SESSION`: `<lane>: owner <old> -> <new name> (<new id>)`, or `<lane>: already owned by <name> (<id>)`. `<old>` is `previous_name`, else `<previous> (gone)`, else `none recorded`. Exit 0, else 1.
  - `lane-status --git`: the line ends `owner <name> (live)`, `owner <id> (live)`, `orchestrator gone (<id>)`, or `reports_to <name or ->`.
  - `herdr-lane-continue`: one `<lane>: <kind or reason>` line per lane entry, then one outcome line per cut-off lane.

## Dependencies

No package. Internal modules to build on:

- `lane_entries._locked`, `_existing_entry`, `_write`, `_is_non_empty_text`
- `session_registry.live_session_rows`, `row_for_session_id`, `session_display_name`
- `herdr_agents.claude_agents`, `agents_in`, `herdr_agent_session_id`, `herdr_agent_transcript`, `PaneCallError`
- `script_utils.transcript_tail_lines`, `transcript_record`, `record_blocks`, `CONVERSATION_RECORD_TYPES`, `write_text_atomically`, `xdg_state_home`
- `loop_transcript.INTERRUPT_PREFIX`, `block_texts`; `code_context.SYNTHETIC_MODEL`; `api_error_stop.API_ERROR`
- `file_lock.hold_exclusive`, `LockTimeoutError`

## Acceptance Criteria

- **Criteria file**: `acceptance-criteria.md` beside the plan

## Implementation Plan

Paths below are repo-relative.

## Phase 1: The lane file records its owner, reown rewrites it, the listing follows it

### Overview

Ticket items 1 and 2.

### Changes Required:

#### 1. Lane entry

**File**: `claude/.claude/scripts/lib/lane_entries.py`
**Changes**:
- `OPTIONAL_FIELDS = ("base_commit", "orchestrator")`; `FIELD_RULES["orchestrator"] = (_is_non_empty_text, "a session id, a non-empty string")`.
- `add_entry(..., base_commit=None, orchestrator=None)` stores the key only when it is not None.
- `OwnerChange(NamedTuple)`: `changed: bool`, `previous: str | None` (the orchestrator id before the call), `previous_reports_to: str` (the name recorded before the call). Both previous values are read under the same lock as the write.
- `set_orchestrator(name, session_id, reports_to) -> OwnerChange`: under `_locked()` read `_existing_entry(name)`, build the updated entry with both fields, return `changed` False with no write when equal, else `_write`. A same id with a renamed owner is a change. No session lookup in this module.

#### 2. Session lookup

**File**: `claude/.claude/scripts/lib/session_registry.py`
**Changes**:
- `class SessionLookupError(Exception)`: its message says why and lists the live names.
- `live_row(name_or_id) -> dict`: empty text refuses. Rows need a non-empty string `sessionId`. An exact id match first. Else a name match: one distinct id returns its row, several distinct ids refuse, none refuses. Several rows of one id are one session.

#### 3. CLI and sender

**Files**: `claude/.claude/scripts/tools/lanes.py`, `claude/.claude/scripts/tools/session_pane.py`
**Changes**:
- `lanes.py`: `--orchestrator` on `add`; verb `set-orchestrator` with positionals `name` and `session`; `run_set_orchestrator(args)` reads the lane first, then `live_row`, then `session_display_name`, refuses an unnamed session, then calls `lane_entries.set_orchestrator`. `previous_name` is, in this order: null when `previous` is null; when `previous` equals the new id, `previous_reports_to`, or the id when that is empty; else the live name of `previous`; else its id when a live row holds it with no name; else null. `main` maps `SessionLookupError` to exit 1. `runners` and the docstring verbs name it.
- `session_pane.py`: `found(session_id, name)`; both `sender()` paths pass the id they resolved the name from.

#### 4. Lane scripts

**Files**: `scripts/.local/bin/herdr-worktree`, `scripts/.local/bin/herdr-lane-resume`
**Changes**:
- `herdr-worktree`: read the `sender` reply once, take `claimant` from `.name // empty` and `claimant_id` from `.session_id // empty`, each with the existing empty fallback; `add ... ${claimant_id:+--orchestrator "$claimant_id"}`. The header comment names the field.
- `herdr-lane-resume`: a usage line; `reown_lane <lane> <session>`; a `--reown)` case before `-*)` that needs exactly two non-empty arguments that do not start with `-`. `lane_entry` first, so an unknown lane lists the known ones; then `"$lanes_cli" set-orchestrator`, its stderr passed through; print from its JSON with jq. No herdr or herdr-api call on this path.

#### 5. Listing

**File**: `claude/.claude/scripts/tools/lane_status.py`
**Changes**: `owner_text(lane) -> str`. No field: `reports_to <name or ->`. Else `row_for_session_id` decides liveness and `session_display_name(id) or id` is the label. Used at the three suffixes of `lane_git_line`; the docstring `--git` lines name the forms.

#### 6. Tests and change file

**Files**: `tests/scripts/test_lane_entries.py`, `tests/scripts/test_session_registry.py`, `tests/scripts/test_lanes.py`, `tests/scripts/test_session_pane.py`, `tests/scripts/test_herdr_worktree.py`, `tests/scripts/test_herdr_lane_resume.py`, `tests/scripts/test_lane_status.py`, `docs/changes/notes/`, `docs/changes/changelog.md`, `docs/changes/fixes-by-script.md`, `docs/changes/index.md`, `docs/changes/in-progress.md`, `docs/changes/ruled-out.md`, `docs/changes/what-worked.md`
**Changes**:
- `test_lane_entries.py`: `test_orchestrator_is_stored_only_when_given`, `test_an_empty_or_non_utf8_orchestrator_is_refused`, `test_set_orchestrator_writes_the_owner_and_reports_to_and_returns_the_previous_owner`, `test_set_orchestrator_with_the_same_owner_changes_nothing`, `test_set_orchestrator_refreshes_the_name_of_a_renamed_owner`, `test_set_orchestrator_of_an_unknown_lane_raises`.
- `test_session_registry.py`: `test_live_row_matches_an_id_before_a_name`, `test_live_row_matches_a_name`, `test_live_row_refuses_a_dead_session_and_lists_live_names`, `test_live_row_refuses_a_name_two_sessions_hold`, `test_live_row_reads_two_rows_of_one_id_as_one_session`, `test_live_row_refuses_an_empty_argument`.
- `test_lanes.py`: `test_add_with_an_orchestrator_stores_it`, `test_set_orchestrator_prints_the_new_and_previous_owner`, `test_set_orchestrator_prints_an_unnamed_live_old_owner_by_id`, `test_set_orchestrator_to_the_same_owner_prints_changed_false`, `test_set_orchestrator_refusals_leave_the_file_unchanged` (dead, unnamed), `test_set_orchestrator_of_an_unknown_lane_exits_1`. Sets `CLAUDE_CONFIG_DIR`, so no real registry is read.
- `test_session_pane.py`: the exact dicts gain `session_id`.
- `test_herdr_worktree.py`: `test_the_lane_entry_holds_the_sender_session_id`; the unnamed-sender tests also assert no `orchestrator` key; `test_a_lane_started_by_a_and_reowned_to_b_lists_b_as_its_live_owner` runs `herdr-worktree` as A, `herdr-lane-resume --reown` to B, then `lane_status.py --git` by subprocess, and reads A before and B after.
- `test_herdr_lane_resume.py`: `test_reown_prints_the_old_and_new_owner`, `test_reown_to_the_same_owner_says_so_and_exits_0`, `test_reown_of_a_renamed_owner_prints_the_old_recorded_name`, `test_reown_makes_no_herdr_call` (herdr and tuios env, with stubs that write a marker file on any call), `test_reown_to_a_dead_session_changes_nothing`, `test_reown_of_an_unknown_lane_lists_the_known_lanes`, `test_reown_needs_exactly_a_lane_and_a_session`.
- `test_lane_status.py`: `test_a_live_owner_is_printed_by_name`, `test_a_gone_owner_is_printed_as_orchestrator_gone`, `test_a_live_owner_with_no_name_is_printed_by_id`, `test_the_printed_owner_follows_the_session_id_through_a_rename` (the row is renamed and another session takes the old name).
- One change note (kind fix; `test` names the item 1 test).

### Success Criteria

A lane started by A and reowned to B lists B as its live owner, and the takeover makes no herdr call. The printed owner follows the session id through a rename, and a gone owner prints as orchestrator gone.

#### Automated Verification:

- [x] **Test-verified**: the touched test files pass — `python3 tests/parallel_tests.py test_lane_entries.py test_session_registry.py test_lanes.py test_session_pane.py test_herdr_worktree.py test_herdr_lane_resume.py test_lane_status.py`
- [x] **Test-verified**: the takeover test exists (presence check) — `rg -n "def test_a_lane_started_by_a_and_reowned_to_b_lists_b_as_its_live_owner" tests/scripts/test_herdr_worktree.py`
- [x] **Test-verified**: the rename test exists (presence check) — `rg -n "def test_the_printed_owner_follows_the_session_id_through_a_rename" tests/scripts/test_lane_status.py`
- [x] **Lint/type-verified**: lint is clean — `bash tests/lint.sh claude/.claude/scripts/lib/lane_entries.py claude/.claude/scripts/lib/session_registry.py claude/.claude/scripts/tools/lanes.py claude/.claude/scripts/tools/session_pane.py claude/.claude/scripts/tools/lane_status.py tests/scripts/test_lane_entries.py tests/scripts/test_session_registry.py tests/scripts/test_lanes.py tests/scripts/test_session_pane.py tests/scripts/test_herdr_worktree.py tests/scripts/test_herdr_lane_resume.py tests/scripts/test_lane_status.py`

#### Manual Verification:

N/A: the live scripts are not run on this machine by the orchestrating session's instruction.

**Size estimate**: 120 production, 280 test lines.

---

## Phase 2: herdr-lane-continue lists each lane's last turn

### Overview

Ticket item 3, the list. Nothing is prompted in this phase.

### Changes Required:

#### 1. Shared predicates

**Files**: `claude/.claude/scripts/lib/script_utils.py`, `claude/.claude/scripts/lib/herdr_agents.py`, `claude/.claude/scripts/lib/user_prompts.py`, `scripts/.local/bin/herdr-wake-limited`
**Changes**:
- `user_prompts.ECHO_PREFIXES = ("<bash-input>", "<bash-stdout>", "<bash-stderr>", "<local-command-")`, split out of `NOT_TYPED_PREFIXES`, which becomes `ECHO_PREFIXES` plus the other three entries in their order; no behavior change.
- `script_utils.is_api_error_record(record) -> bool` (`isApiErrorMessage is True`), called by `last_api_error`; no behavior change.
- `is_waiting(agent)` moves unchanged from `herdr-wake-limited` to `herdr_agents.py`; wake-limited imports it and keeps `import herdr_agents`.

#### 2. Classifier

**File**: `claude/.claude/scripts/lib/cut_off_turn.py`
**Changes** (new):
- `CUT_OFF = "cut off"`, `FINISHED = "finished"`, `API_ERROR` (imported), `INTERRUPTED = "interrupted"`, `QUESTION_PENDING = "question pending"`, `NOT_JUDGED = "not judged"`; `TAIL_BYTES = 1 << 20`; `QUESTION_TOOLS = ("AskUserQuestion", "ExitPlanMode")`.
- `TAG_PREFIXES = user_prompts.ECHO_PREFIXES + ("<command-",)`; `PROMPT_MARKER = "[automatic, from herdr-lane-continue]"`.
- `LastTurn(NamedTuple)`: `kind: str`, `uuid: str | None` (the last conversation record's uuid).
- Terms. A conversation record is a user or assistant record that is no sidechain record. The **last record** is the newest one. A **passed record** is one of: a task-notification of any status, a tagged record, a meta record, a synthetic reply. The **decided record** is the newest conversation record that is not a passed record. A tool_result, a peer message, an interrupt and a compaction summary are never passed, even when marked meta.
- `judge_last_turn(transcript_path) -> LastTurn`. The first line that applies is the answer:
  1. The path is missing, reading it raises OSError, the tail holds no conversation record, or the last record has no uuid: not judged.
  2. The last record is a tagged record, a compaction summary, or the command's own prompt (text that starts with `PROMPT_MARKER`): not judged.
  3. No decided record is in the tail, or a torn nonblank line stands after it: not judged. A torn line before it is ignored.
  4. The decided record is an API-error record: API error.
  5. It is an interrupt: interrupted.
  6. It is a compaction summary: not judged.
  7. It is no `end_turn`, and `pending_calls(...).names` holds a name of `QUESTION_TOOLS`: question pending.
  8. It is a tool_result, and `pending_calls(...).unmatched` is true: not judged.
  9. It is an assistant `end_turn` with no text: not judged.
  10. It is an assistant `end_turn` whose last non-blank text line holds a `?`: question pending.
  11. It is an assistant `end_turn`, and a passed user record that is not tagged follows it: cut off.
  12. It is an assistant `end_turn`, and any other passed record follows it: not judged.
  13. It is an assistant `end_turn`: finished.
  14. It is an assistant record with `stop_reason` null or `tool_use`: cut off.
  15. It is any other assistant record: not judged.
  16. It is a user record whose content is a non-empty string or list (a tool_result, a typed prompt, a peer message): cut off.
  17. Anything else: not judged.
- `read_tail(lines) -> list`: each nonblank line newest first, as its conversation record or the `TORN` marker; other record types and sidechain records are left out.
- `is_task_notification(record)`: a user record with `origin.kind == "task-notification"`, or with text that starts with `<task-notification`.
- `is_tagged(record)`: a user record with no tool_result whose first text starts with one of `TAG_PREFIXES`.
- `is_meta(record)`: a user record with `isMeta`, no tool_result, and no origin, or an origin kind other than `peer` and `human`.
- `is_synthetic(record)`: an assistant record whose model is `SYNTHETIC_MODEL` and that is no API-error record.
- `is_interrupt(record)`: a user record with a text that starts with `INTERRUPT_PREFIX`.
- `is_passed(record)`: not an interrupt, a compaction summary (`isCompactSummary`) or a tool_result, and one of the four passed forms. A tool_use in a synthetic reply is no call.
- `PendingCalls(NamedTuple)`: `names: set`, `unmatched: bool`. `pending_calls(records, decided) -> PendingCalls`: `names` holds the tool names of every call after the newest `end_turn` that no tool_result in the tail answers; for a decided tool_result, plus the in-tail calls answered by the run of consecutive tool_result records that ends at it. `unmatched` is true when any result of that run answers a call not in the tail.
- `ends_on_question(record)`: the last non-blank line of the record's text blocks holds a `?`.

#### 3. The command

**File**: `scripts/.local/bin/herdr-lane-continue`
**Changes** (new, executable, Python; toolkit lib path and PATH set as wake-limited does):
- `lane_agent(lane, agents) -> (agent or None, reason)`. With a recorded `session_id`: the one agent whose session id equals it; none: `not judged (its session is not running)`; several: `not judged (several panes run its session)`. With an empty `session_id`: the single Claude agent inside the worktree; none: `not judged (no session)`; several: `not judged (several sessions in the worktree)`.
- `judge_lane(lane, agents) -> JudgedLane`, a NamedTuple `(text, agent, turn)`: no agent: the reason, `turn` None; an agent that is not waiting: its status, `turn` None; an agent with no transcript: `not judged`, `turn` None; else `judge_last_turn` on its transcript, `text` its kind.
- `main(argv)`: `-h` and `--help`; any other argument exits 2. Reads lane entries and agents once. A lane file error or an agent list error exits 2 with the message.

#### 4. Tests and change file

**Files**: `tests/scripts/test_cut_off_turn.py`, `tests/scripts/test_herdr_lane_continue.py`, `tests/scripts/test_script_utils.py`, `tests/scripts/test_herdr_agents.py`, `tests/scripts/test_herdr_wake_limited.py`, `docs/changes/notes/`, `docs/changes/changelog.md`, `docs/changes/fixes-by-script.md`, `docs/changes/index.md`, `docs/changes/in-progress.md`, `docs/changes/ruled-out.md`, `docs/changes/what-worked.md`
**Changes**:
- `test_cut_off_turn.py` (new): `test_a_notification_of_any_status_after_end_turn_is_cut_off`, `test_a_meta_record_after_end_turn_is_cut_off`, `test_a_mid_turn_crash_with_a_synthetic_reply_is_cut_off`, `test_a_trailing_tool_result_or_tool_use_is_cut_off`, `test_an_assistant_record_with_no_stop_reason_is_cut_off`, `test_another_stop_reason_is_not_judged`, `test_an_unanswered_typed_prompt_or_peer_message_is_cut_off`, `test_end_turn_with_only_other_records_after_is_finished`, `test_a_pending_question_tool_is_question_pending` (tool_use, tool_result, beside another call, two results in a row, under a notification), `test_a_question_tool_before_the_last_end_turn_is_ignored`, `test_an_end_turn_that_closes_on_a_question_is_question_pending` (alone, under a notification, under a meta record), `test_a_question_mark_above_the_last_line_is_no_question`, `test_a_prose_question_answered_by_a_typed_prompt_is_cut_off`, `test_the_commands_own_prompt_as_the_last_record_is_not_judged`, `test_the_commands_own_prompt_under_a_notification_is_cut_off`, `test_a_result_of_a_call_outside_the_tail_is_not_judged` (the decided result, an earlier result of its run, and beside an unanswered question tool: question pending), `test_an_interrupt_is_interrupted` (last, and under a notification), `test_an_api_error_last_or_under_a_notification_is_api_error`, `test_an_answer_after_the_notification_is_finished`, `test_a_compaction_summary_is_not_judged`, `test_a_command_local_command_or_shell_echo_record_is_not_judged`, `test_a_tagged_record_marked_meta_is_not_judged`, `test_a_synthetic_reply_after_end_turn_is_not_judged`, `test_an_end_turn_with_no_text_is_not_judged`, `test_a_torn_line_after_the_decided_record_is_not_judged`, `test_a_torn_line_before_the_decided_record_is_ignored`, `test_a_missing_or_empty_transcript_is_not_judged`, `test_a_record_with_no_uuid_is_not_judged`, `test_sidechain_records_are_left_out`, `test_the_uuid_is_the_last_conversation_records`.
- `test_herdr_lane_continue.py` (new; stub `herdr-api`, own HOME, state and config folders): `test_it_lists_a_cut_off_and_a_finished_lane`, `test_the_session_id_match_wins_over_another_agent_in_the_worktree`, `test_an_empty_session_id_takes_the_single_agent_in_the_worktree`, `test_an_empty_session_id_with_two_agents_is_not_judged`, `test_a_lane_with_no_agent_is_not_judged`, `test_an_unknown_argument_exits_2`, `test_a_failed_agent_list_or_a_bad_lane_file_exits_2`.
- `test_script_utils.py`: `test_is_api_error_record`. `test_herdr_agents.py`: `test_is_waiting_is_true_for_idle_and_done_only`. `test_herdr_wake_limited.py`: only a reference to a moved name.
- One change note.

### Success Criteria

The command lists a cut-off lane as cut off and a finished lane as finished, from the transcript's last records.

#### Automated Verification:

- [x] **Test-verified**: the touched test files pass — `python3 tests/parallel_tests.py test_cut_off_turn.py test_herdr_lane_continue.py test_script_utils.py test_api_error_stop.py test_user_prompts.py test_herdr_agents.py test_herdr_wake_limited.py`
- [x] **Build-verified**: the command is executable — `test -x scripts/.local/bin/herdr-lane-continue`
- [x] **Lint/type-verified**: lint is clean — `bash tests/lint.sh claude/.claude/scripts/lib/cut_off_turn.py claude/.claude/scripts/lib/script_utils.py claude/.claude/scripts/lib/herdr_agents.py claude/.claude/scripts/lib/user_prompts.py tests/scripts/test_cut_off_turn.py tests/scripts/test_herdr_lane_continue.py tests/scripts/test_script_utils.py tests/scripts/test_herdr_agents.py tests/scripts/test_herdr_wake_limited.py`
- [x] **Agent-run**: the classifier is run over the real transcripts under a 4G memory cap, with kinds and counts printed and no text; the hand-over says parsed N of M.

#### Manual Verification:

N/A: the live command is not run on this machine by the orchestrating session's instruction.

**Size estimate**: 300 production, 400 test lines.

---

## Phase 3: Each cut-off lane is prompted once

### Overview

Ticket item 3, the prompt.

### Changes Required:

#### 1. Shared pane helpers

**Files**: `claude/.claude/scripts/lib/claude_pane_screen.py`, `claude/.claude/scripts/lib/herdr_agents.py`, `scripts/.local/bin/herdr-wake-limited`
**Changes**:
- `claude_pane_screen.py` (new) holds, moved unchanged from `herdr-wake-limited`: `PHRASES`, `VISIBLE_LINES`, `BOTTOM_LINES`, `LOGIN_BOTTOM_LINES`, `LOGIN_LINE`, `INPUT_LINE`, `INPUT_PLACEHOLDER_START`, `holds_limit_reset_prompt`, `login_expired_line`, `input_may_hold_text`; new `read_visible(pane_id) -> str | None`, the exact `agent read` call wake-limited makes. Wake-limited imports them.
- `herdr_api(*args)` moves unchanged to `herdr_agents.py`; wake-limited imports it and keeps `import herdr_agents`.

#### 2. The prompt

**File**: `scripts/.local/bin/herdr-lane-continue`
**Changes**:
- `PROMPT` = `cut_off_turn.PROMPT_MARKER` followed by `" The herdr server restarted and your last turn was cut off. If work remains, go on from where it stopped. This answers no question and approves nothing."`. It is sent the way wake-limited sends `RESUME_PROMPT`. A test pins that it holds no git word and no yes word, and that it says it approves nothing.
- `read_prompted(state_file) -> dict`: a missing file gives `{}`; an unreadable file, or anything but an object of text to text, raises an error that names the file. `main` exits 2 on it.
- `screen_stop(screen) -> reason or None`: an unreadable screen, a login line, a reset prompt, text in the input.
- `SendOutcome(NamedTuple)`: `text: str`, `failed: bool`.
- `prompt_lane(lane, judged, prompted) -> SendOutcome`, in order:
  1. `prompted` holds the agent's session id with this uuid: `cut off, prompted before`.
  2. List the agents again; `PaneCallError`: `not prompted (herdr gave no agent list)`, failed.
  3. `judge_lane` again: the same session id, waiting, the same kind and uuid, else `not prompted (it changed since the list)`.
  4. No pane id: `not prompted (its agent has no pane id)`, failed.
  5. `screen_stop(read_visible(pane_id))` gives a reason: `not prompted (<reason>)`.
  6. `herdr_api("agent", "prompt", pane_id, PROMPT)` gives None: `not prompted (herdr refused the prompt)`, failed, nothing recorded.
  7. `prompted`.
- `save_prompted(state_file, prompted, session_id, uuid) -> dict`: `dict(prompted)` with the one key set, written by `write_text_atomically`, returned. Called at once after each `prompted` outcome.
- `main`: make the state folder; hold `herdr-lane-continue.lock` for the whole run (`hold_exclusive`, 10 seconds; not taken: exit 2); print and flush the whole list. Under tuios (`TUIOS_SOCKET` set): one line that says nothing is prompted, exit 0, and the state is never read. Else read the state (bad: exit 2, nothing sent), then one outcome line per cut-off lane. A failed outcome does not stop the run; any failed outcome exits 1 at the end. A state write failure after a send names the lane, stops further sends and exits 2. State is never pruned.

#### 3. Tests and change file

**Files**: `tests/scripts/test_herdr_lane_continue.py`, `tests/scripts/test_claude_pane_screen.py`, `tests/scripts/test_herdr_agents.py`, `tests/scripts/test_herdr_wake_limited.py`, `docs/changes/notes/`, `docs/changes/changelog.md`, `docs/changes/fixes-by-script.md`, `docs/changes/index.md`, `docs/changes/in-progress.md`, `docs/changes/ruled-out.md`, `docs/changes/what-worked.md`
**Changes**:
- `test_herdr_lane_continue.py`: `test_only_the_cut_off_lane_is_prompted_and_the_finished_one_is_not`, `test_the_whole_list_is_printed_before_the_first_prompt`, `test_a_second_run_prompts_nobody` (transcript unchanged, and with the own prompt appended), `test_a_later_crash_gets_one_more_prompt`, `test_a_failed_send_records_nothing_exits_1_and_is_tried_next_run`, `test_a_failed_relist_is_not_prompted_and_exits_1`, `test_a_missing_pane_id_is_not_prompted_and_exits_1`, `test_the_run_goes_on_after_a_failed_lane`, `test_a_send_keeps_the_other_sessions_in_the_state`, `test_a_working_or_blocked_lane_is_not_prompted`, `test_a_login_reset_draft_or_unreadable_screen_is_not_prompted`, `test_question_pending_interrupted_and_api_error_are_not_prompted`, `test_a_lane_that_changes_between_the_list_and_the_send_is_not_prompted`, `test_a_bystander_session_in_the_worktree_is_not_prompted`, `test_tuios_prompts_nothing_says_so_and_reads_no_state` (with a corrupt state file), `test_a_held_lock_exits_2_and_prompts_nothing`, `test_a_corrupt_state_file_prints_the_list_exits_2_and_prompts_nothing`, `test_a_failed_state_write_stops_further_sends`, `test_the_prompt_names_itself_automatic_and_approves_nothing`, `test_the_prompt_holds_no_git_word_and_no_yes_word` (whole words: `git`, `commit`, `amend`, `push`, `merge`; `yes`, `yep`, `ok`, `okay`, `sure`, `agreed`, `accepted`, `approved`, `proceed`, `go ahead`).
- `test_claude_pane_screen.py` (new): one test per moved function, and `read_visible` with no answer. `test_herdr_agents.py`: a failed `herdr_api` call gives None. `test_herdr_wake_limited.py`: only references to moved names.
- One change note (`test` names the item 3 test).

### Success Criteria

After a restart one run prints every lane, then prompts each cut-off lane once; the finished lane, a lane that waits on a permission answer or a question, and a lane prompted before get nothing.

#### Automated Verification:

- [x] **Test-verified**: the touched test files pass — `python3 tests/parallel_tests.py test_herdr_lane_continue.py test_claude_pane_screen.py test_herdr_agents.py test_herdr_wake_limited.py test_cut_off_turn.py`
- [x] **Test-verified**: the prompt test exists (presence check) — `rg -n "def test_only_the_cut_off_lane_is_prompted_and_the_finished_one_is_not" tests/scripts/test_herdr_lane_continue.py`
- [x] **Lint/type-verified**: wake-limited holds no copy of a moved name (ban: no match) — `rg -n "^(PHRASES|VISIBLE_LINES|BOTTOM_LINES|LOGIN_BOTTOM_LINES|LOGIN_LINE|INPUT_LINE|INPUT_PLACEHOLDER_START)\s*=|^def (holds_limit_reset_prompt|login_expired_line|input_may_hold_text|is_waiting|herdr_api)\(" scripts/.local/bin/herdr-wake-limited`
- [x] **Lint/type-verified**: lint is clean — `bash tests/lint.sh claude/.claude/scripts/lib/claude_pane_screen.py claude/.claude/scripts/lib/herdr_agents.py tests/scripts/test_herdr_lane_continue.py tests/scripts/test_claude_pane_screen.py tests/scripts/test_herdr_agents.py tests/scripts/test_herdr_wake_limited.py`

#### Manual Verification:

N/A: the live command is not run on this machine by the orchestrating session's instruction.

**Size estimate**: 190 new and 75 moved production lines, 360 test lines.

---

## Phase 4: Close pass

### Overview

`/close-branch` over the whole branch diff.

### Success Criteria

#### Automated Verification:

- [x] **Test-verified**: the touched test files pass — `python3 tests/parallel_tests.py test_lane_entries.py test_session_registry.py test_lanes.py test_session_pane.py test_herdr_worktree.py test_herdr_lane_resume.py test_lane_status.py test_cut_off_turn.py test_herdr_lane_continue.py test_script_utils.py test_api_error_stop.py test_user_prompts.py test_herdr_agents.py test_claude_pane_screen.py test_herdr_wake_limited.py`
- [x] **CI-verified**: the GitHub script-tests run 46286445493 on e44904e03 is green; later commits change spec.md only.
- [x] **Agent-run**: every reviewer finding is fixed, shown wrong, or put to the owner; the fix-diff gate passed; every acceptance criterion maps to a test or, for the manual-only one, to the live check the report defers; concentration counts are stated; the recap is delivered.

#### Manual Verification:

- [ ] Deferred to the user after the merge, named in the final report: one `install/stow` run per machine links `herdr-lane-continue`, then AC4 is read after a real herdr server restart with lanes cut off mid-run.

## Out of Scope

Backfill of old lane files; tracking an owner's `/clear`, a phase change by another session, or a replayed brief; branch claims; `code_wait` and `phase_start` resolving the id; a registry start-time check; wake-limited's behavior; lanes with no lane file; API errors under a stopped notification (listed, not prompted).

## Refactor Candidates

`lane_status.FINISHED_STATUSES` repeats the statuses of `is_waiting`. The `phase_start.derived_name_match` comment on the name source is stale. `tests/lint.sh` skips extensionless Python under `scripts/.local/bin`.

## Testing Strategy

Real scripts run by subprocess on scratch repos, a stub `herdr-api`, and temp state, config and home folders. The classifier's case table lives in `test_cut_off_turn.py`; reown name resolution in `test_session_registry.py`; each other entry point has one wiring test.

## Plan Deviations

2026-11-29, close pass (session-ruled, no acceptance criterion changed): four redundant tests dropped by the test-intent cull; their behaviors stay pinned by sibling tests.

2026-11-29, branch refactor (ruled by the lane session, no acceptance criterion changed): `herdr_agents.herdr_api` no longer moves unchanged. It and `herdr_reply` share one private call, with the same signatures and messages.

2026-11-29, owner check (ruled by agent-evals-c3-owner, a session, no acceptance criterion changed): decision 26 (R4) is superseded for `human_turn_lookup`: it refuses the herdr-lane-continue prompt (text starting with `cut_off_turn.PROMPT_MARKER`) as a user turn, in `claude/.claude/scripts/lib/human_turn_lookup.py` (`human_text`). Other herdr-sent prompts stay out of scope.

2026-11-29, simplify pass (ruled by the lane session, no acceptance criterion changed): `cut_off_turn.pending_calls` takes the newest-first records from the decided one on, with no `decided` parameter.

2026-11-29, `relaying_row` (ruled by the lane session, kept by agent-evals-c3-owner, a session; no acceptance criterion changed): `human_turn_lookup.relaying_row` keeps its own lookup and does not reuse `session_registry.live_row`. The review asks on it are rejected.

2026-11-29, decision-26 line (ruled by the user on 2026-11-29 in the pane of agent-evals-c3-owner, relayed by that session): the owner-check line above, whose first write the permission classifier denied, stays as it is.

2026-11-29, merge smell pass (ruled by agent-evals-6b, a session, not the user; no acceptance criterion changed): `cut_off_turn.is_own_prompt_text` is the one test for the herdr-lane-continue prompt. `_is_own_prompt` and `human_turn_lookup.human_text` both call it, so a prompt that follows a reminder block is read the same way by both. The decision-26 line above stays as it is. `lane_status` uses `herdr_agents.is_waiting` in place of its own list of finished statuses.
