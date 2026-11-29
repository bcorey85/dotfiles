---
date: 2026-11-29
git_commit: f5f5bd98f
branch: fix/lane-owner-record
topic: Lane files, lane scripts, session identity sources, transcript-stop detection and their tests
tags: [lanes, herdr, session-registry, wake-limited, transcripts, tests]
status: complete
---

# Research: Lane files, lane scripts, session identity and transcript-stop detection

## Findings

### 1. Lane file fields, writers, readers

- Location: `${XDG_STATE_HOME:-~/.local/state}/herdr-lanes/<name>.json`, plus `lanes.lock` (a relative `XDG_STATE_HOME` is ignored). Lock timeout `LOCK_TIMEOUT_SECONDS = 10`.
- Fields: `claude/.claude/scripts/lib/lane_entries.py:19` `FIELDS = ("name","worktree","main_checkout","branch","brief","session_id","reports_to","started_at")`; optional `:20` `OPTIONAL_FIELDS = ("base_commit",)`.
- Field rules (`lane_entries.py:104-114`): `session_id` and `reports_to` accept any text, empty included; `started_at` is ISO with offset to the second; `base_commit` is a 40- or 64-hex id.
- Writers (`lane_entries.py` is the sole writer; `_write` at 242 writes indent 2, `ensure_ascii=False`, atomically via `script_utils.write_text_atomically`):
  - `add_entry(name, worktree, main_checkout, branch, brief, reports_to, base_commit=None)` :260 sets `session_id` to `""` and `started_at` to now; raises `LaneExistsError` if the worktree folder exists.
  - `set_session(name, session_id, brief=None)` :284 changes only `session_id` and (optionally) `brief`.
  - `remove_entry(name)` :297.
  - No verb or function updates `reports_to` after `add`.
- Readers in `lane_entries.py`: `validate_entry` :117, `read_entry` :155 (the single grammar), `read_named_entry` :176, `entry_files` :184, `all_entries` :197, `is_lane_session(session_id)` :208, `entry(name)` :216, `entry_containing(path)` :225. Exceptions: `LaneFileError(file, field, expected)`, `LaneExistsError`, `LaneNotFoundError`.
- CLI `claude/.claude/scripts/tools/lanes.py` (128 lines): verbs `add` (`--name --worktree --main-checkout --branch --reports-to` default `""`, `--base-commit`, brief on stdin with trailing newlines stripped), `set-session N ID [--brief-stdin]`, `remove`, `get N | --containing PATH`, `path N`, `list`, `check [FILE...]`. Exit 1: a live entry on add, or no entry on set-session/remove. Exit 2: bad file, lock, OS error or usage error.
- `scripts/.local/lib/lane_list.py` (41 lines): `LaneListError`; `lanes_cli_path(timeout)` sources `toolkit-tools.bash` in bash; `read_lane_entries(timeout)` runs `lanes.py list` and returns `["lanes"]`. Used by `herdr-lane-sweep` and `herdr-worktree-prune`.
- `scripts/.local/lib/lane-env.zsh` (27 lines): in a herdr pane (`HERDR_ENV==1`) reads `<state>/herdr-lanes/${PWD:A:t}.json`, matches the line `\n  "worktree": "<pwd>"` (the `_write` indent-2 form) and exports `CLAUDE_CODE_DISABLE_CRON=1`.
- `scripts/.local/lib/toolkit-tools.bash`: `:7` `lanes_cli=${HERDR_LANES_CLI:-$HOME/.claude/scripts/tools/lanes.py}`; `:9` `session_pane=${HERDR_SESSION_PANE:-.../session_pane.py}`; `lane_claude="CLAUDE_CODE_DISABLE_CRON=1 claude"`.

### 2. How herdr-worktree creates a lane file

