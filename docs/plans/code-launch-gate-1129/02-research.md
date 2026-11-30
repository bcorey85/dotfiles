---
date: 2026-11-29
git_commit: 32ddbe51222890c09731abb60d56ca2bdb00f10f
branch: fix/second-code-fork-refused
topic: Agent and fork identity, code-run state, Skill launch events, gate patterns, liveness and test helpers in the toolkit
tags: [hooks, gates, code-fork, transcripts, session-registry, tests]
status: complete
---

# Research: Agent and fork identity, code-run state, Skill launch events, gate patterns, liveness and test helpers

All paths are under `claude/.claude/` unless they start with `tests/` or `docs/`. `scripts/` means `claude/.claude/scripts/`.

## Findings

### 1. Agent and fork identities; live versus ended

- Agent type names the gates key on: `scripts/lib/agent_names.py:6` `FORK_AGENT_TYPE = "code-fork"`, `:8` `REVIEW_LOOP_AGENT_TYPE = "review-loop"`. The module imports nothing. The `agent:` line of the code skill names `code-fork` (`skills/code/SKILL.md:6`); `agents/code-fork.md:2` is `name: code-fork`.
- Hook events carry `agent_type` (`scripts/gates/fork_write_scope.py:189` reads `payload.get("agent_type") != FORK_AGENT_TYPE`; `scripts/review/open_child_gate.py` imports `FORK_AGENT_TYPE` and reads `agent_type`, `agent_id`).
- Subagent files: `scripts/lib/script_utils.py:1165` `subagent_transcript_path`, `:1172` `SUBAGENT_META_SUFFIX = ".meta.json"`, `:1175` `subagent_transcript_name` (`agent-<id>.jsonl`), `:1180` `subagent_meta_name`, `:1185` `subagent_id_from_meta_name`, `:1190` `subagent_id_from_transcript_name`, `:1195` `sibling_transcript_path`. Layout: `<session transcript minus .jsonl>/subagents/agent-<id>.jsonl` plus `agent-<id>.meta.json`.
- Meta fields read in the toolkit: `agentType` (`scripts/code/fork_children.py:67-69` `is_code_fork`; `scripts/lib/fork_close_pass.py:~105`), `parentAgentId` (`scripts/lib/loop_transcript.py:439-444` `children_named_by_meta`), `finished` (`:447` `finished_by_meta`). Readers: `loop_transcript.py:409` `agent_meta(transcript_path, report_torn=False)`; `:416` `subagent_entries(folder, report_torn=False)` yields `(agent_id, transcript, meta)`.
- Agent id form: `scripts/code/code_wait.py:78` `AGENT_ID = re.compile(r"a[0-9a-f]{16}")`.
- Session registry: `scripts/lib/session_registry.py`. A live session is a `<pid>.json` row in `sessions_dir()` (`:23`, `$CLAUDE_CONFIG_DIR/sessions` else `~/.claude/sessions`) with `name`, `sessionId`, `pid` (also `cwd`, `nameSource` per tests). `live_session_rows()` (`:54`) keeps rows whose integer `pid` passes `process_group.pid_is_alive`. Lookups: `identified_session_rows` (`:71`), `row_for_name`, `row_for_session_id`, `live_row` (raises `SessionLookupError`), `other_live_sessions_in(folder, own_session_id)`, `session_transcript(s)`, `session_and_subagent_transcripts`, `session_subagents_dir`, `projects_dir`, `session_display_name`, `live_owner_label`.
- Live versus ended for agents (no pid): `loop_transcript.py:452` `agent_finished(transcript_path)` is true when the meta says `finished`, or the transcript holds a SubagentHandback whose result is not an error (`LoopTranscript.handback_lines`); false when the transcript is not written yet. `:566` `agent_interrupted` is true when the last record is a user record whose text starts with `INTERRUPT_PREFIX`. `scripts/code/fork_children.py:61` `is_live_agent` = not finished and not interrupted. `LoopTranscript.agent_died` (API error ending) is used in `open_launches`/`open_dispatches` (`loop_transcript.py:~374-405`).
- Skill forks: `loop_transcript.py:190-199` `read_skill_fork` maps a Skill tool_use id to an agent id when the result's `toolUseResult` has `status == "forked"`, `background` truthy and `agentId`; `:339` `open_skill_forks()`; `scripts/review/open_child_gate.py:66` `live_children(transcript)` merges open launches and open skill forks. A fixture shape is in `tests/scripts/test_open_child_gate.py:142-152` (`toolUseResult: {"success": True, "commandName": "review", "status": "forked", "background": True, "agentId": "a5c0de0000000000f"}`).

### 2. State written when a code run starts, runs and ends

Run folder: `<git dir>/code-phase` (`scripts/code/code_wait.py:80` `PHASE_DIR_NAME = "code-phase"`; `:195` `phase_dir_or_none(repo)` via `script_utils.git_path`; `:200` `phase_dir(repo)` exits when not in git). The skill prints it with `git rev-parse --path-format=absolute --git-path code-phase` (`skills/code/SKILL.md:22`). The fork writes only `handoff.txt` and `stop.md` there (`SKILL.md:24`).

