# Design Decisions — lane-owner-record-1129

> Research: ./02-research.md
> Status: 30/30 resolved

## Queue

- [x] D1. Field grammar — from backend-architect
- [x] D2. Who supplies the id at creation — from backend-architect
- [x] D3. Reown command shape — from backend-architect
- [x] D4. Which listing prints the owner — from backend-architect
- [x] D5. `reports_to` after a reown — from backend-architect
- [x] D6. Owner liveness strictness — from backend-architect
- [x] D7. Classifier home and form — from backend-architect
- [x] D8. Crash evidence — from backend-architect
- [x] D9. Mid-turn cuts with no background work — from backend-architect
- [x] D10. Which command lists and prompts — from backend-architect
- [x] D11. Avoiding bad and double prompts — from backend-architect
- [x] D12. Once-only state — from backend-architect
- [x] D13. Which pane is the lane's — from backend-architect
- [x] D14. Shared bash helpers — from backend-architect
- [x] Q1. Name source: registry `name` against ListAgents — from backend-architect
- [x] Q2. Owner `/clear`, phase change by another session, replayed brief — from backend-architect
- [x] Q3. Backfill of old lane files — from backend-architect
- [x] G1. Corrupt once-state — design gap
- [x] G2. Exit codes — design gap
- [x] G3. Prompt text — design gap
- [x] G4. API error under a stopped notification — design gap
- [x] G5. Shared predicate and moved helpers — design deviation
- [x] R1. Pane fallback — plan review round 1
- [x] R2. Unanswered records — plan review round 1
- [x] R3. Prose question — plan review round 1
- [x] R4. Readers of typed prompts — plan review round 1
- [x] R5. Tool-use reading and torn lines — plan review round 1
- [x] R6. Re-list failure, state merge, phase shape, AC4 — plan review round 1
- [x] R7. Records below a trailing notification, answers to a prose question, unnamed old owner — design gap
- [x] R8. Own prompt and pending calls — plan review round 2

## Resolved

Every block below was ruled by the lane session dotfiles-lane-owner-record on 2026-11-29, under the orchestrating session's instruction that the lane rules on its own recommended choices inside the Done when lines. No block changes a Done when line.

### 1. Field grammar (D1)

- **Choice:** `OPTIONAL_FIELDS` gains `orchestrator`: a non-empty text holding the orchestrator's session id. It is absent when unknown.
- **Reasoning:** The existing lane files lack it and stay readable. `session_id` is text too, with no UUID form.
- **Alternatives rejected:** A required field makes every existing lane file unreadable, which breaks the listing of all lanes. An empty-string value adds a third state that readers treat as a dead owner.
- **Trade-off accepted:** An older `lane_entries.py` refuses a file that holds the field. Reader and writer land in one commit.

### 2. Who supplies the id (D2)

- **Choice:** `session_pane.py sender` prints `session_id` beside `name`, from the same source. `herdr-worktree` passes it as `lanes.py add --orchestrator <id>`. No named sender: no field.
- **Reasoning:** Name and id cannot come from two sources.
- **Alternatives rejected:** `herdr-worktree` reading the environment itself repeats the env-then-pane fallback, and the two drift into naming two sessions for one lane.
- **Trade-off accepted:** The exact-dict tests of `sender` change.

### 3. Reown command (D3)

- **Choice:** `herdr-lane-resume --reown <lane> <session>` calls a `lanes.py set-orchestrator` verb. `<session>` is a live session's exact id, or its name. One new `session_registry` function resolves it: id first, then name; no match or several name matches refuses with the live names listed and changes nothing. A same-owner reown is a no-op that says so, exit 0. A live old owner does not refuse: the command prints old and new. It makes no herdr call and sends no message.
- **Reasoning:** The Done when names this form. A shell path with no herdr call works the same under tuios and messages nobody.
- **Alternatives rejected:** Accepting a session that is not live records an owner that reads as gone at once. Taking the first of two same-named rows hands the lane to the wrong session.
- **Trade-off accepted:** A lane path or a pane id is not accepted as an argument.

### 4. Listing (D4)

