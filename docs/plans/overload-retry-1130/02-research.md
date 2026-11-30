---
date: 2026-11-30
git_commit: 32ddbe512
branch: fix/overload-retry
topic: API-error detection, resume logic, fork completion/stop reporting, hooks, wait mechanisms and test patterns in the toolkit
tags: [api-error, transcript, herdr-wake-limited, code-fork, hooks, tests]
status: complete
---

# Research: API-error detection, resume logic, fork completion and stop reporting

## Findings

### 1. `last_api_error` / `ends_on_api_error` (script_utils.py)

- `last_api_error(transcript_path, report_unreadable=False)` at `claude/.claude/scripts/lib/script_utils.py:1287`. It reads the tail of the transcript (`TRANSCRIPT_TAIL_BYTES = 65536`, line 1200, through `_transcript_tail`, line 1261). It returns None when the file is missing (line 1266) or when the last non-blank line is not a JSON object (lines 1296-1298, torn line). It walks the lines in reverse, skips any record whose `type` is not in `CONVERSATION_RECORD_TYPES = ("user", "assistant")` (line 56), and for the first conversation record returns it if `is_api_error_record(record)`, else None (lines 1299-1304).
- An OSError other than FileNotFoundError prints a `could not read` line on stderr and gives None, or `TRANSCRIPT_UNREADABLE` (= "transcript unreadable", line 57) when `report_unreadable` is set (lines 1268-1270, 1292-1295).
- `is_api_error_record(record)` (line 1307) is `record.get("isApiErrorMessage") is True`. Detection keys on that flag only. The error kind and HTTP status are not read there.
- `ends_on_api_error(transcript_path)` (line 1312) is `last_api_error(...) is not None`.
- Error kinds recognized live in `api_error_stop.py` (Q2). In the whole non-test tree, `apiErrorStatus` and `apiError` appear in no script. They appear only in `tests/scripts/fixtures/subagent_api_error_last_record.json` (`"apiErrorStatus":429`, `"apiError":"usage_limit_reached"`, `"error":"rate_limit"`) and in `tests/scripts/test_herdr_wake_limited.py:695,711,731` (`apiErrorStatus=429` and `529` passed as record fields).
- Production callers of `last_api_error`: `scripts/.local/bin/herdr-wake-limited:284`, `claude/.claude/scripts/tools/lane_status.py:239`. Callers of `ends_on_api_error`: `claude/.claude/scripts/lib/loop_transcript.py:360` (in `agent_died`). `is_api_error_record` is also used at `lib/cut_off_turn.py:246`.

### 2. `api_error_stop.py`

File: `claude/.claude/scripts/lib/api_error_stop.py` (82 lines). Constants (lines 11-25): `LOGIN_WORDS = ("/login","401","authentication","oauth token")`, `LOGIN_EXPIRED`, `API_ERROR = "api error"`, `AUTHENTICATION_FAILED`, `RATE_LIMIT_ERROR = "rate_limit"`, `SERVER_ERROR = "server_error"`, `RESET_MARGIN_SECONDS = 60`, `SERVER_ERROR_WAIT_SECONDS = 300`, `MAX_RESUME_AGE_SECONDS = 86400`, `MAX_CONSECUTIVE_RESUMES = 3`.

- `error_reason(record)` (line 28): returns `login expired` when `record["error"] == "authentication_failed"` or when the joined text parts of `message.content` (lowercased) contain any `LOGIN_WORDS`; otherwise `api error`. Only text parts are read, because the message id can hold `401`.
- `resume_epoch(record, now=None)` (line 64):
  - `login expired` gives None.
  - `error == "rate_limit"`: `reset_epoch(record) + 60`. `reset_epoch` (line 42) reads `quotaLimits.resetsAt`, then `apiErrorParams.rate_limit_info.resetsAt`, numeric and non-bool only. No reset time gives None.
  - `error == "server_error"` (the overload and lost-connection kind per the module docstring, lines 5-6): `record_epoch(record) + 300`, from the record's `timestamp` through `transcript_time.epoch_of_timestamp`. No or unparseable timestamp gives None.
  - Any other `error` value (billing, bad request, an absent field) gives `resume_at = None`, so None.
  - With `now` given, None when `now > resume_at + 86400`.
