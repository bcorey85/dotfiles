# Deny a second /code launch on a plan whose fork still runs

> Research: ./02-research.md (goal-blind, produced before design began)
> Decisions: ./03-decisions.md (the design-resolution ledger)
> Date: 2026-11-29

## Summary

A PreToolUse gate on `Skill` denies a main-session `code` launch when a code-fork of the same session and the same plan still runs, and names that fork for SendMessage. A small lib module lists the session's forks with their plans and tests from the fork's own transcript whether it runs. What the gate cannot tell passes.

## Phase Status

- [x] Phase 1: The launch gate (risk: low)
- [x] Phase 2: Close pass (closing-phases.md) (risk: high)

## Decisions

1. Where the gate lives — `gates/code_launch_gate.py`.
2. How the launches are read — new `lib/code_fork_runs.py`; `background_fork_id` moves out of `read_skill_fork`.
3. How args name a plan — the first word after an optional `resume` and `+` words, ending in `.md` (a sentence period after it is cut, decision 14); anything else passes.
4. The live test — the fork's last whole user or assistant record, with the process `startedAt`.
5. A fork idle on its own background work — passes.
6. What the deny says — agent id, plan, SendMessage, to replace it: SendMessage `stop`, fork_children.py, then TaskStop; denied every time.
7. The real hook event — `./skill-event.json`.
8. A tool-less assistant record — ended only when its `stop_reason` is not `tool_use`.

## Approaches Considered and Not Taken

- Ordering main-transcript events by timestamp: six event kinds; a self-woken fork leaves none.
- Extending `LoopTranscript` or `agent_finished`: they read the incident's resumed fork as finished, and 13 readers import them.
- A lock or state file in the run folder: stale after exit 137, no session identity.

## Constraints

- Edit no `settings.json`, CLAUDE.md, `lib/script_utils.py`, `review/review_loop_calls.py` or `review/review_fix*.py`.
- Python 3.10, standard library and existing lib modules only.
- Fail open: an error exits 0 with no decision and one stderr line that names the gate.
- Only add to `test_loop_transcript.py`, `test_open_child_gate.py` and `test_session_registry.py`; never edit a case in them.
- No full suite and no lint run on this machine; GitHub's script-tests run covers both.
- Incident on disk (exercised): fork a61e2c667f222252d ended, SendMessage resumed it, and its last record at the second launch (22:14:31.362) is an open `tool_use`. Meta `finished` and notifications are stale there.
- Claude Code writes a text or thinking block as its own record with `stop_reason: "tool_use"` before the call's record (exercised: 10,915 gaps, p95 6.2 s; no fork ever ended on one).
- The coder registers no hook. The lane session sends agent-evals-06 this line, and the ticket stays unmet live until the user runs it: `python3 ~/.claude/scripts/tools/settings_hook.py add ~/.claude/settings.json --event PreToolUse --matcher Skill --command "sh ~/.claude/scripts/tools/hook-python ~/.claude/scripts/gates/code_launch_gate.py"`.
- Owner line the lane session sends agent-evals-06 for `scripts/CLAUDE.md`: "A session's code-fork launches with their plan paths, and whether a code-fork still runs: `lib/code_fork_runs.py` (`code_forks`, `plan_path`, `fork_is_running`); when a session's process started: `lib/session_registry.py` `process_start_epoch`; the background forked Skill result: `lib/loop_transcript.py` `background_fork_id`."

## External Contracts

- PreToolUse `Skill` event (exercised: `./skill-event.json`, captured 2026-11-29): stdin JSON; a main-session call has no `agent_id`. A wrong field name makes the gate pass every launch.
- Deny line through `gate_refusal.emit_decision` (exercised by the existing gates).
- Transcript and registry row shapes, in `## Approach` (exercised on real files). A changed shape makes the gate pass.

## Approach

None persisted. The gate only reads these shapes (all exercised on real files):

- **Hook event:** `tool_name`, `tool_input.skill`, `tool_input.args`, `session_id`, `transcript_path`, `cwd`. `agent_id` is present only for a subagent's call.
- **Main transcript, call:** an assistant record with `cwd` and a `tool_use` block `{id, name: "Skill", input: {skill, args}}`.
- **Main transcript, result:** a user record with a `tool_result` block (`tool_use_id`) and `toolUseResult {status: "forked", background: true, agentId}`.
- **Fork:** `<session>/subagents/agent-<id>.jsonl`.
- **Registry row:** `startedAt` in epoch milliseconds.