Files in the run folder and their writers/readers:
- `start.json` (`scripts/code/phase_start.py:~62` `START_FILE`; `write_record` `:316`, `read_start_record` `:144`, `start_record` `:106`): `{head, dirty{path: sha256|null}, holder{session,cwd}|null, sessions[], started_at, own[]}`. Written by `phase_start.py` (`--new-run`, `--resume`, none; docstring `:1-41`). Read by `code_review_start.py`.
- `resume.json` (`scripts/code/resume_review_gate.py` `RESUME_FILE`, keys `repo, head, tree, at, denied`): written by `phase_start.py --resume` through `record_resume`; read by `gates/fork_write_scope.py:resume_review_reason` at the stop.md Write; removed by a start without `--resume`.
- `stop.md` / `review-stop.md`: names in `scripts/lib/stop_file_names.py:4-6` (`STOP_FILE`, `REVIEW_STOP_FILE`, `STOP_FILES`); `stop.prev.md`, `review-stop.prev.md` (`:11,:14`, `MOVED_ASIDE_STOPS` `:16`); `loop-dir` / `loop-dir.prev` (`:21-22`). `phase_start.py` renames `stop.md` to `stop.prev.md`, `handoff.txt` to `handoff.prev.txt`, `loop-dir` to `loop-dir.prev`; `review_launch` moves `review-stop.md`.
- `handoff.txt` / `handoff.prev.txt`, `review.out`, `run.json` (`code_wait.py:84-90`: `HANDOFF_FILE`, `PREVIOUS_HANDOFF_FILE`, `REVIEW_OUTPUT`, `PHASE_RUN_FILE`; `write_phase_run` `:226` writes `{lane, phase, loop_dir?, plan?}`; `read_phase_run` `:244`), `pid` (`PID_FILE`; `running_review_pid` `:207` returns the pid only when `pid_is_alive`), `review-scope.json` / `review-scope.prev.json`, `relayed` and `bounced` (`scripts/code/code_relay.py:50-51`), `fix-findings.md`, `scripts/lib/stop_file_names.py` `LOOP_DIR_FILE`.
- Per-session stop record: `scripts/lib/code_stop_record.py` (`STOP_RECORD_DIR = ".claude/code-stop-sessions"`, `record_stop(session, run_folder, repo_top, go_on)` `:24`, `last_stop(session)` `:31`; keys `runFolder, repoTop, goOn, time`). Written by `code_relay.py` for a relayed `stop.md`; read by `phase_start.py --resume` (`other_run_refusal` `:275`).
- Hand-back store rows: `scripts/review/handback_store.py:55` `store_dir()` (`$HANDBACK_STORE_DIR` else `~/.claude/state/handback`), `:60` `session_file(session_id)` (one `<session_id>.jsonl`), `:317` `record(session_id, kind, **fields)` (row `{kind, ts, session_id, ...}`), `:327` `record_handback`, `:295` `was_recorded(session_id, agent_id, kind)`, `:345` `latest`, `:358` `hand_back_standing`, `:283` `hand_back_dispatch_rows`, `:300` `prune_stale` (7 days, `:23`). Row kinds include `dispatch-ran`, `plan-ruling`, `ask-rejected`, `asks-logged`, `dispatch-repo`, `phase-asks-open`, `phase-asks-ruled` (`:33-52, :504-505`). Other row kinds written to the same store: `open_child_denied` (`open_child_gate.py:DENIED_KIND`), `taskstop_children_denied` (`fork_children.py:KIND_TASKSTOP_DENIED`).
- Writers of dispatch/hand-back rows: hooks `settings.json:408-415` (`handback.py hook dispatch` on Agent PreToolUse) and `:426-441` (`coder_gate.py hook`, `handback.py hook handback`, `open_child_gate.py` on SubagentHandback).
- Fork-lifecycle names: `scripts/lib/code_run_names.py` (`PHASE_START_SCRIPT`, `REVIEW_START_SCRIPT`, `WAIT_SCRIPT`, `WAIT_AGENT_VERB`, `WAIT_REVIEW_VERB`).
- Lane file: `scripts/lib/lane_entries.py` (read by `phase_start.py --new-run` `report_to_refusal` `:347`; `lane_reports_to` at `code_wait.py:475`).

### 3. Plan identification from a Skill launch; plan text through `lib/plan_format.py`