- The HTTP status code (`apiErrorStatus`) is not consulted. Dispatch is on the `error` field only.
- Tests for these: `tests/scripts/test_api_error_stop.py`.

### 3. `scripts/.local/bin/herdr-wake-limited` (369 lines)

- Entry `main()` line 316. Lists claude agents with panes via `herdr_agents.claude_agents()` (`claude_agents_with_panes`, line 92). Returns 0 silently when herdr gives no list. `agents` = those with `herdr_agents.is_waiting` (line 331).
- Per-pane screen pass `handle_pane` (line 200): `read_visible(pane_id)`; a failed read puts the pane in `screen_handled`; login-expired line gives a notification (`handle_login_expired`, line 172); `holds_limit_reset_prompt` gives `wake_pane` (send-keys enter, line 190); `input_may_hold_text` puts the pane in `screen_handled`.
- Resume pass `resume_stopped_pane(agent, resumed, legacy_uuids, now, may_prompt)` (line 272), run for every claude agent (lines 350-358; `may_prompt` = waiting and not in `screen_handled`):
  - Transcript through `herdr_agents.herdr_agent_transcript(agent)`; session id through `herdr_agents.herdr_agent_session_id(agent)`.
  - `script_utils.last_api_error(transcript, report_unreadable=True)`; unreadable returns the `TRANSCRIPT_UNREADABLE` marker (the caller then keeps all kept entries, lines 355-361); no error record or no string `uuid` returns None (entry dropped, count reset).
  - Same `uuid` as the kept entry returns the entry unchanged (once per error uuid, line 291). A legacy-format uuid returns `{"uuid", "count": 1}` (line 293).
  - `resume_epoch(record, now)`; None or `now < resume_at` returns the existing entry (line 297-299).
  - `count >= MAX_CONSECUTIVE_RESUMES (3)`: logs `gave-up`, prints `gave up <pane> <cwd>`, returns `{"uuid": error_id, "count": count}` (lines 303-307).
  - Otherwise `herdr_api("agent", "prompt", pane_id, RESUME_PROMPT)` (line 308); on failure stderr line and entry unchanged; on success `log_event(..., "resumed")`, prints `resumed <pane> <cwd>`, returns `{"uuid": error_id, "count": count+1}`.
  - `RESUME_PROMPT` (lines 88-89): "Your last turn stopped on an API error that has now cleared. Go on with the task from where it stopped."
- State: `${XDG_STATE_HOME:-~/.local/state}/herdr-wake-limited.resumed`, JSON `{session_id: {"uuid", "count"}}`, read by `read_resumed_state` (line 122; also accepts the old list-of-uuids format), written by `write_json_state` (line 140) through `script_utils.write_text_atomically`. Entries are dropped when the transcript's last conversation record is not an API error or no claude pane runs the session (the dict is rebuilt from the current pass, lines 348-363). `herdr-wake-limited.noticed` holds announced login-expired pane ids; `herdr-wake-limited.log` gets one line per event (`log_event`, line 160).
- Under tuios (`TUIOS_SOCKET`), `main` returns before the resume pass (line 340-341).
- Timer install: `install/herdr-wake-limited` (every 2 minutes; LaunchAgent `StartInterval 120` or systemd user timer `OnUnitActiveSec=2min`).
- Scope: it acts on herdr panes (agents `herdr_agents.claude_agents()` lists), through `herdr-api`. Sibling transcripts of subagents are not read here.
- Test: `tests/scripts/test_herdr_wake_limited.py` (stub `herdr-api` at line 46; `HerdrWakeLimitedTest` line 106; `api_error` builder line 684; `write_transcript(session, last_record, trailing=())` line 664).

### 4. Code fork completion notice

