---
date: 2026-11-29
git_commit: 028c0b7399c766024db8d202831be9b61c80dfd9
branch: fix/unread-overwrite-fork
topic: unread-overwrite check, Write gate, code-fork write scope, run-folder files
tags: [unread-overwrite, fork_write_scope, code-fork, transcripts, run-folder]
status: complete
---

# Research: unread-overwrite check, Write gate, code-fork write scope

Paths below are under `claude/.claude/scripts/` unless they start with `tests/` or `claude/.claude/`.

## Findings

### 1. How unread_overwrite decides "not read since last changed"

Entry point `unread_overwrite_reason(file_path, hook)` (`lib/unread_overwrite.py:193`):
1. Returns None when `file_path` is empty or `hook` has no `transcript_path` (:198-199).
2. `os.stat(file_path)`; OSError (missing) -> None (:200-203). Not a regular file or size 0 -> None (:204-205).
3. `transcript = writing_transcript(hook)` (:206).
4. `seen = last_result_stamp(transcript, file_path, {"read", "write"})` (:208).
5. If `seen` is not None and `milliseconds_of_stamp(seen) >= milliseconds_of_mtime(file_stat.st_mtime)` -> None, allowed (:209-210).
6. Otherwise `writer_description(file_path, st_mtime, transcript)` builds the writer text and returns `DENY_TEXT.format(...)` (:211-212).

Last read / last write of the own session: `last_result_stamp(transcript, file_path, kinds)` (:100). It builds the byte needle `b'"filePath":' + json.dumps(file_path, ensure_ascii=False)` (:103), mmaps the transcript, and searches backward with `rfind` (:107-113). For each hit it extracts the line (`line_around`, :91), `json.loads` it (non-JSON or non-dict lines are skipped, :114-119), and calls `result_stamp`. The first (latest) line that yields a stamp is returned; kinds "read" and "write" are not distinguished by the caller of step 4, so the latest of either decides. An empty transcript returns None (:105-106).

Last write by another session (naming only): `last_writer(file_path, mtime, own_transcript)` (:173) iterates `candidate_transcripts(mtime)` (:157, live sessions and their subagents whose transcript mtime >= file mtime, newest first), skips the own transcript (resolved path compare, :179), calls `last_result_stamp(candidate, file_path, {"write"})`, and names the first whose stamp in ms >= file mtime in ms (:187-189). Else returns `NO_SESSION_WRITER` (:190).

### 2. Transcript location and record shapes

Location (`writing_transcript`, `lib/unread_overwrite.py:125`): no `agent_id` in the hook -> `hook["transcript_path"]`; with `agent_id` -> `script_utils.agent_transcript_path(hook)` (`lib/script_utils.py:1349`): `hook["agent_transcript_path"]` if present, else `subagent_transcript_path(hook["transcript_path"], hook["agent_id"])` (:1160) = `<session transcript minus .jsonl>/subagents/agent-<id>.jsonl`. Name builders: `SUBAGENT_NAME_PREFIX = "agent-"` (:1166), `subagent_transcript_name` (:1170).

Other-session lookup: `live_session_transcripts()` (`lib/unread_overwrite.py:133`) uses `session_registry.live_session_rows()` (`lib/session_registry.py:51`), `session_transcripts(session_id)` (:39, `projects_dir()/*/<id>.jsonl`), `session_subagents_dir` (:44), `holder_label` (:123).

Record shapes recognised, all in `result_stamp` (`lib/unread_overwrite.py:52-78`):
- `type == "attachment"` with `attachment.type == "file"` and `attachment.content.file.filePath == path` -> read (`is_file_attachment_of`, :30).
- `type == "user"` with dict `toolUseResult`: `toolUseResult.file.filePath == path` -> read (:66-67); `toolUseResult.filePath == path` (Write and Edit results) or `toolUseResult.bashEditDiff.files[].filePath == path` (`is_bash_edit_of`, :41) -> write (:68).
- Any other line type -> None (:69-70). Tool_use records (the assistant side) are not read; only results. The shapes are defined only in this file (docstring :1-7, :53-57). Test builders for the shapes: `tests/scripts/test_unread_overwrite.py:27` (`result_line`), :125 (`attachment_line`), :194 (`bash_edit_line`).

### 3. Timestamp to epoch, and comparison with mtime