- The code skill takes `$ARGUMENTS` as task text (`skills/code/SKILL.md:~135`, last line `$ARGUMENTS`). Forms in the skill: no arguments (`:43` runs `tools/resolve-task-dir.sh`: exit 0 task dir, `spec.md`; exit 5 flat plan; exit 3 multiple; exit 4 none); a plan file or pasted plan (`:45`); `resume` followed by an absolute plan path then feedback (`:30`); a number right after the plan path picks the phase (`:28`); modifiers such as `+fast` (`:39`); text after the plan path is run notes. `To go on:` lines are `/code resume <plan path> <feedback>` or `/code resume <feedback>` (`:26`).
- Plan folder: `scripts/lib/plan_format.py` `PLANS_DIR = "docs/plans/"`, `SPEC_FILE_NAME = "spec.md"`, `QUESTIONS_FILE_NAME`, `RESEARCH_FILE_NAME`, `PLAN_FILES_GLOB` (around `:512-516`). `tools/resolve-task-dir.sh` (header comments) resolves task dirs under `docs/plans/`, legacy `docs/eng-specs/`, or `<git dir>/claude-plans/`; the plan inside is `plan.md` (`spec.md` in older folders), the ticket `00-ticket.md`.
- Where the plan path is recorded: `code_wait.write_phase_run(repo, lane, phase, loop_folder, plan)` writes `run.json` key `phase_asks.PLAN_KEY` (`code_wait.py:226-241`); `code_review_start.py` receives `<lane> <plan path> <N> <handoff>` (`SKILL.md:~105`); `coder_packet.py <plan> <N>`, `gate_commands.py <plan> <N>`, `plan_check.py` take the plan path. `-` stands for no plan file.
- Reading plan text: `plan_format.phase_spans(lines)` `:138`, `phase_section(lines, phase_id)` `:180`, `phase_status_entries(lines, closing_skill)` `:247` (entries `{line, done, number, title, risk, closing, gate, moved, movedTo, open}`), `parse_plan(lines, closing_skill)` `:341` (`{entries, sections, failures}`), `parse_plan_with_closing_phases` `:740`, `phase_text(plan_lines, number)` `:745`, `moved_phases` `:375`, `manual_verification` `:465`, `automated_verification_rows` `:533`, `PlanFormatError` (caught in `lib/fork_close_pass.py`). Callers read the file with `splitlines()` (`fork_close_pass.py:~118`, `plan_check.py`). `plan_check.py` verbs: `owner <plan>` (`:79`), check (`:58` `check_plan`).
- Tick/state helpers: `scripts/lib/close_pass_boxes.py`, `scripts/lib/fork_close_pass.py` (`ticks` read from coder Edit calls on `## Phase Status`), `phase_start.py:204-255` `done_phase_numbers`, `ticked_since`.

### 4. Hook layer and the Skill tool call

- `settings.json` has exactly one Skill matcher: `settings.json:280` `"matcher": "Skill"` inside `PostToolUse` (`:251`), command `~/.claude/scripts/telemetry/ledger-hook skill-use`. No `PreToolUse` entry matches `Skill` (PreToolUse matchers: `Bash`, `Bash|Read|Grep|Glob`, `Read|Grep`, `Write|Edit|MultiEdit|NotebookEdit`, `Agent`, `AskUserQuestion`, `SubagentHandback`, `Write|Edit|MultiEdit`, `Write`, `TaskStop`, from `:336-478`). `UserPromptSubmit` is at `:621`.
- What the Skill row reads: `scripts/telemetry/hook_local_row.py:~34` `skill_use_row(event)`: for `PostToolUse` uses `event["tool_input"]["skill"]`; for a prompt event matches `PROMPT_SKILL = re.compile(r"/([A-Za-z0-9:_-]+)")` against `event["prompt"]`. It does not read an `args` field.
- In transcripts the Skill call is `{"type":"tool_use","name":"Skill","input":{"skill": "<name>"}}` (`tests/scripts/test_open_child_gate.py:143`; `loop_transcript.py:287`, `fork_close_pass.py:108` reads `tool_input.get("skill")` against `CLOSE_BRANCH_SKILLS`). No Skill-event fixture with an arguments field exists under `tests/` or `claude/` (`rg` for `"args"` finds only unrelated rows). The existing event-shape fixture for a forked Skill result is `toolUseResult` (see section 1).
- A background Skill fork result: text `Skill "review" launched (forked execution, running in the background)...`, versus foreground `Launching skill: review` (`test_open_child_gate.py:144-145`).
- Skill call forms in the skills text: `/code <plan>`, `/code resume <plan path> <feedback>`, `/code resume <feedback>`, `/code` with none (see section 3). The skill's `context: fork`, `agent: code-fork` (`SKILL.md:5-6`).

### 5. How existing gates produce a deny

- Output: `scripts/lib/gate_refusal.py:31` `decision_line(decision, reason)` prints one line `{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":"[<hook-name>] <reason>"}}`; `:41` `emit_decision`; `:24` `refusal_reason` prefixes `[name]` (name from script file name, snake to kebab, `:15` `hook_name`). `hook_input.py:15` re-exports them. Exit code 0 with the JSON on stdout.
- Deny text pattern examples: `fork_write_scope.py:29-38` (`DENY_TEXT`, `PENDING_TEXT` formatted strings with `[fork-write-scope]` prefix), `fork_children.py:46-49` `DENY_REASON`, `open_child_gate.py:~35` `RESEARCHER_DENY_REASON`.
- Fail choice, stated in docstrings and comments:
  - `fork_write_scope.py`: fail-closed on its imports (exit 2) and on any crash judging a code-fork call (`:181-205`, writes `import_guard.crash_line` and returns 2); fail-open for the unread-overwrite check (`:158-178`) and unreadable stdin (`:210-218`, exit 0 with stderr line). A payload from another agent type returns 0.
  - `fork_children.py:248-259` `run_hook_verb`: fail-open with a stderr line (`fork-children-hook: skipped, ...`); once per fork and session through `handback_store.was_recorded`/`record` (`:224-245`).
  - `open_child_gate.py`: fail-open on parse failure, once per child agent, recorded in the handback store.