`scripts/.local/bin/herdr-worktree` (427 lines):
- Header `:63-69` describes the entry: brief, worktree, branch, main checkout, starting session's name.
- `--fork`: reads `claude_session` from `herdr-api pane current` (`.result.pane.agent_session.value`) at `:293-298`.
- `:300` runs `herdr-lane-sweep` (a failure only warns).
- `:304` `claimant=$(python3 "$session_pane" sender 2>/dev/null | jq -r '.name // empty' ...) || claimant=""`; `:305-309` when non-empty it calls `claim_branch "$main_checkout" "$branch" "$claimant"`.
- `:314-317` a stale entry is removed with `lanes.py remove "$label"`.
- `:386-387` `printf '%s' "$prompt" | python3 "$lanes_cli" add --name "$label" --worktree ... --main-checkout ... --branch ... --reports-to "$claimant" ${base_commit:+--base-commit ...}`. On failure it warns the lane entry is not written and `herdr-lane-resume` will not know the lane; the run goes on.
- So: `reports_to` = the sender's registry `name` (empty when unnamed); `brief` = the `--prompt`/`--prompt-file` text; `session_id` starts empty.
- `:400` `herdr-dev ... "$worktree" "$ws" "$claude_session" "$prompt"`; `:411-418` after a claude agent appears, `detach herdr-worktree-watch <ws> <worktree> <main_checkout> <claude_pane> <claude_session>`.

### 3. herdr-lane-resume

`scripts/.local/bin/herdr-lane-sweep`-sibling `scripts/.local/bin/herdr-lane-resume` (478 lines):
- Verbs: `<name>` (resume), `--close [--prune] <name|path>`, `-h`.
- `resume_lane` (143-177): reads `worktree`, `main_checkout`, `session_id`, `brief` through jq from `lanes.py get`. Fails when the worktree is gone, when `session_id` is empty, when `session_pane.py agents-in` shows a live agent, or when `workspaces_on` shows an open workspace. Opens the workspace with `herdr worktree open` (or `herdr-api workspace create` under tuios) and runs `herdr-dev --headless --resume "$wt" "$ws" "$session" "$brief"`.
- Close: `close_lane` (434-455), `close_gone_lane` (420-432), `entryless_close` (355-375), `close_and_remove` (327-351; uses `herdr-worktree-prune --check <wt> [--lane]` via `prune_check_allows`, and `--remove --wait`), `drop_lane_entry` (413-416) runs `lanes.py remove`.
- `HERDR_LANE_CLOSE_WAIT` default 10, validated by `checked_close_wait` (204-208). Exit 1 on `fail`; `known_lanes` lists names.
- The only change it makes to a lane file is the `remove`; it never rewrites an entry.

### 4. Lane listing

- `claude/.claude/scripts/tools/lane_status.py`, wrapped by `scripts/.local/bin/lane-status` (`exec python3 "$HOME/.claude/scripts/tools/lane_status.py"`). Modes: default, `--changes`, `--git`.
- `read_lanes` :267 reads through `lane_entries.all_entries`; agents come from `herdr_agents.claude_agents()` (failure: exit 2 in default mode, stderr note in `--git`).
- Default and `--changes` per-lane output: `<name>: <status>`, `waiting on N background job(s)`, `dead (no agent|worktree gone|login expired|api error)`; plus memory, scratch and viewer lines. A lane whose agent is working prints nothing. `lane_line` :246; `idle_line` :228 uses `herdr_agents.herdr_agent_transcript`, `script_utils.last_api_error`, `api_error_stop.error_reason`. `--changes` keeps `<state>/lane-status/seen.json`.
- `--git`: `lane_git_line` :370-385 prints `<name>: <branch>, <state>, <K> dirty[, finished idle (Claude RSS ...)], reports_to <name or ->`.
- Other lane listings: `lanes.py list`; `herdr-lane-resume` `known_lanes`; `herdr-worktree-prune` (via `lane_list`); `herdr-lane-sweep` (via `lane_list.read_lane_entries(120)`).