- **Choice:** `lane-status --git`, which already prints every lane. An entry with `orchestrator` ends in `owner <live name> (live)`, or `orchestrator gone (<id>)` when no live row holds the id. A live row with no name prints `owner <id> (live)`. An entry without the field keeps `reports_to <name or ->`.
- **Reasoning:** It is the lane-status read the Done when names, and the only mode with one line per lane.
- **Alternatives rejected:** A new mode gives two listings that disagree on what they show. Putting liveness in `lanes.py list` mixes stored and live facts in the file reader.
- **Trade-off accepted:** The owner listing also runs git for each lane. An entry with no field makes no liveness claim.

### 5. `reports_to` after a reown (D5)

- **Choice:** Reown writes `orchestrator` and `reports_to` (the new owner's current name) in one locked write. A new owner with no name is refused: nothing can address it.
- **Reasoning:** `code_wait` and `phase_start` read `reports_to`. Left alone, they keep sending the lane to the dead session.
- **Alternatives rejected:** Leaving `reports_to` records a takeover that the gates ignore: `phase_start --new-run` stops the lane. Changing the gates to resolve the id is a wider change than the Done when lines name.
- **Trade-off accepted:** A plain rename of the owner leaves `reports_to` stale for those two gates until a reown. The listing follows the id.

### 6. Owner liveness (D6)

- **Choice:** An owner is live when `session_registry.live_session_rows` holds a row with its id.
- **Reasoning:** It is the shared owner of the fact.
- **Alternatives rejected:** A `/proc` start-time check changes a module with many callers for a failure no session reported, and macOS has no `/proc`.
- **Trade-off accepted:** A stale row whose pid was reused reads as live.

### 7. Classifier home (D7)

- **Choice:** A new `claude/.claude/scripts/lib/cut_off_turn.py`, shaped like `api_error_stop.py`. It takes a transcript path and returns a named constant (cut off, finished, API error, interrupted, question pending, not judged) with the last conversation record's uuid. It imports the tail reader, `last_api_error`, the interrupt prefix and the synthetic model name from their owners.
- **Reasoning:** `script_utils.py` is over the size limit, and `loop_transcript.py` reads whole transcripts and raises on a torn line.
- **Alternatives rejected:** A second tail walker drifts from the first and the two senders then both prompt one session.
- **Trade-off accepted:** One more module.

### 8. Crash evidence (D8)

- **Choice:** Record shapes only. No process start time.
- **Reasoning:** The shapes are measured on a real crash, and the start-time check has no measured need.
- **Alternatives rejected:** A start-time gate misses a cut-off lane whose registry row is absent.
- **Trade-off accepted:** A finished lane whose background task someone stopped by hand gets one needless prompt.

### 9. Mid-turn cuts (D9)

- **Choice:** Read the tail backward past unanswered `stopped` task-notifications and past synthetic assistant records that are not API errors. Then decide on the record below:
  - tool_result, or assistant `tool_use`: cut off, when the pending tool is found in the tail and is neither `AskUserQuestion` nor `ExitPlanMode`. One of those two: question pending. The pending tool not in the tail: not judged.
  - assistant `end_turn` with at least one stopped notification passed: cut off.
  - assistant `end_turn` with none passed: finished.
  - interrupt record: interrupted.
  - API-error record: API error.
  - anything else (an unanswered human or peer prompt, another notification status, an unknown shape, a torn or missing transcript): not judged.
- **Reasoning:** The Done when asks for a lane cut off mid-run. A trailing tool_result or tool_use on an idle agent is that case, and the crash showed it: the mid-turn session ended on a tool_result.
- **Alternatives rejected:** Only the two full shapes: a lane killed mid-turn with no background work sits idle unprompted, which is the item's complaint.
- **Trade-off accepted:** An unanswered typed prompt at the crash is listed, not prompted.

### 10. Command (D10)

- **Choice:** A new script `scripts/.local/bin/herdr-lane-continue` (Python, like `herdr-wake-limited`). One run prints every judged lane first, then prompts each cut-off lane once. No flags. It covers lane-file entries only.
- **Reasoning:** The Done when asks for one command that lists and prompts. `lane_status.py` is a read-only reporter that machines poll, and `herdr-lane-resume` acts on one named lane.
- **Alternatives rejected:** The `herdr-wake-limited` timer prompts within two minutes of a restart, before anyone sees a list.
- **Trade-off accepted:** A new file in `~/.local/bin` needs one `install/stow` run per machine.

### 11. Safe prompts (D11)

- **Choice:** Prompt only when herdr reports idle or done, the classifier says cut off, and the visible screen shows no login line, no reset prompt and no typed text. The screen helpers and their constants move unchanged from `herdr-wake-limited` to `claude/.claude/scripts/lib/claude_pane_screen.py`, imported by both. Status and class are read again right before each send. Under tuios the command prompts nothing and says so. The prompt says it is automatic, asks the session to go on when work remains, and says that it answers no question and approves nothing.
- **Reasoning:** Prompting a session that waits for the user's answer is the worst case, and transcript readers take this text as typed input.
- **Alternatives rejected:** Copying the helpers gives two screens checks that drift, and text lands in a half-typed input.
- **Trade-off accepted:** A lane with draft text in its input is listed and skipped.

### 12. Once-only state (D12)

- **Choice:** `xdg_state_home()/herdr-lane-continue.prompted`, `{session id: record uuid}`, saved atomically after each successful send, with the whole run under `lib/file_lock.py`. A failed send records nothing. A later crash has a new uuid and gets one prompt.
- **Reasoning:** The state closes the gap between the send and the transcript append.
- **Alternatives rejected:** Sharing `herdr-wake-limited.resumed`: its timer prunes every session whose last record is no API error, so the lane is prompted again.
- **Trade-off accepted:** One more state file.

### 13. Which pane (D13)

- **Choice:** The agent whose session id equals the lane's `session_id`. None: the single Claude agent inside the worktree. Several: not judged.
- **Reasoning:** A second session in the worktree is never prompted by mistake.
- **Alternatives rejected:** The first agent in the folder prompts a bystander session.
- **Trade-off accepted:** A lane with two panes and no id match is listed only.

### 14. Shared bash helpers (D14)

- **Choice:** Only `herdr-worktree` and `herdr-lane-resume` change. `herdr-worktree-watch`, `herdr-lane-sweep`, `herdr-worktree-prune`, `lane_list.py`, `lane-env.zsh` and `branch-claim.bash` stay.
- **Reasoning:** None of them reads or writes the owner.
- **Alternatives rejected:** A bash helper for the owner is a second reader of the lane file that drifts from `lane_entries.py`.
- **Trade-off accepted:** Branch claims stay keyed by name.

### 15. Name source (Q1)

- **Choice:** Registry `name` is the live name.
- **Reasoning:** Compared on 2026-11-29: all 19 live registry rows, 5 of them auto-named, carry the exact name ListAgents shows.
- **Alternatives rejected:** Calling ListAgents from a script is impossible.
- **Trade-off accepted:** The `phase_start.derived_name_match` comment says otherwise and stays as it is.

### 16. Owner clear, phase change, replayed brief (Q2)

- **Choice:** No tracking. After `/clear` the owner's id changes and the listing says the orchestrator is gone until a reown. `herdr-phase-change` and a replayed brief keep their current text.
- **Reasoning:** The Done when lines name an explicit takeover only.
- **Alternatives rejected:** Rewriting the owner from a phase prompt hands the lane over with no takeover command.
- **Trade-off accepted:** Someone runs `--reown` after an owner clears.

### 17. Backfill (Q3)

- **Choice:** None. Old entries get an owner through `--reown`.
- **Reasoning:** Some stored names were reused by other sessions.
- **Alternatives rejected:** Guessing the id from the name shows a wrong owner as live.
- **Trade-off accepted:** Old lanes print `reports_to` until a reown.

### 18. Corrupt once-state (G1)

- **Choice:** Stop before any send, exit 2, and name the file.
- **Reasoning:** An empty reading prompts every cut-off lane again.
- **Alternatives rejected:** Reading it as empty sends second prompts.
- **Trade-off accepted:** Someone removes the bad file by hand.

### 19. Exit codes (G2)

- **Choice:** 0 done, 1 when a send failed, 2 when the command could not run.
- **Reasoning:** The lane scripts use the same three.
- **Alternatives rejected:** Exit 0 on a failed send hides a lane that still sits idle.
- **Trade-off accepted:** None.

### 20. Prompt text (G3)

- **Choice:** The `PROMPT` constant in the spec's Phase 3.
- **Reasoning:** It marks itself automatic, answers no question, approves nothing and holds no git word.
- **Alternatives rejected:** A bare "continue" reads as the user's answer to an open question.
- **Trade-off accepted:** A longer prompt.

### 21. API error under a stopped notification (G4)

- **Choice:** Listed as an API error, prompted by neither tool.
- **Reasoning:** Decision 9 and the one-sender constraint force it.
- **Alternatives rejected:** Prompting it starts a second sender on API errors.
- **Trade-off accepted:** Such a lane waits for a person, and the list shows it.

### 22. Shared predicate and moved helpers (G5)

- **Choice:** `script_utils.is_api_error_record` is extracted from `last_api_error` and used by both. `is_waiting` and `herdr_api` move from `herdr-wake-limited` to `herdr_agents.py`.
- **Reasoning:** The classifier tests a record under the last one, which `last_api_error` cannot answer, and copies drift.
- **Alternatives rejected:** A second API-error test lets two senders prompt one session.
- **Trade-off accepted:** `script_utils.py` gains one small function; its body is moved.

### 23. Pane fallback (R1)

- **Choice:** The single-agent fallback applies only when the lane's recorded `session_id` is empty. A recorded id with no matching agent: `not judged (its session is not running)`. Changes decision 13.
- **Reasoning:** On 2026-11-29 12 of 12 open lanes with a running agent matched by id, so the fallback has no other use, and it lets a bystander be prompted.
- **Alternatives rejected:** The wider fallback.
- **Trade-off accepted:** A lane whose owner cleared its session and whose id was not rewritten is listed only.

### 24. Unanswered records (R2)

- **Choice:** On an idle lane a trailing user record that the model has not answered is cut off: a typed prompt, a peer message, a meta record, or a task-notification of any status. Not judged: a compaction summary, and text that starts with a command, local-command or shell-echo tag. An assistant record with `stop_reason` null or `tool_use` is cut off; any other stop reason that is not `end_turn` is not judged. Changes decision 9.
- **Reasoning:** AC3 says each lane cut off mid-run. A 21-day labels-only count of the last conversation record of every main transcript found no finished kind among these shapes: 10,223 of about 10,540 end on `end_turn`, 18 on a meta record, 2 on a task-notification, 1 on a typed prompt.
- **Alternatives rejected:** Leaving them not judged narrows the Done when line.
- **Trade-off accepted:** None measured.

### 25. Prose question (R3)

- **Choice:** Before any cut-off verdict: an unanswered question tool in the tail since the last `end_turn` is question pending, and an `end_turn` text whose last non-blank line holds a `?` is question pending.
- **Reasoning:** The brief forbids prompting a session that waits on a question.
- **Alternatives rejected:** Importing the gate's `PERMISSION_QUESTION` reads permission wording only, from a gate.
- **Trade-off accepted:** A cut-off lane whose last line holds a `?` is listed and skipped.

### 26. Readers of typed prompts (R4)

- **Choice:** The prompt has the same standing as `herdr-wake-limited`'s `RESUME_PROMPT`, which is sent the same way today. A test pins that it holds no git word and no yes word, and that it says it approves nothing. `human_turn_lookup` accepting any human-origin turn is reported to the orchestrating session, not changed here.
- **Reasoning:** The relay reader takes every herdr-sent prompt today; the fix belongs to that reader.
- **Alternatives rejected:** A marker the readers skip changes gates outside the three items.
- **Trade-off accepted:** The existing exposure is one sender larger.

### 27. Tool-use reading and torn lines (R5)

- **Choice:** The pending tools are: for a trailing tool_result, the calls it answers plus every unanswered call in the tail; for a trailing assistant record, every unanswered call in the tail. A torn line after the decided record: not judged. A torn line before it is ignored.
- **Reasoning:** A hard kill leaves a torn line, which is the case the command is for.
- **Alternatives rejected:** A torn line anywhere hides the lane.
- **Trade-off accepted:** None.

### 28. Re-list failure, state merge, phase shape, AC4 (R6)

- **Choice:** A failed re-list, a missing pane id or a failed send gives `not prompted (<why>)`, the run goes on, and the exit is 1. The state write merges one key. The state is read after the list prints and before the first send; a corrupt one exits 2 there; tuios never reads it. Phase 1 stays one phase: reader and writer of the field land together. AC4 and the one `install/stow` run belong to the user after the merge and are named in Phase 4. A reown where only the name changed prints the old recorded name as `<old>`.
- **Reasoning:** The list is of use even when the send step cannot run.
- **Alternatives rejected:** Stopping the run on one lane's failure leaves the other lanes idle.
- **Trade-off accepted:** None.

### 29. Trailing notification over another record; answers; unnamed old owner (R7)

- **Choice:** The record below a trailing notification or meta record decides. A typed prompt or a peer message answers a prose question; a notification or a meta record leaves it open. A live old owner with no name prints as its id.
- **Reasoning:** Decisions 9, 21 and 25 and the no-prompt rule hold over decision 24. A lane's orchestrator answers it by message.
- **Alternatives rejected:** A notification over an open question prompts a waiting session.
- **Trade-off accepted:** A lane that asked the user and got an unrelated peer message is prompted.

### 30. Own prompt and pending calls (R8)

- **Choice:** While the last record is the command's own prompt, the lane is not judged. A notification, synthetic reply or any later record above it makes it a later cut, which gets one more prompt. `pending_calls` returns the names and an `unmatched` flag over the whole run of results; names are checked first. Its failed round-2 state was two gaps; both are closed here, with no third review round.
- **Reasoning:** Decision 24 reads an unanswered prompt as cut off, and the command's own prompt has a new uuid, so a second run prompted the lane again.
- **Alternatives rejected:** Saving the prompt's uuid: the transcript holds it only after the send.
- **Trade-off accepted:** A lane that stops silently on the prompt itself is listed only.

## Direction & Constraints

- Pre-check on f5f5bd98f (lane session, 2026-11-29): none of the three items passes. No lane entry holds an `orchestrator` field, `herdr-lane-resume` has no `--reown`, `lane-status` prints the stored `reports_to` name, and `herdr-wake-limited` resumes API-error and limit stops only. Nothing is skipped as already built.
- One record for items 1 and 2: the lane entry stores the orchestrator's session id, and every read resolves its live name at read time. This direction came from the orchestrating session's brief.
- `reports_to` keeps its meaning and its readers (`code_wait.lane_reports_to`, `phase_start.report_to_refusal`).
- Never edit a CLAUDE.md, `settings.json` or `orchestration.md`. A proposed line goes in the report. No skill or agent prompt text changes.
- The repo is public: no session transcript text in tests or docs. Fixtures hold record shapes with made-up text.
- Tests never touch the real herdr server, the real lane files or the real origin.
- Item 3 order: list first, then one prompt per cut-off lane. Never prompt a session that waits on a permission answer or a question.
- API-error endings stay with `herdr-wake-limited`, so no lane is prompted twice.
- No full suite on this machine, by the user's ruling of 2026-11-28: only touched test files, and every phase's Automated Verification names its test files. The GitHub script-tests run covers the rest.
- Each phase adds its change file under `docs/changes` and commits.

### Damage-path rulings (lane session dotfiles-lane-owner-record, 2026-11-29)

Each question of the criteria draft stands as its decision block rules it, by the same standing instruction. No ruling changes a Done when line.

- Reown to a dead, unnamed or ambiguous session: refused, lane file unchanged (3, 5). A lane file with no owner field: keeps `reports_to`, no backfill (4, 17).
- API error, interrupt, pending question: listed, not prompted (9, 11, 21). Login line, reset prompt, draft text: listed, not prompted (11). Not judged: listed with its reason, not prompted (9, 13).
- One prompt per cut-off; a later crash gets one more (12). Unreadable state: exit 2 before any prompt (18). Owner's `/clear`: orchestrator gone until a reown (16). tuios: list only (11).
- "Live in ListAgents" is read from the session registry, the rows ListAgents prints: on 2026-11-29 all 19 live registry rows matched ListAgents by name (15). `orchestrator gone (<id>)` in `lane-status --git` is the ticket's lane-status read (4).

### Transcript shapes at a real crash (labels-only scan, 2026-11-29)

`claude --resume` keeps the session id, so one transcript holds both sides of the crash.

1. Main turn ended (`end_turn`) while background work ran. On resume Claude Code appends one or more user records with `origin.kind: task-notification` and string content that starts `<task-notification` and holds `<status>stopped`. No assistant record follows. Cut off: 4 sessions.
2. Crashed mid-turn (last conversation record a user `tool_result`). On resume Claude Code appends a user `tool_result`, an assistant record with model `<synthetic>` and stop_reason `stop_sequence`, then a user `stopped` task-notification. Cut off: 1 session.
3. Finished: the last conversation record is an assistant `end_turn` text, then only non-conversation records (system, cost-state, last-prompt). 8 lanes.

Known record marks: a peer message is a user record with isMeta and origin.kind `peer`; a typed prompt has origin.kind `human`; a user interrupt starts `[Request interrupted`. A model answer after the notification means the session went on.