- No script in the repo produces the notice. It is a harness-written transcript record. `lib/cut_off_turn.py:94` `is_task_notification(record)` recognizes a user record with `origin.kind == "task-notification"` or first text starting `<task-notification`. `lib/loop_transcript.py:38-42` parses it: `NOTIFICATION` regex reads `<tool-use-id>` and an optional `<result>...</result>` ("a killed dispatch reports with none"), `NOTIFIED_TASK` reads `<task-notification><task-id>...` ("For an agent it is the agent id, and a notification for an agent that died (killed, rate-limited or errored) can carry it with no tool_use_id"), `AGENT_MESSAGE` (line 36) reads `<agent-message from="...">`. `lib/user_prompts.py:18` lists `<task-notification>` among prompt echo prefixes.
- The code fork writes its stop to `<run folder>/stop.md` (or `review-stop.md` for /review and /fix) before handing back (`skills/code/SKILL.md:26`, `code/code_relay.py:3-9`). The main session then runs `python3 ~/.claude/scripts/code/code_relay.py`, which prints the newer stop file between USER TEXT markers, with a rule line (`RULE`, `FINISHED_RULE`, `NO_STOP_RULE`, lines 46-58). `NO_STOP_RULE` covers the case with no stop file: "Relay the Skill result in place of a stop".
- `code_relay.py` exits 1 and prints `NO_STOP_RULE` on stderr when no new stop was written (docstring lines 11-12); the relay records the relayed stop's name and mtime in `<run folder>/relayed` (`RELAYED_FILE`, line 36) and a `bounced` stamp (`BOUNCED_FILE`).
- Fields in the stop: free text, plus a `To go on:` line (`GO_ON_PREFIX`, line 38; `go_on_line`, line 77). No field carries error text; the notice's `<result>` is the fork's final reply.
- Open background launches, skill forks and reviewers are tracked from the notice by `loop_transcript.py`: `open_launches` (line 330 area), `open_skill_forks`, `has_reported_back` (a notice keyed by tool_use_id, agent message, or `task_notified_at`, or `agent_died`), `agent_died` (line 351: sibling transcript, via `script_utils.sibling_transcript_path`, ends on an API error) and `dead_reviewers` (line 364).

### 5. Agent and skill text on a fork or coder ending on an API error

- `rg -i 'api error|overload|529'` over `claude/.claude/agents` and `claude/.claude/skills` finds no instruction about an API error (only `skills/glossary/SKILL.md:119` "Overloaded word"). No agent or skill text names what a session does when a fork or coder ends on one.
- `agents/code-fork.md` (15 lines) covers only user feedback on the last stop, gated-phase releases, and stop/cancel (TaskStop every dispatched agent still running, then end with a stop naming each agent id).
- `skills/code/SKILL.md:3` (description): on hand-back run `code_relay.py` and say the stop word for word; cancel a fork with SendMessage `stop`, then `fork_children.py <code-fork id>` and TaskStop each id. `SKILL.md:26`: "Ending the run hands back. Every STOP below ends the run: write its text to `<run folder>/stop.md` ... ending with `To go on: /code resume ...`".
- `SKILL.md:32` resume: rebuild from `stop.md`, plan `## Phase Status`, `git status --short`, `handoff.txt`, `review.out`.
- The only code treatment of a dead agent is mechanical: `loop_transcript.agent_died` and `dead_reviewers` (a launch with a dead agent counts as reported back), `cut_off_turn._decided_kind` (line 244) classifying a last record as `API_ERROR`, and `tools/lane_status.py:239-241` (`{name}: dead ({reason})`).
- Review-loop agent file: no `review-loop*` file exists under `claude/.claude/agents` (listing shows none); reviewer-dispatch logic is in scripts (`review/review_loop_script.py`, `review/reviewer_dispatch.py`).

### 6. Existing wait or wake-up mechanisms

- Scheduled external timers: `install/herdr-wake-limited` (2 min; LaunchAgent / systemd user timer), `install/daily-recap` (weekdays 18:00), `install/weekly-recap` (Fridays 18:30) (`CLAUDE.md` install list).
- In-fork waiting: `code/code_wait.py` (856 lines; `agent <id>` and `review ...` modes). It waits at most `WAIT_SECONDS` per call, then says to run the same command again (docstring lines 1-34). Reason in docstring: nested Agent calls in a fork return at once, and a fork that ends its turn hands back.
- Background-job gate: `gates/wait_loop_gate.py` (line 12 and 65-68 reject `run_in_background`, trailing `&`, nohup etc. from review-loop and code-fork; text says run in the foreground). `lib/tool_call_flags.py` reads `run_in_background`. `gates/inline_interpreter_hint.py:219` ("a subagent (agent_id set) waits on its own").
- `rg` over skills, agents and `claude/.claude/CLAUDE.md` for `ScheduleWakeup`, `Monitor`, `CronCreate`, `sleep`, `timer`: the only hits are `claude/.claude/CLAUDE.md:32` (rule on cancelling and setting timers), `skills/_shared/plan-format.md:49` ("never `tail -f`, `watch`, `sleep`"), `skills/peer-review/SKILL.md:107`. `Monitor` appears only in the known-tools list `tools/claude-doctor.sh:229`. No skill or agent invokes a scheduled wakeup or Monitor loop.
- Write gate blocks writing persistence files: `write-edit-safety-gate.sh:166-175` (LaunchAgents, systemd user units).