### 5. How scripts learn live sessions; name and id by source

- Registry rows: `~/.claude/sessions/<pid>.json` (or `$CLAUDE_CONFIG_DIR/sessions`). Keys seen in a real row: `cwd, entrypoint, kind, name, nameSince, nameSource, pid, pidDomain, procStart, sessionId, startedAt, status, statusUpdatedAt, updatedAt, version` (some rows also hold `agent`).
- `claude/.claude/scripts/lib/session_registry.py`: `live_session_rows` :51 (rows whose pid is alive), `row_for_name` :68, `row_for_session_id` :76, `other_live_sessions_in(folder, own_session_id)` :84, `holder_label(row)` :123, `session_display_name(session_id)` :130 (returns the row `name` for the matching `sessionId`); also `config_dir_override`, `sessions_dir`, `projects_dir`, `session_transcripts`, `session_subagents_dir`, `session_transcript`, `session_and_subagent_transcripts`.
- Name (ListAgents name) = registry row `name`. Id = registry row `sessionId`; transcripts are `projects/*/<sessionId>.jsonl`.
- herdr-api: `pane current`, `pane get`, `agent list`, `agent get` give `agent_session.value` (the session id) and `cwd`; no name. `herdr_agents.py`: `herdr_reply` :22, `listed_agents` :43, `claude_agents` :53, `herdr_agent_session_id` :58, `herdr_agent_transcript` :67 (None on zero or several matching transcripts), `agents_in(directory, agents)` :84; `HERDR_CALL_TIMEOUT_SECONDS = 20`; `PaneCallError`.
- `tools/session_pane.py` (164 lines): `sender` uses `$CLAUDE_CODE_SESSION_ID` through `session_registry.session_display_name`, else the `herdr-api pane current` session id through the same function; prints `{"name":...}`, or `{"name":null,"reason":...}` with exit 1 (no name) or 2 (herdr-api failed). `resolve ARG` gives `pane_id` and `via`. `agents-in FOLDER [KIND]` prints a JSON list.
- `herdr-api` is a shim: under tuios it runs `$runtime_dir/herdr/bin/herdr` with `HERDR_SOCKET_PATH="$TUIOS_SOCKET.herdr"`, else `herdr`.
- `herdr-dev` `:141-150`: `session_name=$(printf '%q' "$(basename "$dir")")`; with a session, `claude --resume <id>[ --fork-session] --name <session_name>`; with no session but a prompt, `claude --name <session_name>`.

### 6. Server restart and `claude --resume`

- No code handles a herdr server restart specifically. Traces:
  - `lane-env.zsh` comment: a restored pane types herdr's own `claude --resume`.
  - `herdr-worktree-watch` ~`:127`: a restarting server makes `workspace get` exit non-zero, so only `workspace_not_found` counts as closed.
  - `herdr-lane-resume` resumes with `--resume <id>` (no `--fork-session`) and `--name <worktree basename>`.
  - `phase_start.derived_name_match` accepts a `<cwd folder>-<2 hex>` derived name; registry `nameSource` records how a name was set.
  - `herdr-phase-change` takes a new session id after `/clear`; `herdr-worktree-watch` stores the id the pane reports once it differs from the parent id.
- The code does not show whether `claude --resume` keeps or changes the registry `sessionId` or `name` beyond the `--name` flag passed; the lane file's `session_id` is rewritten only by `set-session` (watch, phase-change).

### 7. herdr-wake-limited