- `CLAUDE_SKIP_HOOKS` env var: gates return 0 when set (`fork_write_scope.py:182`, `fork_children.py:249`).
- Import guard: `scripts/lib/import_guard.py` `:29` `crash_line(gate_name, error, before_read=True, tool="Bash")`, `:38` `guard(gate_name, module_name="__main__", tool="Bash")` installs `sys.excepthook` that writes the line and `os._exit(2)`; a no-op when `module_name != "__main__"`; returns a release function. Standard library only. Usage: `sys.path.insert(0, LIB_DIR); import import_guard; import_guard.guard(NAME, __name__, tool=...)` then the other imports (`fork_write_scope.py:25-31`; `git_discipline_gate.py:98-100`).
- `hook_input.py:367` `run_gate(main)`: exits 2 with a crash line when `main` raises (used by `git_discipline_gate.py:848`).
- Registration: commands are `sh ~/.claude/scripts/tools/hook-python ~/.claude/scripts/gates/<gate>.py` (`settings.json:262-276` and others); `tools/hook-python` picks a python 3.10+ (`MIN_MINOR=10`). An `"if": "Bash(*rg*)"` field exists on one hook (`:343-348`).
- Gate `deny_rule_check.py` / `calibration_guard.py` handle `settings.json` deny rules (`scripts/CLAUDE.md` owner list).

### 6. SendMessage and finding an agent's ids from its parent

- No script sends a SendMessage; it is a model tool. References: `skills/code/SKILL.md:3` (cancel a fork: SendMessage it `stop`, wait for its stop; TaskStop only after the stop names every dispatched agent stopped), `agents/code-fork.md` (a user or outside-session message that says stop/cancel makes the fork TaskStop every running agent), `scripts/code/code_wait.py:495` and `coder_gate.py:407` (printed text telling a session to SendMessage). `settings.json` has no SendMessage matcher; `tools/claude-doctor.sh:229` lists it among `KNOWN_TOOLS`.
- Transcript reads of SendMessage: `loop_transcript.py:145-147` fields `messages_sent` `(line, recipient)`, `send_lines`, `resumes`; `:289-291` records `tool_input["to"]`; `:267` `read_send_result` takes `resumedAgentId` from the result (regexes `RESUMED_AGENT_ID`, `RESUMING_MESSAGE`).
- Ids of an agent's children: `loop_transcript.children_named_by_meta(fork_transcript, fork_id, report_torn=True)` `:439` (agent ids of sibling transcripts whose meta `parentAgentId == fork_id`); `LoopTranscript.launched_agent(tool_use_id)` (agent id from the Agent tool_result via `AGENT_ID`); `open_launches()`, `open_kinds(kinds)`, `open_skill_forks()`; `fork_children.py:72` `child_ids(fork_transcript, fork_id)` returns `(live child ids, unresolved launch tool_use_ids)`; CLI `fork_children.py <fork id> [--repo PATH]` prints JSON; `fork_children.py:213` `hook_agent_transcript(hook, agent_id)` finds the fork transcript beside the event's session transcript, else `code_wait.agent_transcript` (`code_wait.py:117`, newest transcript for the id under any `projects/*/*/subagents/`).
- The main session's own agent id of a Skill fork: the `agentId` in the Skill call's `toolUseResult` (section 1).

### 7. End of a code fork's lifecycle and how readers decide it is finished