Reuse:

| Unit | Location | Use |
|---|---|---|
| `mapped_file`, `records_forward`, `records_backward` | `lib/transcript_lines.py` | torn-tolerant reads of both transcripts |
| `makes_own_calls`, `record_blocks`, `block_input`, `subagent_transcript_path` | `lib/script_utils.py:1346, 1352, 1362, 1165` | record blocks; fork path. Import only |
| `is_interrupt` | `lib/loop_transcript.py:559` | interrupt record |
| `record_epoch` | `lib/api_error_stop.py:53` | record timestamp in epoch seconds, or None |
| `row_for_session_id` | `lib/session_registry.py:87` | the live row |
| `emit_decision` | `lib/gate_refusal.py` | deny line with the `[code-launch-gate]` tag |
| `main` of `wait_loop_gate.py` | `gates/wait_loop_gate.py` | fail-open and `CLAUDE_SKIP_HOOKS` shape |
| `INTERRUPT_SHAPES`, `interrupt_record`, `assistant_record` | `tests/scripts/test_loop_transcript.py:13-23` | tests |
| `register` | `tests/scripts/test_session_registry.py` | tests; add the `startedAt` rows beside it |

New units, and why nothing listed covers each:
- **`loop_transcript.background_fork_id`:** the existing shape test is inline in `read_skill_fork`. This moves it so both readers share it.
- **`session_registry.process_start_epoch`:** no script reads `startedAt`.
- **`code_fork_runs.plan_path`:** no reader of Skill args exists. `script_utils.first_absolute_path` searches free text, which decision 3 rejects.
- **`code_fork_runs.code_forks`:** `LoopTranscript` drops args and raises on a torn line.
- **`code_fork_runs.fork_is_running`:** `agent_finished` is sticky after a resume; `cut_off_turn.judge_last_turn` drops sidechain records.
- **`code_launch_gate.py`:** no PreToolUse `Skill` gate exists.

## Dependencies

- External packages: none.
- Internal modules: the Reuse table above.

## Implementation Plan

## Phase 1: The launch gate

### Overview

Add the gate, its lib module, the two small extractions and the tests.

### Changes Required:

**1. `lib/loop_transcript.py`.** Extract a module function above `class LoopTranscript`, with no behavior change:
- `background_fork_id(tool_use_result)`: the `agentId` when the value is a dict with `status == "forked"`, a truthy `background` and a truthy `agentId`; else None.
- `read_skill_fork` calls it, returns early on None, and keeps its block loop.

**2. `lib/session_registry.py`.** Add after `row_for_session_id`:
- `process_start_epoch(session_id)`: `startedAt / 1000` of the live row. None with no row, or when `startedAt` is not an int or float (a bool is neither).

**3. `lib/code_fork_runs.py`** (new). Docstring: owner of a session's code-fork launches, their plan paths, and whether a fork runs.
- `plan_path(args, cwd)`:
  - None unless `args` is a str.
  - Split on whitespace. Skip leading words that are `resume` (once) or start with `+`.
  - The next word, with trailing periods cut, must end in `.md`, else None.
  - Expand `~`. A path still relative needs a non-empty str `cwd`, else None. Join it and return `os.path.realpath`.
- `code_forks(session_transcript)`: list of `(agent_id, plan)` in launch order.
  - Open once with `mapped_file`.
  - Pass 1, `records_forward(mapped, b'"Skill"')`: for each assistant record that `makes_own_calls`, each `tool_use` block named `Skill` with `input.skill == "code"`. Map its id to `plan_path(args, record.get("cwd"))`.
  - Pass 2, `records_forward(mapped, b'"forked"')`: for each user record with a str `background_fork_id(record.get("toolUseResult"))`, each `tool_result` block whose id is mapped to a plan. Emit the pair.
  - Skip None plans.