`scripts/.local/bin/herdr-wake-limited` (429 lines, python):
- Finds panes: `claude_agents_with_panes` :115 over `herdr_agents.claude_agents`; `is_waiting` :124 (status idle or done). `handle_pane` :260 reads the screen with `agent read --source visible --lines 15`; helpers `holds_limit_reset_prompt`, `login_expired_line`, `input_may_hold_text`.
- Transcript: `resume_stopped_pane` :332-373 reads `herdr_agent_session_id` and `herdr_agent_transcript`, then `script_utils.last_api_error(path, report_unreadable=True)`; `api_error_stop.resume_epoch(record, now)` decides the time; `herdr_api("agent","prompt",pane_id,RESUME_PROMPT)` sends the prompt.
- State under `xdg_state_home()`: `herdr-wake-limited.noticed` (JSON list of pane ids), `herdr-wake-limited.resumed` (`{session_id: {"uuid","count"}}`; legacy format is a list of uuids), `herdr-wake-limited.log`, `herdr-lane-sweep.stamp`, `herdr-lane-sweep.log`.
- `run_lane_sweep` :292-329 runs `herdr-lane-sweep` at most once per 10 minutes, 300 s timeout, own process group, fail-open.
- `main` :376-425: exit 0 when herdr gives no agent list; under tuios neither state file is read or written.
- No lane file is read in this script.

### 8. Transcript-stop helpers

- `claude/.claude/scripts/lib/script_utils.py`: `CONVERSATION_RECORD_TYPES` :56, `TRANSCRIPT_UNREADABLE = "transcript unreadable"` :57, `TRANSCRIPT_TAIL_BYTES = 65536` :1190, `transcript_tail_lines(path, tail_bytes)` :1193, `last_transcript_record(path)` :1242, `last_api_error(path, report_unreadable=False)` :1256, `ends_on_api_error(path)` :1276.
- `lib/api_error_stop.py` (82 lines): `error_reason(record)` :28, `reset_epoch` :42, `record_epoch` :53, `resume_epoch(record, now=None)` :64; constants `LOGIN_WORDS`, `RESET_MARGIN_SECONDS=60`, `SERVER_ERROR_WAIT_SECONDS=300`, `MAX_RESUME_AGE_SECONDS=86400`, `MAX_CONSECUTIVE_RESUMES=3`.
- `lib/herdr_agents.py` (see 5): `herdr_agent_transcript` maps an agent to its transcript.
- Callers: `last_api_error` in `lane_status.py:236` and `herdr-wake-limited` (`resume_stopped_pane`); `ends_on_api_error` in `loop_transcript.py:360`; `last_transcript_record` in `fork_children.py:146,271` and `loop_transcript.py:525`.

### 9. Sweep, watch, phase-change

- `herdr-lane-sweep` (301 lines, python): reads lanes through `lane_list.read_lane_entries(120)`; uses `name`, `worktree`, `main_checkout`, `branch`, `base_commit`; does not read `brief`, `reports_to` or `session_id`. Closes with `herdr-lane-resume --close <name>`; prints `closed <name>` or `kept <name>: <reason>`; exit 1 when the list is unreadable; `HERDR_LANE_SWEEP_DEADLINE_SECONDS` default 60.
- `herdr-worktree-watch` (171 lines): args `<ws> <worktree> <main_checkout> <claude_pane> <parent_session>`. Polls `herdr-api pane get` for `.result.pane.agent_session.value`; waits while empty or equal to the parent id. `lane_entry_for_worktree` runs `lanes.py get "$label"` and checks `.entry.worktree == $worktree`. `:106` `lanes.py set-session "$label" "$session"`; a failure is logged as session id not stored. Recovery step 1 is `herdr-lane-resume $label` when the entry holds a session id. Does not read `reports_to` or the brief.
- `herdr-phase-change` (124 lines): `session_pane.py resolve <target>`; a non-slash prompt gets prefix `[from orchestrator pane <pane id>] `; `:82` `prompt="$prompt [report to session $sender]"` (sender from `session_pane.py sender`; no name sends nothing, exit 1). Sends `/clear`, waits for a new session id, waits idle/done, sends the prompt. `:118-123` `lanes.py get --containing "$cwd"` then `printf '%s' "$prompt" | lanes.py set-session "$lane" "$new_session" --brief-stdin`; failure only warns. The stored brief therefore includes the `[report to session ...]` suffix; `reports_to` is not updated.
- Other readers of `reports_to` / lane identity:
  - `code/code_wait.py:475-487` `lane_reports_to(repo)` (fail-open, stderr note) used by `cap_reached_stop_line` and `cap_ruler_line`.
  - `code/phase_start.py:334-368` `report_to_refusal(repo)` and `derived_name_match`: with `--new-run`, a `reports_to` that no live registry row carries as `name` stops the run and lists the live names; a derived-name fit or unreadable file passes.
  - `review/review_asks.py` `asks_done_ruler` uses `lane_entries.is_lane_session($CLAUDE_CODE_SESSION_ID)` to choose `--by session` or `--by user`.