### 7. Hooks reading a fork's completion event

`claude/.claude/settings.json` hooks block:
- `SubagentStop` (line 568): `gates/staged_claim_gate.py` (via `tools/hook-python`) and `telemetry/ledger-hook subagent-stop` (async).
- `Stop` (587): `gates/format_changed.py`, `gates/staged_claim_gate.py`, `ledger-hook stop` (async).
- `StopFailure` (a key in `settings.json`, near line 610): `telemetry/ledger-hook stop-failure` (async). `ledger-hook` (`telemetry/ledger-hook`) hands stdin to `ledger hook <event>`; with no ledger it writes nothing for events other than skill-use and test-edit and exits 0. No repo script in `claude/.claude/scripts` other than that wrapper names `stop-failure`.
- `Notification` (222): matchers `idle_prompt`, `permission_prompt`, `task_complete` -> `tools/notify`.
- Fields read in `gates/staged_claim_gate.py` (`main`, line 263): `stop_hook_active`, `last_assistant_message`, `hook_event_name` (`Stop` vs `SubagentStop`), `transcript_path`. On `SubagentStop` it also runs `lib/fork_review.missing_review_reason(hook)` and `lib/fork_close_pass.close_pass_reason(hook)`.
  - `lib/fork_review.py:195-208`: `agent_transcript_path`, `transcript_path` with `agent_id`, `agent_type` (falls back to `loop_transcript.agent_meta(transcript_path)["agentType"]`).
  - `lib/fork_close_pass.py:162-172`: `agent_id`, `agent_type` compared to `FORK_AGENT_TYPE`.
- `review/open_child_gate.py:58,93,111`: `session_id`, `agent_id`, `agent_type` (`GATED_AGENTS`).
- Captured fixtures in `tests/scripts/fixtures/`: `hook_event_code_fork_write_stop.json` (PreToolUse Write: `tool_name`, `tool_input`, `agent_type`), `hook_event_session_start_main.json`, `hook_event_session_start_agent.json`, `subagent_api_error_last_record.json` (a transcript record, not a hook event), `code_fork_no_review.jsonl` (via `tests/scripts/fork_transcript.py:11`). No captured SubagentStop or StopFailure event fixture is in that folder.

### 8. How blockers and stops are reported

- `stop.md` / `review-stop.md` (names in `lib/stop_file_names.py:4-6`; `stop.prev.md` and `review-stop.prev.md` are moved-aside copies, lines 8-17). Written by the code fork on any STOP in `skills/code/SKILL.md:26`; relayed by `code_relay.py`. The Write gate watches code-fork Writes in a run folder (header of `stop_file_names.py`).
- `staged_claim_gate.py` on SubagentStop sends a fork back when it ran no review and wrote no stop (reason text pieces in `tests/scripts/fork_transcript.py:11-14`, `REASON_PHRASES`: "ran no review of it and wrote no stop"), through `lib/stop_block.block_line`.
- Hand-back store `review/handback_store.py`: row kinds including `stop` (`record(session_id, kind, **fields)` line 317; `latest` standing keys `dispatch`, `handback`, `stop`, `unanswered`, `pending`, lines 420-436: a `stop` row is the last review-loop stop after the last dispatch, cleared by a new dispatch), `handback` (`record_handback`, line 327), `step`, `dispatch-ran`, `phase-asks-open` and ruling kinds (`ASK_REJECTED`, `PLAN_RULING` ...). `review/handback.py:298` reads `latest(session_id)["stop"]`.
- Review loop: `review/capped_review.py` (`CAP_REACHED`, `effective_status`); `code_wait.py` prints a STOP line for status `fix-removed-change` or a cap-reached packet in a lane with `reports_to`; a loop that left no packet exits 1 with the reason and restart step (`code_wait.py` docstring).
- Dead agent in a lane: `lane_status.py:241` prints `<name>: dead (<reason>)`.