- `fork_is_running(fork_transcript, process_start)`, in this order, each an early return:
  1. `process_start` is None → False.
  2. `mapped_file` raises FileNotFoundError → False. Other OSErrors pass through to the gate's fail-open.
  3. Records: `records_backward(mapped, b'"message"')`, keeping those that `makes_own_calls`. This skips a torn tail. None found → False.
  4. `is_interrupt(last)` → False.
  5. Last is an assistant record with no `tool_use` block and `message.stop_reason != "tool_use"` → False. An API error record (`stop_sequence`, text only) falls here and needs no branch of its own.
  6. Last holds a `tool_result` without truthy `is_error` whose call, found by reading on in the same iterator by `tool_use` id, is named `SubagentHandback` → False.
  7. `record_epoch(last)` is None, or is less than `process_start` → False.
  8. Otherwise True.
  - Never read the meta file or a notification. Put step 5 and step 6 in named helpers (`ends_turn`, `is_delivered_handback`) to hold the complexity limit.

**4. `gates/code_launch_gate.py`** (new). Use the header, `sys.path` lines and `main` in the shape of `wait_loop_gate.py`. The docstring says fail-open and why: a false deny blocks a launch.
- `running_forks(event, plan)`: agent ids from `code_forks(event["transcript_path"])` whose plan equals `plan` and whose `subagent_transcript_path` passes `fork_is_running`. Read `process_start_epoch(session_id)` once, before the main transcript; None → `[]`.
- `second_launch_reason(event)`: None when `tool_name` is not `Skill`, `agent_id` is set, `skill` is not `code`, `plan_path(args, cwd)` is None, or no fork runs. Test these before any file read.
- Deny text, one constant: `code-fork {ids} from this session still runs on {plan}. Send it the ruling or feedback with SendMessage to that agent id; do not launch a second run. To replace it, SendMessage it `stop` and wait for its stop, run python3 ~/.claude/scripts/code/fork_children.py <its id> (it names live agents and stops its /code review loop), TaskStop each agent it names (for a launch with no agent id yet, rerun it once it names one), then TaskStop the fork, then launch.`
- Several matches: all ids joined by `, `. No once-only record.

**5. Fixture** `tests/scripts/fixtures/hook_event_skill_code_launch.json`: a copy of `docs/plans/code-launch-gate-1129/skill-event.json`, unchanged. Tests load it and override only `session_id`, `transcript_path`, `cwd` and `tool_input.args`.

**6. `tests/scripts/test_code_launch_gate.py`** (new). Runs the hook by subprocess.
- Script path from `CODE_LAUNCH_GATE_SCRIPT`, default `toolkit_paths.GATES_DIR / "code_launch_gate.py"`.
- `CLAUDE_CONFIG_DIR` is a temp folder; `CLAUDE_SKIP_HOOKS` is removed.
- `setUp` writes the registry row (`os.getpid()`, `startedAt` an hour ago in ms), the main transcript with one launch of the plan, and a live fork whose tail is an open `tool_use` stamped a minute ago. Each pass test changes exactly one fact of that baseline.
- `assert_passes` requires empty stdout, empty stderr and exit 0.

RED for every test before the change: the gate file does not exist, so the subprocess exits 2 with `can't open file`. The deny tests then fail on the empty stdout, the pass tests on exit code and stderr.