### 10. Test patterns

Line counts: test_herdr_worktree.py 1373, test_herdr_lane_resume.py 1417, test_lane_status.py 960, test_lane_list.py 69, test_lane_entries.py 299, test_herdr_wake_limited.py 1241, test_lanes.py 255, test_lane_env.py 129, test_lane_brief.py 42, test_herdr_lane_sweep.py 627, test_herdr_worktree_watch.py 452, test_herdr_phase_change.py 374, test_herdr_agents.py 129.
- Shared: `tests/scripts/stubs.py` (`copy_sourced_libs` :11, `copy_script_lib_modules` :16, `add_submodule` :24, `write_stub` :35, `run_through_stow_symlink` :40, `SCRIPT_LIB_DIR`, `SOURCED_LIBS`); `tests/scripts/toolkit_paths.py` (`CLAUDE_DIR`, `LIB_DIR`, `TOOLS_DIR`, sets `MISE_OFFLINE`).
- test_herdr_worktree.py: temp git repo with a linked worktree; fake registry row `{"pid": os.getpid(), "sessionId": "s1", "name": "orchestrator"}` under `CLAUDE_CONFIG_DIR/sessions`; stubs `herdr`, `herdr-api`, `herdr-dev`, `herdr-worktree-watch`, `herdr-lane-sweep` via `write_stub`; env `HERDR_LANES_CLI`, `HERDR_SESSION_PANE`, `XDG_STATE_HOME`, `CLAUDE_CONFIG_DIR`, `HOME`, `CLAUDE_CODE_SESSION_ID`; asserts `entry["reports_to"] == "orchestrator"` (:535) and `""` when the sender cannot be named (:570).
- test_herdr_lane_resume.py: stubs append to an `EVENTS` file; `STATE_DIR` holds `agents.json`, `workspaces.json` and flag files (close-fails, agents-stay, real-prune, check-verdict.json, remove-keeps, prune-fails); helpers `agent()`, `workspace()`, `LANES_LIST_FAILS`; the real `lanes.py` is called via `self.lanes(...)`.
- test_lane_status.py: stubs `herdr-api`, `df`, `du`, `hunk-review-pane` via `write_stub`; `lane_entries.add_entry` used directly with `XDG_STATE_HOME` patched.
- test_lane_list.py: `mock.patch.object(lane_list, "TOOLS_FILE", ...)` with a fake cli source.
- test_lane_entries.py: temp `XDG_STATE_HOME` via `mock.patch.dict`; helpers `add`, `write_raw`, `good_entry`.
- test_herdr_wake_limited.py (82 `def test`): `STUB_HERDR_API` bash stub reads `$STATE_DIR/panes.json` and appends to `keys`, `prompts`, `notifications` files; a `no-answer` file makes every call fail; script symlinked from the real path.

### 11. Errors, missing herdr, unreadable lane files