- `lib/transcript_time.py:9` `epoch_of_timestamp(timestamp)`: `iso_time.parse_iso_timestamp`, naive result set to UTC, returns `moment.timestamp()`. Raises ValueError otherwise.
- In `result_stamp` (:73-78): `line_object.get("timestamp")` through `epoch_of_timestamp`; `ValueError` or `AttributeError` -> `TranscriptStampError` naming transcript, path and the bad value, only for lines that matched the path and kind.
- Comparison in whole milliseconds: `milliseconds_of_mtime(mtime) = math.floor(mtime*1000)` (:81); `milliseconds_of_stamp(stamp) = round(stamp*1000)` (:86). Seen when stamp_ms >= mtime_ms (:209; :187 for the writer lookup, `<` skips).

### 4. How the Write gate loads and calls the check; order

Gate: `gates/fork_write_scope.py`, registered as a `Write` PreToolUse hook in `claude/.claude/settings.json:462-467` (`sh ~/.claude/scripts/tools/hook-python ~/.claude/scripts/gates/fork_write_scope.py`); a separate `Write|Edit|MultiEdit` hook, `settled_lessons_hook.py`, sits just before it (:452-459).

`main()` (:181-203) order:
1. `CLAUDE_SKIP_HOOKS` env -> return 0.
2. Read stdin JSON; non-dict -> 0.
3. `unread_overwrite_denied(payload)` (:158; called at :188) -> if True return 0 (deny already emitted). It imports `unread_overwrite` lazily (:168), calls `unread_overwrite_reason(file_path, payload)`; on a reason imports `hook_input` and `hook_input.emit_decision("deny", reason)` (:173). Any exception: stderr line naming gate, returns False (fail-open, :183-186). Non-dict `tool_input` or non-str `file_path` -> False.
4. `payload.get("agent_type") != FORK_AGENT_TYPE` -> return 0.
5. Code-fork path: `write_deny_reason(payload, hook_input)` (:141, called :195). In-run-folder path (`in_run_folder`, :71 = ancestor `code-phase` whose parent holds a `HEAD` file): `resume_review_reason` (stop.md only, :109) then `pending_launch_reason` (review-stop.md only, :84). Else `review_fix_route_reason` (path under `<git dir>/review-fix/`, :129) else `DENY_TEXT`. Crash -> exit 2 (:196-201).
Outer: `import_guard.guard(GATE_NAME, __name__, tool="Write")` at import (:37) fail-closed; stdin read crash in `__main__` exits 0 (:206-214). Docstring :2-29 states the fail-open/closed split.
So for a code-fork Write in a run folder: unread-overwrite first, then resume-review (stop.md), then pending-launch (review-stop.md). `stop_file_names` and `review_fix_names` load inside these (`load_stop_and_state_owners`, :93).

### 5. Code-fork identification; fork vs main transcript