### 9. Test patterns

- Files: `tests/scripts/test_api_error_stop.py` (`error_record(error, text, **fields)` line 19; `ResumeEpochTest`, `LastApiErrorTest.last_api_error(lines)` line 113 writes a temp `.jsonl` and calls `script_utils.last_api_error`), `tests/scripts/test_herdr_wake_limited.py` (stubs `herdr-api`; `write_transcript`, `api_error`, `stopped_pane`, `resumed_file`), `tests/scripts/test_cut_off_turn.py` (`api_error()` line 56 builds `assistant("API Error: overloaded", stop=None, extra={"isApiErrorMessage": True}, ...)`), `test_loop_transcript.py`, `test_transcript_lines.py`, `test_code_stop_record.py`, `test_stop_block.py`, `test_handback.py`, `test_announced_step.py` (`run_gate(message, event="Stop", ...)` line 41).
- Fixtures: `tests/scripts/fixtures/` listed in Q7, plus `interrupt_*_transcript.jsonl`, `agent_cost_projects/proj-*/sess-*/subagents/agent-*.jsonl` and `.meta.json`.
- Transcript builders: `tests/scripts/fork_transcript.py` (functions in Reuse Inventory); `tests/scripts/edit_transcripts.py`.
- Paths: `tests/scripts/toolkit_paths.py` (`LIB_DIR` etc.; helpers `script_in`, `guard_real_ledger`, `force_suites_setting_off`, `absolutize_import_paths`, `set_mise_offline`, `first_python_that_starts`, `scripts_copy_with_sentinel_boxes`).
- Error records are built inline as dicts: `{"type":"assistant","uuid":..., "isApiErrorMessage": True, "error": "rate_limit"|"server_error", "message": {...content text...}, "timestamp": ..., optional "apiErrorStatus", "quotaLimits"}`.

## Dormant scaffolding

- `apiErrorStatus` / `apiError` record fields: written into test fixtures and records only; read by no non-test code.
- `error_reason` result `API_ERROR` is read by `lane_status.py:241` and `cut_off_turn.py:248`; `LOGIN_EXPIRED` is read inside `resume_epoch` only.
- `StopFailure` hook: wired in `settings.json` to `ledger-hook stop-failure`; no script under `claude/.claude/scripts` handles that event name.
- `ends_on_api_error` has a single production caller (`loop_transcript.py:360`).
- No `Notification` hook matcher named `task_complete` has a handler beyond `notify`.

## Code References

- `claude/.claude/scripts/lib/script_utils.py:56-57,1200,1261,1287,1307,1312` — constants and API-error readers.
- `claude/.claude/scripts/lib/api_error_stop.py:28,42,53,64` — `error_reason`, `reset_epoch`, `record_epoch`, `resume_epoch`.
- `scripts/.local/bin/herdr-wake-limited:88,122,140,160,200,272,316` — prompt text, state read/write, pane handling, resume, main.
- `claude/.claude/scripts/lib/loop_transcript.py:36-42,351,364` — notification regexes, `agent_died`, `dead_reviewers`.
- `claude/.claude/scripts/lib/cut_off_turn.py:94,244` — task-notification test and API_ERROR decision.
- `claude/.claude/scripts/tools/lane_status.py:239-241` — dead lane line.
- `claude/.claude/scripts/code/code_relay.py:46-58` — relay rules; `code_wait.py` — fork waits.
- `claude/.claude/scripts/gates/staged_claim_gate.py:263-285` — Stop/SubagentStop fields read.
- `claude/.claude/scripts/lib/stop_file_names.py:4-17` — stop file names.
- `claude/.claude/scripts/review/handback_store.py:317,420-436` — store rows and standing stop.
- `claude/.claude/settings.json:222,568,587,610` — Notification, SubagentStop, Stop, StopFailure hooks.
- `tests/scripts/test_api_error_stop.py:19,113`, `tests/scripts/test_herdr_wake_limited.py:664,684` — error record and transcript builders.

## Patterns Found