- `lane_entries.read_entry` stops on any input the grammar rejects (`LaneFileError`); `lanes.py` exits 2 on a bad file, lock or OS error.
- `herdr-worktree`: a failed lane add or sweep warns and the run goes on (`:300`, `:386-394`).
- `herdr-worktree-watch`: set-session failure is logged; exits 1 on any error other than `workspace_not_found`; notification skipped under tuios.
- `herdr-phase-change`: lane update failure only warns.
- `herdr-lane-resume`: `fail` exits 1; refuses on gone worktree, empty session id, live agent or open workspace.
- `herdr-lane-sweep`: exit 1 when the lane list is unreadable.
- `lane_status.py`: agent list failure exit 2 (default) or stderr note (`--git`); a bad lane file has tests (test_lane_status.py:343, 443, 931).
- `code_wait.lane_reports_to`: fail-open; `phase_start.report_to_refusal`: unreadable file passes.
- `herdr-wake-limited`: exit 0 when herdr yields no agent list; sweep fail-open.
- `install/herdr-wake-limited` (104 lines): exit 0 when herdr or herdr-api absent; macOS LaunchAgent `com.dotfiles.herdr-wake-limited` (StartInterval 120, `/bin/zsh -l -c`, log `~/Library/Logs/herdr-wake-limited.log`); Linux systemd user oneshot service plus timer (OnBootSec=2min, OnUnitActiveSec=2min); no launchd/systemd (WSL) prints an info line and exits 0; `SCRIPT=$HOME/.local/bin/herdr-wake-limited`.

### 12. Mentions in skills, agents, docs, rules

- `claude/.claude/orchestration.md:35-37`: brief gives this session's ListAgents name as the session the lane reports to; `herdr-phase-change` adds the report-to line; `herdr-lane-resume --close` drops the lane file entry.
- `claude/.claude/CLAUDE.md:11`: read this session's name from ListAgents before writing a lane brief.
- `claude/.claude/skills/_shared/lane-brief.md:3-11`: `<orchestrator>` is the session the brief reports to; questions and the final report go there with SendMessage.
- Root `CLAUDE.md:48`: herdr-worktree, herdr-lane-resume, lane-status.
- `docs/glossary.md:225,330` ("brief"; "Lane" vs "worker"); `docs/rule-anchors.md:60-66,210`.
- `docs/plans/lane-tools-1123/*`, `docs/changes/notes/2026-11-29-*`, `docs/changes/notes/2026-11-24-a-new-code-run-stops-at-once-when-its-report-to.md`, `docs/changes/notes/2026-10-29-review-loop-child-sessions-are-named-for-their-parent.md` mention lane files or names.
- `claude/.claude/skills/code/SKILL.md:47` mentions lanes; `drive`, `architect-core`, `agents/spec-leak-check.md` and `settings.json` matched a broad search (lane lines not read).

## Code References

- `claude/.claude/scripts/lib/lane_entries.py:19` — `FIELDS`; `:260` `add_entry`; `:284` `set_session`; `:297` `remove_entry`
- `claude/.claude/scripts/tools/lanes.py` — lane CLI
- `scripts/.local/bin/herdr-worktree:304` — claimant from `session_pane.py sender`; `:386` lane add
- `scripts/.local/bin/herdr-worktree-watch:106` — `set-session`
- `scripts/.local/bin/herdr-phase-change:82,121-123` — report-to suffix; brief rewrite
- `scripts/.local/bin/herdr-lane-resume:143-177` — `resume_lane`
- `claude/.claude/scripts/lib/session_registry.py:130` — `session_display_name`
- `claude/.claude/scripts/lib/script_utils.py:1256` — `last_api_error`
- `claude/.claude/scripts/lib/api_error_stop.py:64` — `resume_epoch`
- `claude/.claude/scripts/lib/herdr_agents.py:67` — `herdr_agent_transcript`
- `scripts/.local/bin/herdr-wake-limited:332-373` — `resume_stopped_pane`
- `install/herdr-wake-limited` — scheduler installer

## Patterns Found