- Payload `agent_type` equals `FORK_AGENT_TYPE = "code-fork"` (`lib/agent_names.py:6`; compared at `gates/fork_write_scope.py:190`). Fixture event: `tests/scripts/fixtures/hook_event_code_fork_write_stop.json` has `tool_name`, `tool_input`, `agent_type` only (no `transcript_path`, no `agent_id`).
- Fork seat vs its children: `gates/wait_loop_gate.py:267` `is_fork_seat = agent_type == FORK_AGENT_TYPE and not payload.get("agent_id")`; a payload with `agent_id` is a subagent (e.g. a coder the fork dispatched).
- Agent definition `claude/.claude/agents/code-fork.md`: `disallowedTools: Edit, NotebookEdit`. Skills `/review` and `/fix` set `context: fork`, `agent: code-fork`, `allowed-tools: [Agent, Bash, Read]` (`claude/.claude/skills/review/SKILL.md:5-8`, `fix/SKILL.md` same).
- Fork transcript: `lib/fork_review.py:190` `transcript_path_of(hook)` uses `agent_transcript_path` from the event, or `transcript_path` plus `agent_id`; `agent_type` falls back to `loop_transcript.agent_meta(transcript).get("agentType")` (:208), reading the `.meta.json` beside the transcript (`lib/loop_transcript.py:409`). `code/fork_children.py:75-76` `is_code_fork(transcript)` reads that meta; `fork_children.py:60` `children_named_by_meta` finds sibling transcripts whose meta has `parentAgentId == fork_id` (children sit in the same folder as the fork's transcript). In `unread_overwrite`, a hook with `agent_id` reads the subagent file; without it reads `transcript_path` directly (no code distinguishes a fork from the main session there). `tests/scripts/test_unread_overwrite.py:161-192` run payloads with `agent_type: code-fork`, `transcript_path`, and no `agent_id`.

### 6. Fork-write-scope: what a code fork may write

- Allowed: any Write whose resolved path has an ancestor named `code-phase` whose parent contains a `HEAD` file (`git_dir_folder`, :59; `in_run_folder`, :71). Path is `expanduser().resolve()`d so `..` climbing is denied (test `test_path_climbing_out_of_the_run_folder_is_denied`). A `code-phase` outside a git dir is denied (`tests/scripts/test_fork_write_scope.py` test_code_phase_folder_outside_a_git_dir_is_denied).
- Within the run folder, only two denials: `stop.md` on a /code resume whose source changed and no review loop started (`code/resume_review_gate.py`, via `resume_review_reason` :103); `review-stop.md` while fix state `asks_launch_pending` holds (`pending_launch_reason` :84; key `review_fix_names.PENDING_LAUNCH_KEY`). Names come from `lib/stop_file_names.py` (`STOP_FILE`, `REVIEW_STOP_FILE`).
- Outside: `DENY_TEXT` (:41-43). Under `<git dir>/review-fix/`: `REVIEW_FIX_ROUTE_TEXT` (:44-47) names `<git dir>/code-phase/fix-findings.md` and `--also-fix`.
- `fix-findings.md` (`lib/review_fix_names.py:22` `RUN_FOLDER_FINDINGS_NAME`) is a run-folder file, so no filename-specific rule applies to it; the scope gate does not list file names, only the folder. Skill text lists the fork's writes as `review-handoff.txt`, `fix-findings.md`, `review-stop.md` (`claude/.claude/skills/_shared/review-fork-run.md:5`), and `fix/SKILL.md:18` writes `<run folder>/fix-findings.md`.

### 7. Deny messages and exempt paths

- `DENY_TEXT` in `lib/unread_overwrite.py:18`: `"[unread-overwrite] {file_path} exists and this session has not read it since it last changed ({writer}). Read it first, then Edit it or Write the merged text, so the other writer's content is kept."`
- `{writer}` from `writer_description` (:215): `"last written by <name>"`; `NO_SESSION_WRITER` text (:22-24) when none found; `"writer could not be looked up (<ExcType>: <msg>)"` when the lookup raises (the deny is kept, :218-221). Names: session -> ListAgents name else session id else `pid N` else `unknown session` (`holder_label`); subagent -> `subagent <id> of <session name>` (:153).
- Emitted via `hook_input.emit_decision("deny", reason)` (`gates/fork_write_scope.py:173`).
- Exempt/special: missing file, non-regular file, zero-size file, empty `file_path`, hook with no `transcript_path` (:198-205). No path-name exemption exists (run-folder files are not exempt: test `test_a_code_fork_write_to_an_existing_run_folder_file_it_read_is_allowed` requires a read). Own transcript skipped in the writer lookup (:179). Path match is byte-exact on the `filePath` string; a symlink or relative spelling does not count (tests :253, :274). Crash/unreadable transcript -> fail-open with stderr line (gate :174-177); `TranscriptStampError` (ValueError subclass, :26) also falls under this catch.

### 8. Tests, fixtures, helpers

- `tests/scripts/test_unread_overwrite.py` (436 lines): `HOOK` from env `FORK_WRITE_SCOPE` else `toolkit_paths.GATES_DIR / "fork_write_scope.py"` (:18); `FILE_MTIME = 1_800_000_000` (:19); `stamp(offset_seconds)` (:22); `result_line(file_path, offset_seconds, kind)` kinds read/write/edit (:27); class `UnreadOverwriteTest` with `setUp` temp root, `config/projects/proj`, `shared_log` file with utime (:41); methods `transcript(session_id, lines, modified, live)` (:52), `name_session` (:62, writes `config/sessions/<id>.json` with `os.getpid()`), `run_raw(payload)` (:69, subprocess with `CLAUDE_CONFIG_DIR`, `CLAUDE_SKIP_HOOKS` removed), `run_hook(file_path, transcript, agent_id)` (:75), `attachment_line` (:125), `run_code_fork` (:161), `bash_edit_line` (:194), `subagent_transcript(session, agent_id, lines)` (:306). It imports `unread_overwrite` directly too (:16). About 50 tests, :86-425.
- `tests/scripts/test_fork_write_scope.py` (382 lines): `run_hook(file_path, agent_type="code-fork")` (:18), `decision(result)` (:28), `git(repo, *args)` (:202); classes `ForkWriteScopeTest` (:34), `PendingLaunchTest` (:96), `CrashInScopeCheckTest` (:170), `ResumeReviewTest` (:207), `ForkHasWriteTest` (:366); constants `SETTINGS`, `FORK_AGENT` (agents/code-fork.md), `STOP_EVENT` fixture (:199).
- `tests/scripts/fixtures/hook_event_code_fork_write_stop.json` (the Write event, `{RUN_FOLDER}` placeholder). Transcript fixtures `tests/scripts/fixtures/interrupt_*_transcript.jsonl` and `hook_event_session_start_{main,agent}.json` exist; unread-overwrite tests build transcripts inline. `tests/scripts/toolkit_paths.py` supplies `GATES_DIR`, `CLAUDE_DIR` (also referenced by `tests/changed_scope.py`). Other files mentioning the gate or lib: `tests/scripts/test_import_guard.py`, `test_review_launch.py`, `test_code_wait.py`, `test_phase_asks.py`.

### 9. Review loop's resume fork: files and tools

- The fork is `agent: code-fork` (`/review`, `/fix` skills), tools `Agent, Bash, Read` (skill `allowed-tools`) with `Edit, NotebookEdit` disallowed by `agents/code-fork.md`; it writes with the Write tool, subject to `fork_write_scope`.
- Run folder: `git rev-parse --path-format=absolute --git-path code-phase` (`_shared/review-fork-run.md:5`). Fork writes only `review-handoff.txt`, `fix-findings.md`, `review-stop.md`. A resume is a task text starting `resume` (`_shared/review-fork-run.md` "Resume"; `review/SKILL.md:16`, `fix/SKILL.md:18` skip starting the loop). Final text goes to `<run folder>/review-stop.md` (`review-fork-run.md` "Ending the run hands back").
- Rewrites at launch (`review/review_launch.py`): `move_aside(run_folder, REVIEW_STOP_FILE, PREVIOUS_REVIEW_STOP_FILE, "review_launch")` renames the stale `review-stop.md` to `review-stop.prev.md` (:720-722; names in `lib/stop_file_names.py`); `remove_stale_run_folder_findings(repo)` deletes `fix-findings.md` (:531-541); `consume_run_folder_inputs` unlinks the `--fix`, `--also-fix`, `--handoff` files that sit in the run folder (:544-559); `record_resume_loop` writes `loop-dir` when the folder has a resume record (:563, :785). `review_fix_asks.py:80` text says an older `fix-findings.md` was removed; :956 prints that only on the first print. Consequence visible in code: each launch removes `fix-findings.md` and moves `review-stop.md`, so the fork's next Write of these names is a new-file Write (target missing -> unread-overwrite returns None) unless the fork writes between launches.
- Write is gated by the fork gate; in `fork_write_scope.py`, `review-stop.md` is blocked while `asks_launch_pending` is set.

## Code References

- `lib/unread_overwrite.py:18-24` — DENY_TEXT, NO_SESSION_WRITER
- `lib/unread_overwrite.py:52` — result_stamp (record shapes)
- `lib/unread_overwrite.py:100` — last_result_stamp (backward mmap scan)
- `lib/unread_overwrite.py:125` — writing_transcript
- `lib/unread_overwrite.py:133-190` — live transcripts, candidates, last_writer
- `lib/unread_overwrite.py:193` — unread_overwrite_reason (entry)
- `lib/unread_overwrite.py:215` — writer_description
- `lib/transcript_time.py:9` — epoch_of_timestamp
- `lib/session_registry.py:39,44,51,123` — session_transcripts, session_subagents_dir, live_session_rows, holder_label
- `lib/script_utils.py:1160,1170,1349` — subagent_transcript_path, subagent_transcript_name, agent_transcript_path
- `gates/fork_write_scope.py:158,181` — unread_overwrite_denied, main
- `gates/fork_write_scope.py:59-157` — run-folder test and code-fork deny functions
- `claude/.claude/settings.json:462` — Write hook registration
- `lib/agent_names.py:6,8` — FORK_AGENT_TYPE, REVIEW_LOOP_AGENT_TYPE
- `lib/review_fix_names.py:22` — RUN_FOLDER_FINDINGS_NAME
- `lib/stop_file_names.py` — stop file names
- `review/review_launch.py:531,544,720,563` — run-folder file handling
- `claude/.claude/skills/_shared/review-fork-run.md:5` — fork's three writable files

## Patterns Found

- Lazy imports in the Write gate; only code-fork calls and unread-overwrite denials load `hook_input` (docstring :24-26).
- Fail-open for unread-overwrite, fail-closed (exit 2) for code-fork judgement and import crash.
- Transcript search is byte-needle `rfind` then JSON parse of the line, newest first.
- Millisecond-precision comparison with floor for mtime and round for stamp.
- Tests run the hook as a subprocess with `CLAUDE_CONFIG_DIR` pointing at a temp config holding `projects/` and `sessions/`.

## Dormant scaffolding

- No fields written-but-unread or unused exports found in `lib/unread_overwrite.py`: `is_file_attachment_of`, `is_bash_edit_of`, `milliseconds_of_*`, `line_around`, `live_session_transcripts`, `candidate_transcripts` are all called inside the file. `TranscriptStampError` is raised at :77 and only caught by the gate's blanket `except Exception` (`gates/fork_write_scope.py:174`).
- `session_registry.row_for_name`, `row_for_session_id`, `other_live_sessions_in`, `session_display_name` are not used by `unread_overwrite.py`.

## Reuse Inventory

- `unread_overwrite_reason(file_path, hook) -> str|None` — `lib/unread_overwrite.py:193` — deny text or None.
- `last_result_stamp(transcript, file_path, kinds) -> float|None` — :100 — latest read/write result epoch.
- `result_stamp(line_object, file_path, kinds, transcript) -> float|None` — :52 — one-line shape match.
- `is_file_attachment_of(attachment, file_path) -> bool` — :30; `is_bash_edit_of(tool_result, file_path) -> bool` — :41.
- `milliseconds_of_mtime(mtime) -> int`, `milliseconds_of_stamp(stamp) -> int` — :81, :86.
- `line_around(mapped, hit) -> bytes` — :91.
- `writing_transcript(hook) -> str` — :125.
- `live_session_transcripts() -> [(Path, name)]`, `candidate_transcripts(mtime)`, `last_writer(file_path, mtime, own_transcript) -> str`, `writer_description(...) -> str` — :133, :157, :173, :215.
- `transcript_time.epoch_of_timestamp(ts) -> float` — `lib/transcript_time.py:9`.
- `script_utils.agent_transcript_path(hook)`, `subagent_transcript_path(session_transcript, agent_id)`, `subagent_transcript_name(agent_id)`, `subagent_meta_name`, `subagent_id_from_meta_name`, `sibling_transcript_path(agent_transcript, agent_id)` — `lib/script_utils.py:1349, 1160, 1170, 1175, 1180, 1185`.
- `session_registry.sessions_dir()`, `projects_dir()`, `session_transcripts(id)`, `session_transcript(id)`, `session_and_subagent_transcripts(id)`, `live_session_rows()`, `row_for_name`, `row_for_session_id`, `other_live_sessions_in(folder, own_id)`, `holder_label(row)`, `session_display_name(id)`, `session_subagents_dir(id)`, `config_dir_override()` — `lib/session_registry.py:15-136`.
- `loop_transcript.agent_meta(transcript_path, report_torn=False)`, `subagent_entries(folder)` — `lib/loop_transcript.py:409, 416`.
- `fork_write_scope.git_dir_folder(file_path, folder_name)`, `in_run_folder(file_path)` — `gates/fork_write_scope.py:59, 71`.
- `hook_input.tool_input_of(payload)`, `edited_file_path(tool_input)`, `emit_decision` — `lib/hook_input.py:146, 152` (emit_decision re-exported from gate_refusal at :15).
- Test helpers: `stamp`, `result_line`, `UnreadOverwriteTest.transcript/name_session/run_raw/run_hook/subagent_transcript/bash_edit_line/attachment_line` — `tests/scripts/test_unread_overwrite.py:22-306`; `run_hook`, `decision`, `git` — `tests/scripts/test_fork_write_scope.py:18, 28, 202`.