- API errors are detected by the record flag `isApiErrorMessage`; the kind comes from the `error` field (`rate_limit`, `server_error`, `authentication_failed`); callers take the "last conversation record" rule.
- Per-session dedupe state is JSON under `$XDG_STATE_HOME`, written atomically, keyed by session id with `uuid` and `count`.
- A fork's end is passed on through a file (`stop.md`) and a relay script; the harness notification is parsed from transcript text, not produced by a script.
- Waiting is done by scripts that run in the foreground with a bounded wait and are re-run; background shell jobs are gated off for fork and loop agents.
- Tests write temp `.jsonl` transcripts and stub external CLIs on `PATH`.

## Reuse Inventory

- `last_api_error(transcript_path, report_unreadable=False) → record|None|TRANSCRIPT_UNREADABLE` — `lib/script_utils.py:1287` — last conversation record when it is an API error.
- `is_api_error_record(record) → bool` — `lib/script_utils.py:1307`.
- `ends_on_api_error(transcript_path) → bool` — `lib/script_utils.py:1312`.
- `last_transcript_record(transcript_path) → dict|None` — `lib/script_utils.py:1273`.
- `transcript_record(line) → dict|None` — `lib/script_utils.py:1327`.
- `sibling_transcript_path(path, agent_id)` — used at `lib/loop_transcript.py:359` (defined in `script_utils`).
- `write_text_atomically`, `xdg_state_home()` — `lib/script_utils.py` — atomic state write, state dir (used by herdr-wake-limited).
- `error_reason(record) → str` — `lib/api_error_stop.py:28`.
- `reset_epoch(record)`, `record_epoch(record)`, `resume_epoch(record, now=None)` — `lib/api_error_stop.py:42,53,64`.
- `transcript_time.epoch_of_timestamp(stamp)` — `lib/transcript_time.py`.
- `herdr_agents.herdr_agent_transcript(agent)`, `herdr_agent_session_id(agent)`, `claude_agents()`, `is_waiting(agent)`, `herdr_api(...)`, `PaneCallError` — `lib/herdr_agents.py`.
- `claude_pane_screen`: `read_visible`, `input_may_hold_text`, `login_expired_line`, `holds_limit_reset_prompt` — `lib/claude_pane_screen.py`.
- `AgentTranscript` readers: `loop_transcript.agent_meta(transcript_path)`, `LoopRun.agent_died(agent_id)`, `dead_reviewers()`, `open_launches()`, `open_skill_forks()`, `has_reported_back` — `lib/loop_transcript.py`.
- `cut_off_turn.judge_last_turn`, `is_task_notification(record)`, constants `CUT_OFF`, `FINISHED`, `INTERRUPTED`, `QUESTION_PENDING`, `NOT_JUDGED` — `lib/cut_off_turn.py`.
- `stop_block.block_line(reasons, message, show_reply=...)` — `lib/stop_block.py`.
- `stop_file_names` constants (`STOP_FILE`, `REVIEW_STOP_FILE`, `STOP_FILES`, `PREVIOUS_STOP_FILES`, `MOVED_ASIDE_STOPS`, `LOOP_DIR_FILE`) — `lib/stop_file_names.py`.
- `handback_store.record(session_id, kind, **fields)`, `record_handback`, `session_rows`, `was_recorded`, `latest(session_id)` — `review/handback_store.py:317,327,71,295`.
- `code_relay.newest_stop(folder)`, `go_on_line(text)` — `code/code_relay.py:68,77`.
- `code_wait.py agent <id>` / `review ...` — `code/code_wait.py` — foreground bounded waits.
- `lib/process_group.pid_is_alive`, `lib/file_lock.py`, `lib/session_registry.py` (`sessions_dir`, `projects_dir`, `session_transcripts`, `live_session_rows`) — shared owners per `scripts/CLAUDE.md`.
- Tests: `error_record(error, text="API Error", **fields)` (`test_api_error_stop.py:19`); `HerdrWakeLimitedTest.write_transcript/api_error/stopped_pane/resumed_file` (`test_herdr_wake_limited.py:664,684,691,671`); `fork_transcript.py` `skill_record`, `tool_record`, `bash_record`, `coder_record`, `stop_write_record`, `text_record`, `jsonl_text`, `fixture_lines`, `fixture_text_with`; `toolkit_paths.py` helpers listed in Q9.