| Test | Expects |
|---|---|
| `test_a_second_launch_on_the_plan_of_a_running_fork_is_denied` (ticket AC; subtests fresh and `resume`) | deny; reason starts `[code-launch-gate] ` and holds the fork id, the plan's real path, `SendMessage`, `TaskStop` |
| `test_a_launch_after_the_fork_ends_passes` (ticket AC; same fixture, then `end_turn` appended) | first call denies, second passes |
| `test_a_denied_launch_is_denied_again` | deny twice |
| `test_a_finished_fork_that_sendmessage_resumed_is_denied` (incident: `end_turn`, isMeta user record with origin `coordinator`, `tool_use`; meta `finished: true`; main transcript holds a `completed` notification) | deny |
| `test_relative_and_absolute_spellings_of_one_plan_match` (first launch relative to its record's cwd, second absolute, and through a symlink) | deny |
| `test_two_running_forks_of_the_plan_are_both_named` | deny with both ids |
| `test_a_launch_of_another_plan_passes` | pass |
| `test_a_fork_of_another_session_is_no_match` (live fork under another session's transcript) | pass |
| `test_free_text_that_names_the_plan_file_passes` (first launch, then second launch, as subtests) | pass |
| `test_a_launch_with_no_plan_path_passes` (subtests: no args, pathless `resume go on`) | pass |
| `test_another_skill_or_a_subagents_call_passes` (subtests: `skill: review`, `agent_id` set) | pass |
| `test_a_foreground_code_run_is_no_match` (result without `background`) | pass |
| `test_a_session_with_no_readable_start_passes` (subtests: no row, row without `startedAt`) | pass |
| `test_a_torn_line_in_the_main_transcript_does_not_hide_the_fork` | deny |
| `test_repeat_lines_are_no_launches` (call and result only as `api-request-blob` records) | pass |
| `test_skip_hooks_turns_the_gate_off` | pass |
| `test_an_unreadable_transcript_fails_open_and_names_the_gate` (subtests: main transcript missing; a directory at the fork transcript's path) | empty stdout, exit 0, stderr holds `code_launch_gate:` |
| `test_a_broken_event_fails_open_and_names_the_gate` (non-JSON stdin) | empty stdout, exit 0, stderr holds `code_launch_gate:` |

**7. `tests/scripts/test_code_fork_runs.py`** (new). In-process.

RED for every test: `ModuleNotFoundError: code_fork_runs`, so the whole file fails at import.

- `test_plan_path_reads_the_first_word_after_resume_and_plus_words`: subtests absolute, relative, `~`, `resume p.md go on`, `+fast p.md`, `resume +fast p.md`, `p.md 2 notes`, `p.md. Notes`.
- `test_plan_path_is_none_for_anything_else`: subtests None, a list, empty, `resume`, `fix docs/x.md`, a directory, relative with no cwd.
- `test_an_open_tail_is_running`: subtests `tool_use`, `tool_result`, `tool_result` of exit code 137, coordinator text, task-notification text, peer text.
- `test_a_text_or_thinking_record_before_its_tool_call_is_running`: `stop_reason: "tool_use"`, no `tool_use` block.
- `test_an_ended_fork_is_not_running`: subtests `end_turn`, API error, each `INTERRUPT_SHAPES`, delivered SubagentHandback.
- `test_a_denied_handback_is_running`: `is_error: true`.
- `test_records_of_other_types_after_the_last_conversation_record_are_skipped`: attachment and `api-request-blob` after an interrupt (ended) and after a `tool_use` (running).
- `test_a_torn_last_line_leaves_the_last_whole_record`.
- `test_a_fork_older_than_the_process_is_not_running`: open tail one second before `process_start`; one second after is running.
- `test_what_cannot_be_told_is_not_running`: subtests no transcript, empty transcript, no conversation record, no timestamp, bad timestamp, `process_start` None.
- `test_a_tail_larger_than_64_kib_is_read`: a 100 KB `tool_result` as last record.

**8. Existing files, added tests.**
- `tests/scripts/test_session_registry.py::test_process_start_is_the_live_rows_started_at_in_seconds`: subtests ms value, no row, dead pid, missing, string, `true`. RED: `AttributeError: process_start_epoch`.
- `tests/scripts/test_loop_transcript.py::test_background_fork_id_reads_only_a_background_forked_result`: subtests the real dict, foreground, other status, no `agentId`, a string, None. RED: `AttributeError: background_fork_id`.

**Size estimate:** 130 source lines (gate 55, `code_fork_runs` 65, others 10 net) and 330 test lines. More than twice that stops for a report before review.

### Edge Cases

| Case | Behavior |
|---|---|
| Fork idle on `end_turn` while its background work runs | pass (decision 5) |
| Fork crashed inside a tool call, process restarted | tail older than `startedAt` → pass |
| Fork stopped by TaskStop, then resumed by SendMessage | the resume record follows the interrupt, so it runs: deny |
| Two launches in one assistant message | both pass (decision 4) |
| Torn final line of the fork | last whole record decides |
| Main transcript missing | fail-open, one stderr line |
| Same fork launched, ended, then relaunched as a new fork | only the running fork is named |
| `spec.md` against `plan.md` of one task | different plans → pass |
| User types `/code` | no Skill tool call, gate does not run |
| No-op | no stdout, exit 0 |

### Success Criteria

#### Automated Verification:

- [x] **Test-verified**: the gate's tests pass (RED before: no gate file) - `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=4G -p MemorySwapMax=0 python3 tests/parallel_tests.py test_code_launch_gate.py`
- [x] **Test-verified**: the fork tests pass (RED before: `ModuleNotFoundError`) - `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=4G -p MemorySwapMax=0 python3 tests/parallel_tests.py test_code_fork_runs.py`
- [x] **Test-verified**: the registry tests pass, old and new (RED before: the one new test) - `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=4G -p MemorySwapMax=0 python3 tests/parallel_tests.py test_session_registry.py`
- [x] **Test-verified**: the transcript tests pass, old and new (RED before: the one new test) - `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=4G -p MemorySwapMax=0 python3 tests/parallel_tests.py test_loop_transcript.py`
- [x] **Test-verified**: the other reader of the moved shape test is unchanged (GREEN before) - `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=4G -p MemorySwapMax=0 python3 tests/parallel_tests.py test_open_child_gate.py`
- [x] **Agent-run**: a scratchpad sweep runs `code_forks` over every main transcript on this machine that holds a `code` Skill call. Report "parsed N of M" and the launches with no plan path. Accepted on c436bd4b3 (agent-evals-06, 2026-11-29, decision 13): not rerun on the head, and nobody reruns it. It then runs `fork_is_running` for each earlier same-plan fork from `code_forks` at each later launch (every `code` Skill call with a plan path, by its call record's timestamp, whatever its result), on a copy of the fork transcript cut at that launch's timestamp, with `process_start` 0. Expect:
  - The incident pair (fork `a61e2c667f222252d`, launch 22:14:31.362) is running.
  - Session `d3634e2a`: fork `aff92f524edff2fe0` at the launch of 2026-11-23T06:59:08 is not running.
  - Every other running pair is one of the five same-plan dead-process forks: `a4a319f490f0a8b91`, `a6e433ca8b28028f1`, `a749c12e31e1f3b0f`, `ab4a2924ee66e359c`, `aeb3269f79b2e71b3`. Each passes once `process_start` is its `stopped` notice's time less 1 s.
  - Report any other pair.
- [x] **Agent-run**: the hook's median time on the largest main transcript that holds a `code` launch, and on an event for another skill. Report both. Accepted on c436bd4b3 (agent-evals-06, 2026-11-29, decision 13): not rerun on the head, and nobody reruns it.
- [x] **CI-verified**: the GitHub script-tests run on the pushed hash is green (full suite and lint).

#### Manual Verification:

- [ ] N/A: the tests run the real hook by subprocess on the captured event.

## Phase 2: Close pass

### Overview

`/close-branch` over the whole branch diff.

### Success Criteria

#### Automated Verification:

- [x] **Test-verified**: the new gate's tests pass on the final tree - `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=4G -p MemorySwapMax=0 python3 tests/parallel_tests.py test_code_launch_gate.py`
- [x] **Test-verified**: the fork tests pass on the final tree - `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=4G -p MemorySwapMax=0 python3 tests/parallel_tests.py test_code_fork_runs.py`
- [x] **CI-verified**: the GitHub script-tests run on the final pushed hash is green.
- [x] **Agent-run**: every reviewer finding is fixed, shown wrong, or put to the owner; the fix-diff gate passed; the ticket's criterion maps to its two tests; the settings line and the owner line are in the lane's report, and the report says the ticket is unmet live until the line is registered; the recap is delivered.

#### Manual Verification:

- [ ] N/A: `/verify-branch` runs the branch-end checks.

## Plan Deviations

- Phase 1: the gate accepts skill names `code` and `claude:code` (items 3 and 4 said only `code`), and the tail test is named `test_a_handback_call_behind_a_large_result_is_found` (item 7 named `test_a_tail_larger_than_64_kib_is_read`). No acceptance criterion changed. Adopted by the lane session, 2026-11-29.
- Phase 1: the `process_start` None step of `fork_is_running` and its subtest are deleted at the close pass (decision 10): the gate already returns early. No acceptance criterion changed. Ruled by the lane session, 2026-11-29.
- Phase 2: the gate's function `deny_reason` is renamed `second_launch_reason`, since `deny_reason` already names a different function in `wait_loop_gate.py` (tests/duplicate_code.py). No acceptance criterion changed. Ruled by the lane session, 2026-11-29.

## Out of Scope

- User-typed `/code`, pathless resumes and launches with no args, forks idle on their own background work, two launches in one message, `/review` and `/fix` launches.