- One writer module for lane files (`lane_entries.py`), one CLI (`lanes.py`), shell scripts reach it via `$lanes_cli` from `toolkit-tools.bash`.
- Lane scripts treat lane file write failures as warnings and continue (worktree, phase-change, watch); gates read it fail-open (`code_wait`, `phase_start`).
- Session name comes only from the registry row `name`; herdr-api supplies only the session id.
- State files under `xdg_state_home()` are written atomically; wake-limited keeps once-only state per uuid and session id.
- Tests build stub executables with `write_stub` and point scripts at them with env vars (`HERDR_LANES_CLI`, `HERDR_SESSION_PANE`, `XDG_STATE_HOME`, `CLAUDE_CONFIG_DIR`).

## Dormant scaffolding

- `reports_to` is written at `add` and has no update verb (`lane_entries.set_session` changes only `session_id` and `brief`).
- `herdr-lane-sweep` and `herdr-worktree-watch` read no `reports_to` or `brief`.
- `herdr-wake-limited` reads no lane file.
- `script_utils.ends_on_api_error` has one production caller (`loop_transcript.py:360`).
- `session_registry.holder_label`, `other_live_sessions_in`, `row_for_name` have callers in `session_pane.py`, `phase_start.py`, `dirty_writers.py`, `unread_overwrite.py`, `review_loop_held.py`, `pull_keep_index.py` (per-function callers not individually checked).

## Reuse Inventory

- `lane_entries.add_entry(name, worktree, main_checkout, branch, brief, reports_to, base_commit=None)` — `claude/.claude/scripts/lib/lane_entries.py:260` — create entry
- `lane_entries.set_session(name, session_id, brief=None)` — `:284` — update id/brief
- `lane_entries.remove_entry(name)` — `:297`
- `lane_entries.read_entry(file)` / `all_entries()` / `entry(name)` / `entry_containing(path)` / `is_lane_session(session_id)` — `:155/:197/:216/:225/:208`
- `lane_entries.validate_entry(data, file)` — `:117`
- `lane_list.read_lane_entries(timeout)` / `lanes_cli_path(timeout)` — `scripts/.local/lib/lane_list.py`
- `session_registry.live_session_rows()` — `:51`; `row_for_name(name)` — `:68`; `row_for_session_id(id)` — `:76`; `other_live_sessions_in(folder, own_session_id)` — `:84`; `holder_label(row)` — `:123`; `session_display_name(session_id)` — `:130`; `sessions_dir`, `projects_dir`, `session_transcripts`, `session_transcript`, `session_subagents_dir`, `session_and_subagent_transcripts`, `config_dir_override`
- `herdr_agents.herdr_reply(words)` :22, `listed_agents()` :43, `claude_agents()` :53, `herdr_agent_session_id(agent)` :58, `herdr_agent_transcript(agent)` :67, `agents_in(directory, agents)` :84 — `claude/.claude/scripts/lib/herdr_agents.py`
- `script_utils.transcript_tail_lines(path, tail_bytes)` :1193, `last_transcript_record(path)` :1242, `last_api_error(path, report_unreadable=False)` :1256, `ends_on_api_error(path)` :1276, `xdg_state_home()` :1764, `write_text_atomically`, `read_ledger` :942
- `api_error_stop.error_reason(record)` :28, `reset_epoch` :42, `record_epoch` :53, `resume_epoch(record, now=None)` :64, constants `LOGIN_WORDS`, `RESET_MARGIN_SECONDS`, `SERVER_ERROR_WAIT_SECONDS`, `MAX_RESUME_AGE_SECONDS`, `MAX_CONSECUTIVE_RESUMES`
- `session_pane.py sender | resolve ARG | agents-in FOLDER [KIND]` — `claude/.claude/scripts/tools/session_pane.py`
- Tests: `stubs.write_stub(path, body)` :35, `copy_sourced_libs(root)` :11, `copy_script_lib_modules(root,*names)` :16, `add_submodule` :24, `run_through_stow_symlink` :40; `toolkit_paths` constants — `tests/scripts/`