- Skill steps ending the run: `skills/code/SKILL.md:26` (every STOP writes `<run folder>/stop.md` and ends with a `To go on:` line); Phase boundary decision and blocks B/C (`:67-77`, `skills/code/phase-end-block.md`); `closing-phases.md` skills for close passes.
- After the fork returns, the main session runs `code_relay.py` (`code_relay.py:1-26` docstring): prints the newer of `stop.md` / `review-stop.md` between USER TEXT markers; exits 1 with `NO_STOP_RULE` when no new stop; writes `relayed` (name and mtime) so a second relay exits 1; records `code_stop_record.record_stop`; a stop on a changed tree after a clean review is bounced via `bounced`.
- Close pass: `lib/close_pass_boxes.py` (phases, open criteria boxes, tick) and `lib/fork_close_pass.py` (`run_ticks` `:~99`, `ran_close_branch` `:106`, `open_boxes_of_ticked_phase`, `ticked_close_passes`) decide whether a run ended on a close pass ticked without /close-branch or with open boxes.
- Finished-agent tests: `loop_transcript.agent_finished` (meta `finished` or SubagentHandback delivered), `agent_interrupted`, `code_wait.finished_transcript(agent_id)` `:126`, `code_wait.wait_agent` `:581` (prints `Still working` or the report; `AGENT_REPORTS_DIR` `:82` keeps the printed report line per agent id), `open_child_gate.code_fork_deny_reason` (denies a fork's hand-back with a live child, once per child).
- Hand-back state: `handback_store.hand_back_standing(session_id)` `:358`, `hand_back_gap` `:447`, `unreviewed_streak` `:461`, `ended_on_unreviewed_fix` `:474`; stop-file readers in `code_relay.py:69` (`stops = [folder / name for name in (*STOP_FILES, *PREVIOUS_STOP_FILES) ...]`).
- Review loop's process: `code_wait.running_review_pid` (the `pid` file plus `pid_is_alive`), `loop_dir`, `fork_children.stop_fork_loop` `:50`.
- API-error ending: `script_utils.last_api_error` `:1287`, `ends_on_api_error` `:1312`; `lib/api_error_stop.py` `error_reason`, `resume_epoch`.

### 8. How scripts decide a process or session is alive; how tests fake one

- `scripts/lib/process_group.py:22` `pid_is_alive(owner_pid)`: `int()` conversion, `os.kill(pid, 0)`, `PermissionError` counts alive, `<=0`/overflow dead. `:51` `group_is_alive`; `group_id`, `stop_group`, `ProcessQueryError`; `scripts/CLAUDE.md` says no other `os.kill(pid, 0)`.
- `session_registry.live_session_rows` (section 1) and the derived lookups; `other_live_sessions_in(folder, own_session_id)` matches rows by `cwd` inside the folder.
- `scripts/lib/dirty_writers.py`: `dirty_writers(repo, others, dirty, since, own_session_id)` `:79` returns `DirtyWriters(own_wrote, writers, unread)` (`sole_writer()`), `holder_with_paths(repo, dirty, own_session_id, commit="HEAD")` returns `HolderPaths(row, paths)` or None (fail-open), `own_written_paths`, `dirty_paths_written`, `other_session_paths`. Evidence is write calls with absolute paths in the session and subagent transcripts after the commit time (`loop_transcript.written_paths(transcript, since, succeeded_only)` `:~468`).
- `scripts/lib/shared_clones.py:25` `is_shared_clone(directory)`; `CLAUDE_SHARED_CLONES` env (`SHARED_CLONES_ENV`); `shared_clone_roots()`; fail-open with a stderr line.
- `process`-level checks in code scripts: `code_wait.running_review_pid`, `fork_children.py` loop reads (`LOOP_*` constants `:36-45`).
- Faking a live one in tests:
  - Registry row with the test's own pid: `tests/scripts/test_dirty_writers.py:36-38` `{"pid": os.getpid(), "sessionId": ..., "name": ..., "cwd": ...}` written to `<CLAUDE_CONFIG_DIR>/sessions/<id>.json`, with `CLAUDE_CONFIG_DIR` patched through `unittest.mock.patch.dict(os.environ, ...)` (`:33-35`); `test_phase_start.py:71-73` `write_live_session(name)` and `:280-285` `register_live_session(session_id, cwd, name, wrote)`; `:343-344` `unregister_live_session` removes the row file.
  - A dead one: delete the row file (`test_phase_start.py:343`); no test helper for a dead pid exists in these files.
  - Agent transcripts: `test_fork_children.py:58-84` `setUp` builds `config/projects/proj/session/subagents/`, `write_agent(agent_id, records, meta)`, `write_fork(records, agent_type)`; `test_open_child_gate.py:105` `write_child(agent_id, meta)` with `{"finished": True}` for ended.
  - A live process for loop checks: `test_fork_children.py:283` `start_process(marker)`, `:293` `record_loop_pid`, `:302` `set_pid_file_time`.
  - Shared clones: `CLAUDE_SHARED_CLONES` env pointed at a temp repo (`shared_clones.py` docstring).

### 9. Tests for existing gates; helpers; runner

- Layout: `tests/scripts/test_<script>.py`; gates tests: `tests/scripts/test_fork_write_scope.py` (hook path from env `FORK_WRITE_SCOPE` defaulting to `toolkit_paths.GATES_DIR / "fork_write_scope.py"`; `run_hook(file_path, agent_type)` builds `{"tool_name": "Write", "tool_input": {...}, "agent_type": ...}`, removes `CLAUDE_SKIP_HOOKS` from env, runs `subprocess.run([sys.executable, str(HOOK)], input=json.dumps(payload))`; `decision(result)` returns `allow` for empty stdout or `hookSpecificOutput.permissionDecision`; `setUp` builds a temp repo with `.git/HEAD` and `code-phase`/worktree dirs; asserts the reason starts with `[fork-write-scope] `), `test_fork_children.py` (env `FORK_CHILDREN_SCRIPT`; `hook(task_id, tool_name, session_id)` builds a PreToolUse event with `hook_event_name, tool_name, tool_input, session_id, transcript_path`; `assert_passes`, `assert_denied_naming`; a comment says no captured TaskStop event exists), `test_open_child_gate.py` (`hand_back(records, agent_type, agent_id)`, `fork_hand_back`, `assert_fork_denied`, `skill_records`, `launch`, `launch_result`, `notification` helpers), `test_calibration_guard.py`, `test_deny_rule_check.py`, `test_dirty_writers.py`, `test_phase_start.py`, `test_code_review_start.py`, `test_coder_gate.py`.
- `tests/scripts/toolkit_paths.py`: `TREE_CLAUDE_DIR`, `CLAUDE_DIR` (env `TOOLKIT_CLAUDE_DIR`), `REPO_ROOT`, `SCRIPTS_DIR`, `CODE_DIR`, `REVIEW_DIR`, `TELEMETRY_DIR`, `LIB_DIR`, `TOOLS_DIR`, `GATES_DIR`, `CODE_SKILL_FILE` (`skills/code/SKILL.md`), `CODE_PHASE_END_FILE`, `CODE_FORK_AGENT_FILE`, `OPENCODE_AGENTS_DIR`, `HOOK_INPUT_LIB_MODULES` (modules a copied `hook_input.py` imports: `hook_input.py, script_utils.py, import_guard.py, gate_refusal.py`), `CODER_GATE_LIB_MODULES` (modules a copied `coder_gate.py` imports, including `agent_names.py`, `loop_transcript.py`, `fork_close_pass.py`, `stop_file_names.py`), `script_in(scripts_root, name)` `:80`, `scripts_copy_with_sentinel_boxes` `:91`, `guard_real_ledger` `:110`, `force_suites_setting_off` `:133`, `absolutize_import_paths` `:139`, `set_mise_offline` `:150`, `first_python_that_starts` `:54`, `REAL_PLANS_ENABLED`. Importing it guards the real ledger and sets `MISE_OFFLINE`.
- Other helpers: `tests/scripts/edit_transcripts.py` (`AFTER_HEAD`, `edit_lines(edited_paths, timestamp)`), `tests/scripts/test_loop_transcript.py` (`INTERRUPT_SHAPES`, `assistant_record`, `interrupt_record`, imported by `test_fork_children.py:16`), env vars `HANDBACK_STORE_DIR`, `CLAUDE_CONFIG_DIR`. Fixtures dir `tests/scripts/fixtures/` (packets `review-loop-*.txt`, `subagent_api_error_last_record.json`, `start_review_script.txt`, plan finalization and spec AC files); `owner_line_fixtures.py`, `merge_fixtures.py`.
- Runner: `tests/parallel_tests.py` runs each `tests/scripts/test_*.py` as its own process, `nproc` at a time, slowest first; `parallel_tests.py test_a.py test_b.py` runs named files from `tests/scripts`; unknown name exits non-zero; `SHARDS = {"test_review_loop_script.py": 4}`; per-file timeout `FILE_TIMEOUT_SECONDS` (default 1200, env `TEST_FILE_TIMEOUT_SECONDS`); niceness 10; `SUITE_SUMMARY_FILE`. `tests/run.sh` runs `tests/lint.sh`, a duplicate check, the full parallel run, and writes a suite receipt. `tests/lint.sh <changed .py files>` applies `ruff.toml` and the complexity gate (`docs/toolkit-script-rules.md`).
- `docs/toolkit-script-rules.md` rules touching these surfaces: gate hook scripts capture a real event of each type as a fixture; tests live at `tests/scripts/test_<script>.py` reading the script path from one env variable; changed test files run through `python3 tests/parallel_tests.py <file>`; a hook's fields are not assumed to hold a result at that event; a format has one reader and a `check`.

### 10. Where the code skill and its launch steps live

- `skills/code/SKILL.md` (137 lines) and `skills/code/phase-end-block.md` (61 lines). Frontmatter (`:1-8`): `name: code`, `context: fork`, `agent: code-fork`, `model: sonnet`, `allowed-tools: [Agent, Bash, Read, Skill]`. The description (`:3`) covers the relay (`code_relay.py`), the stop's `To go on:` line, cancelling a running fork (SendMessage `stop`; TaskStop after the stop names each dispatched agent as stopped; `fork_children.py <code-fork id>`).
- Body sections: `## Modifiers` (`+fast`), `## Instructions` (run folder; ending the run; waiting with `code_wait.py agent <agentId>`; run notes; Resume; plan impacts; steps 0-6), `## Reading a plan`, `## Task` with `$ARGUMENTS`.
- Launch steps: step 0 no arguments (`resolve-task-dir.sh`), step 1 modifiers, step 2 plan file/pasted plan (`coder_gate.py clear`, phase determination from `## Phase Status`, gate bullet with `— gate:`), step 3 dispatch (`phase_start.py --new-run | --resume | (none)`, `gate_commands.py`, `coder_gate.py set`, `coder_packet.py`, `coder_gate.py finish`), step 5 review (`code_review_start.py <lane> <plan path> <N> <run folder>/handoff.txt --base <phase base> --detach`, `code_wait.py review`), Resume paragraph (`:30`): task text starting with `resume` and an absolute plan path; run `phase_start.py --resume`, then `review_fix.py launch --fix <file> --user-ruled <N> --session-ruled <M> --repo <repo> --detach`.
- The skill text never names a rule about launching a second fork for the same plan; the skill's words about a launch are the forms above. Other skills that call `/code`: `skills/eng-spec/phases/7-handoff.md:14` (`/code <task dir>/spec.md`), `skills/triage/SKILL.md:46` (`/code +fast`), `skills/verify-branch/SKILL.md:3`, `skills/drive/SKILL.md:3` (mentions only).
- Agent file: `agents/code-fork.md` (frontmatter `name: code-fork`, `model: sonnet`, `disallowedTools: Edit, NotebookEdit`).
- Opencode ports: `opencode/.config/opencode/agents/` (port of agents; repo CLAUDE.md propagation sweep).

## Dormant scaffolding

- `scripts/lib/agent_names.py:8` `REVIEW_LOOP_AGENT_TYPE`: referenced in the gates list (`scripts/CLAUDE.md` owner line "agent type names the gates key on"); within the surfaces read here, `FORK_AGENT_TYPE` has the production users (`fork_write_scope.py`, `open_child_gate.py`, `fork_children.py`); a full `rg` of `REVIEW_LOOP_AGENT_TYPE` was not run.
- `session_registry.live_owner_label`, `session_display_name`, `session_subagents_dir`: defined (`session_registry.py`); callers were not enumerated.
- `PHASE_RUN_FILE` `run.json` key `plan` is written (`code_wait.py:226-241`) and read through `phase_asks.PLAN_KEY` per the docstring; readers beyond that were not enumerated.
- The `if` field on a PreToolUse hook is used once (`settings.json:343`).

## Code References

- `scripts/lib/agent_names.py:6` — `FORK_AGENT_TYPE = "code-fork"`.
- `scripts/lib/import_guard.py:29,38` — `crash_line`, `guard`.
- `scripts/lib/gate_refusal.py:24,31,41` — `refusal_reason`, `decision_line`, `emit_decision`.
- `scripts/lib/hook_input.py:367` — `run_gate(main)`.
- `scripts/lib/session_registry.py:54` — `live_session_rows`; `:71` `identified_session_rows`; `other_live_sessions_in`.
- `scripts/lib/process_group.py:22` — `pid_is_alive`.
- `scripts/lib/loop_transcript.py:190` `read_skill_fork`; `:409` `agent_meta`; `:416` `subagent_entries`; `:426` `own_tool_calls`; `:439` `children_named_by_meta`; `:447` `finished_by_meta`; `:452` `agent_finished`; `:566` `agent_interrupted`.
- `scripts/lib/script_utils.py:1165-1195` — subagent file naming; `:696` `git_path`; `:785` `repo_root`; `:793` `work_tree_top`; `:1287` `last_api_error`; `:1815-1830` session state helpers.
- `scripts/lib/stop_file_names.py:4-22` — stop file names.
- `scripts/lib/code_stop_record.py:24,31` — `record_stop`, `last_stop`.
- `scripts/lib/code_run_names.py` — script and verb names.
- `scripts/lib/dirty_writers.py:79` — `dirty_writers`; `scripts/lib/shared_clones.py:25` — `is_shared_clone`.
- `scripts/lib/plan_format.py:138,180,247,341,745` — `phase_spans`, `phase_section`, `phase_status_entries`, `parse_plan`, `phase_text`.
- `scripts/gates/fork_write_scope.py:141,158,181` — `write_deny_reason`, `unread_overwrite_denied`, `main`.
- `scripts/code/fork_children.py:61,67,72,213,224,248` — `is_live_agent`, `is_code_fork`, `child_ids`, `hook_agent_transcript`, `taskstop_deny_reason`, `run_hook_verb`.
- `scripts/review/open_child_gate.py:66,86` — `live_children`, `code_fork_deny_reason`.
- `scripts/review/handback_store.py:55,60,295,317` — `store_dir`, `session_file`, `was_recorded`, `record`.
- `scripts/code/code_wait.py:78,117,195,200,226,244` — `AGENT_ID`, `agent_transcript`, `phase_dir_or_none`, `phase_dir`, `write_phase_run`, `read_phase_run`.
- `scripts/code/phase_start.py:85-144,275,316,371` — start record helpers, `other_run_refusal`, `write_record`, `main`.
- `scripts/code/code_relay.py:50-51,69` — `RELAYED_FILE`, `BOUNCED_FILE`, stop files read.
- `scripts/telemetry/hook_local_row.py:~34` — `skill_use_row`.
- `settings.json:251` PostToolUse; `:280` Skill matcher; `:336` PreToolUse; `:471-477` TaskStop matcher; `:462-469` Write matcher.
- `skills/code/SKILL.md:1-8, 22-30, 43-69` — frontmatter, run folder, resume, launch steps.
- `tests/scripts/test_fork_write_scope.py:14-35`, `tests/scripts/test_fork_children.py:58-125`, `tests/scripts/test_open_child_gate.py:95-152`, `tests/scripts/test_dirty_writers.py:36-38`, `tests/scripts/test_phase_start.py:71-73,280-285` — test shapes.

## Patterns Found

- One PreToolUse gate script per concern under `scripts/gates/` (or beside its domain in `code/`, `review/`), registered as `sh ~/.claude/scripts/tools/hook-python <path>` in `settings.json`; a `hook` verb on a CLI script is also used (`fork_children.py hook`, `handback.py hook dispatch`).
- Deny output is one JSON line from `hook_input.emit_decision("deny", reason)` with the `[gate-name]` prefix; exit 0.
- Import-time crashes handled by `import_guard.guard(NAME, __name__)` before other toolkit imports; a gate states fail-open or fail-closed in its docstring and comments.
- "Once per agent/session" denies kept as rows in the handback store (`was_recorded` then `record`).
- Env overrides for tests: `CLAUDE_CONFIG_DIR`, `HANDBACK_STORE_DIR`, `CLAUDE_SHARED_CLONES`, script path env vars per test (`FORK_WRITE_SCOPE`, `FORK_CHILDREN_SCRIPT`), `CLAUDE_SKIP_HOOKS`.
- Transcript readers walk records through `script_utils.transcript_record`, `makes_own_calls`, `record_tool_calls`.
- Sibling subagent transcripts and metas share one folder; parent links by meta `parentAgentId`.
- Run state is per git dir (`<git dir>/code-phase`), so a linked worktree has its own run folder.

## Reuse Inventory

- `emit_decision(decision, reason) → None` — `scripts/lib/gate_refusal.py:41` (re-exported by `hook_input`) — prints the PreToolUse deny/allow JSON.
- `decision_line(decision, reason) → str` — `gate_refusal.py:31`.
- `refusal_reason(reason) → str` — `gate_refusal.py:24`.
- `hook_name() → str` — `gate_refusal.py:15`.
- `guard(gate_name, module_name, tool) → release fn` — `scripts/lib/import_guard.py:38`.
- `crash_line(gate_name, error, before_read, tool) → str` — `import_guard.py:29`.
- `run_gate(main)` — `scripts/lib/hook_input.py:367`.
- `tool_input_of(payload)`, `edited_file_path(tool_input)`, `read_stdin_text()`, `emit_stderr(text)`, `jq_field` — `hook_input.py:146,152,40,44,135`.
- `FORK_AGENT_TYPE`, `REVIEW_LOOP_AGENT_TYPE` — `scripts/lib/agent_names.py:6,8`.
- `agent_meta(path, report_torn) → dict` — `loop_transcript.py:409`.
- `subagent_entries(folder, report_torn)` — `loop_transcript.py:416`.
- `children_named_by_meta(fork_transcript, fork_id, report_torn) → [ids]` — `loop_transcript.py:439`.
- `agent_finished(path) → bool`, `finished_by_meta(path)`, `agent_interrupted(path)` — `loop_transcript.py:452,447,566`.
- `LoopTranscript(path)` with `open_launches`, `open_skill_forks`, `open_kinds`, `open_dispatches`, `launched_agent`, `skill_forks`, `messages_sent`, `resumes`, `handback_lines` — `loop_transcript.py` (class near `:140-405`).
- `own_tool_calls(path) → [(name, input)]` — `loop_transcript.py:426`; `written_paths(path, since, succeeded_only)`.
- `child_ids(fork_transcript, fork_id)`, `is_live_agent`, `is_code_fork`, `hook_agent_transcript` — `scripts/code/fork_children.py:72,61,67,213`.
- `live_children(transcript)` — `scripts/review/open_child_gate.py:66`.
- `agent_transcript(agent_id)`, `finished_transcript(agent_id)`, `phase_dir(repo)`, `phase_dir_or_none(repo)`, `read_phase_run(repo)`, `write_phase_run(...)`, `running_review_pid(repo)`, `loop_dir(repo)`, `AGENT_ID`, `checked_agent_id(word)` — `scripts/code/code_wait.py:117,126,200,195,244,226,207,217,78,189`.
- `live_session_rows()`, `identified_session_rows()`, `row_for_name(name)`, `row_for_session_id(id)`, `live_row(name_or_id)`, `other_live_sessions_in(folder, own_id)`, `session_transcript(id)`, `session_transcripts(id)`, `session_and_subagent_transcripts(id)`, `session_subagents_dir(id)`, `sessions_dir()`, `projects_dir()`, `config_dir()`, `holder_label(row)`, `live_names(rows)`, `session_display_name(id)`, `live_owner_label(id)`, `SessionLookupError` — `scripts/lib/session_registry.py`.
- `pid_is_alive(pid)`, `group_is_alive(group)`, `group_id(pid)`, `stop_group` — `scripts/lib/process_group.py:22,51,43`.
- `dirty_writers(...)`, `holder_with_paths(...)` — `scripts/lib/dirty_writers.py:79`.
- `is_shared_clone(directory)`, `shared_clone_roots()` — `scripts/lib/shared_clones.py:25`.
- `record_stop(session, run_folder, repo_top, go_on)`, `last_stop(session)` — `scripts/lib/code_stop_record.py:24,31`.
- `store_dir()`, `session_file(id)`, `record(session_id, kind, **fields)`, `was_recorded(session_id, agent_id, kind)`, `latest(session_id)`, `hand_back_standing(session_id)` — `scripts/review/handback_store.py:55,60,317,295,345,358`.
- `STOP_FILE`, `REVIEW_STOP_FILE`, `STOP_FILES`, `PREVIOUS_STOP_FILES`, `MOVED_ASIDE_STOPS`, `LOOP_DIR_FILE` — `scripts/lib/stop_file_names.py`.
- `PHASE_START_SCRIPT`, `REVIEW_START_SCRIPT`, `WAIT_SCRIPT` — `scripts/lib/code_run_names.py`.
- `parse_plan(lines, closing_skill)`, `parse_plan_with_closing_phases(lines)`, `phase_status_entries`, `phase_spans`, `phase_section`, `phase_text`, `moved_phases`, `PlanFormatError`, `PLANS_DIR`, `SPEC_FILE_NAME` — `scripts/lib/plan_format.py`.
- `plan_check.py owner <plan>` — `scripts/code/plan_check.py:79`.
- `script_utils`: `git_path(cwd, name)`, `repo_root(cwd)`, `work_tree_top(path)`, `head_commit(cwd)`, `transcript_record(line)`, `last_transcript_record(path)`, `makes_own_calls(record)`, `record_tool_calls(record)`, `read_json_object(file, report_torn)`, `write_text_atomically(path, content)`, `state_file_path(dir, name, suffix)`, `read_jsonl(path)`, `append_jsonl`, `session_state_path`, `write_session_state`, `read_session_state`, `read_ledger`, `sibling_transcript_path`, `subagent_*` names — `scripts/lib/script_utils.py` (lines in Code References).
- `shell_command_words.script_call_arguments(command, script_name)` — used at `fork_children.py` to see a script call in a Bash command (module `scripts/lib/shell_command_words.py`).
- `file_lock` (`scripts/lib/file_lock.py`) — the one flock helper per `scripts/CLAUDE.md`.
- `tools/hook-python` — `scripts/tools/hook-python` — runner shim for hooks.
- `tools/resolve-task-dir.sh [<path-or-ticket>] | --home <slug>` — `scripts/tools/resolve-task-dir.sh`.
- Test helpers: `toolkit_paths.*` (`tests/scripts/toolkit_paths.py`), `edit_transcripts.edit_lines`, `test_fork_children.{tool_result_record, launch_result_for, unresolved_launch_result, bash_record, stamped}` (`:30-55`), `test_open_child_gate.{launch, launch_result, notification}`, `test_loop_transcript.{INTERRUPT_SHAPES, assistant_record, interrupt_record}`, `tests/parallel_tests.py`, `tests/run.sh`, `tests/lint.sh`.
