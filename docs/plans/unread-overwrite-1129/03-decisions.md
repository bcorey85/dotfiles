# Design Decisions — unread-overwrite-1129

> Research: ./02-research.md
> Status: 14/14 resolved

## Queue

- [x] D1. When the reader of the new shape applies — from backend-architect
- [x] D2. How the result line is found — from backend-architect
- [x] D3. Combining the two shapes in one transcript — from backend-architect
- [x] D4. Whether the last-writer lookup reads the new shape (with Q1) — from backend-architect
- [x] D5. A new-shape result with no readable timestamp — from backend-architect
- [x] D6. Block helpers and import cost — from backend-architect
- [x] D7. Placement of the mmap line search — from backend-architect
- [x] D8. The input alias `path` — from backend-architect
- [x] D9. Read results that are not the full current text — from backend-architect
- [x] Q1. Whether "every other case stays as it is" covers the writer's name in a deny — from backend-architect
- [x] Q2. Whether an Owners line for a new module is in reach — from backend-architect
- [x] G1. Whether the pairing reader also calls `makes_own_calls` — design gap from backend-architect
- [x] C1. One parse of a transcript line — from the close pass
- [x] C2. The `row_identity` finding — from the close pass

## Resolved

Every choice below was ruled by this lane session on 2026-11-29, under the orchestrating session's brief to rule on its own recommended choices inside the Done when lines. The criteria owner is the queue item's Done when line; no choice changes it.

"Absent shape" is a successful `tool_result` user line with no `toolUseResult` key. "Present shape" is a line with the key.

### 1. D1 When the reader of the new shape applies
- **Choice:** only for a `type: "user"` record with no `toolUseResult` key, whose `tool_result` block has the matching `tool_use_id` and no truthy `is_error`. The call is an assistant record's `tool_use` block named Read (a read) or Write or Edit (a write) with `input.file_path` equal to the path.
- **Reasoning:** it matches all 43,827 real absent-shape lines, and no present-shape verdict changes.
- **Alternatives rejected:** any `toolUseResult` that is not a dict: 4,305 error lines come in and only `is_error` keeps a refused Write from counting as seen. The call line alone: a Write that is still pending or was refused counts as seen, and another writer's text is lost.
- **Trade-off accepted:** a later shape such as `toolUseResult: null` counts as nothing, so that Write is refused.

### 2. D2 How the result line is found
- **Choice:** search backward for call lines holding `"file_path":<path>`, take the matching block's id, then search forward for `"tool_use_id":<id>`. An id with no result, an error result or a present-shape result moves on to the earlier call.
- **Reasoning:** it parses few lines and gives up early; 0.05 to 0.2 ms per lookup on real transcripts.
- **Alternatives rejected:** backward over every `"tool_use_id"`: every tool result is parsed on every Write. A forward parse into an id map: every line of a transcript up to 139 MB is parsed on every Write.
- **Trade-off accepted:** two parallel absent-shape results on one path in reverse order give the earlier stamp, which refuses more, never less.

### 3. D3 Combining the two shapes
- **Choice:** find the last present-shape hit first, then search calls only after that line. A call that resolves there wins; else the present-shape stamp stands.
- **Reasoning:** its result is later than the present line, so the latest result still decides. 33 real path histories change shape.
- **Alternatives rejected:** read the new shape only when no present-shape hit exists: a stale present hit followed by an absent-shape Read is still refused. Two full searches each time: double cost on every Write.
- **Trade-off accepted:** a call before the present line whose result is after it is missed (0 real cases); it refuses, never allows.

### 4. D4 The last-writer lookup (with Q1)
- **Choice:** the same reader serves the last-writer lookup, so a deny names a live fork or coder that wrote the file in the absent shape.
- **Reasoning:** "every other case" covers verdicts. The deny still stands; today its text says that no live writer was found, which is false.
- **Alternatives rejected:** a present-shape lookup: two readers of one format, and a deny text that hides the real writer.
- **Trade-off accepted:** one more scan per live candidate on the deny path.

### 5. D5 No readable timestamp
- **Choice:** the same `TranscriptStampError`, raised only after the line has fully matched.
- **Reasoning:** one behavior for one condition, loud as the toolkit rule asks.
- **Alternatives rejected:** skip the line: a broken transcript gives a false refusal with no reason.
- **Trade-off accepted:** none seen; 0 real lines.

### 6. D6 Block helpers and import cost
- **Choice:** import `script_utils` lazily, at the first in-range call line that also holds `"tool_use"`, and use its `makes_own_calls`, `record_blocks` and `block_input`.
- **Reasoning:** no copy of the block reader, and a subagent has already loaded it. No shared module is touched.
- **Alternatives rejected:** move the helpers to a new module: an existing shared module changes, for a cost that main sessions seldom pay. Import at the top: about 8.5 ms on every Write.
- **Trade-off accepted:** a main session pays about 8.5 ms when its pending call line is already in the transcript.

### 7. D7 Placement of the line search
- **Choice:** a new standard-library module `lib/transcript_lines.py` holds the mmap line search (`line_around` and the search for parsed records that hold a needle, backward and forward). The pairing rule stays in `unread_overwrite.py`.
- **Reasoning:** the search knows nothing of this check, and the user's layout rule places logic by what it knows.
- **Alternatives rejected:** keep all in `unread_overwrite.py`: one file mixes byte search and the overwrite rule.
- **Trade-off accepted:** one more import per Write; its cost is measured in the plan.

### 8. D8 The input alias `path`
- **Choice:** left unread.
- **Reasoning:** 6 of 43,827 lines, all in eval runs, and no reported denial.
- **Alternatives rejected:** a second needle: one more scan on every Write for a case no session hit.
- **Trade-off accepted:** such a call still leads to a refusal. The change note names it.

### 9. D9 Read results that are not the full current text
- **Choice:** any successful Read result counts.
- **Reasoning:** a partial Read counts today in the present shape.
- **Alternatives rejected:** inspect the result text: it depends on wording.
- **Trade-off accepted:** an image Read in the absent shape (1 real line) newly counts.

### 10. Q1 The writer's name in a deny
- **Choice:** covered by decision 4: verdicts stay, the name in the text can become right.
- **Reasoning:** the limit protects the refusal, which is unchanged.
- **Alternatives rejected:** freeze the text: the deny tells a session that nobody live wrote the file when one did.
- **Trade-off accepted:** none.

### 11. Q2 The Owners line
- **Choice:** the module is built; the proposed Owners line for `scripts/CLAUDE.md` goes to the orchestrating session in the final report. This lane edits no CLAUDE.md.
- **Reasoning:** the brief forbids the edit and names the report as the place for a proposed line.
- **Alternatives rejected:** edit the file: against the brief. No module: the limit would choose the design.
- **Trade-off accepted:** the line is missing until the orchestrating session adds it.

### 12. G1 `makes_own_calls` (design gap from the plan)
- **Choice:** not called. Decision 1 fixes the exact record types (assistant for a call, user for a result), so decision 6 uses `record_blocks` and `block_input` only.
- **Reasoning:** the extra test changes nothing.
- **Alternatives rejected:** call it too: a redundant check for the reader of the code.
- **Trade-off accepted:** none.

### 13. Close pass: one parse of a transcript line (2026-11-29, ruled by this lane session)
- **Choice:** decision 6 stands: `script_utils` is untouched and `transcript_lines.parse_object` keeps its own short parse.
- **Reasoning:** a close-pass fix made `script_utils` import `transcript_lines`. A module load by file path alone, as a rule-meter loader does, then raised ModuleNotFoundError (reproduced).
- **Trade-off accepted:** the five-line parse exists twice.

### 14. Close pass: the `row_identity` finding (2026-11-29, ruled by this lane session)
- **Choice:** not fixed here. `review_loop_main.py` and `review_loop_script.py` stay as they are on the base; the finding goes to the orchestrating session.
- **Reasoning:** the code came from another lane, through the base, and the ticket asks to keep every other case as it is.

## Direction & Constraints

- Criteria questions ruled by this lane session, 2026-11-29: an unreadable timestamp fails open with a stderr line
  (decision 5, as today); the refusal names the live writer in the absent shape (decision 4); the `path` alias and a
  fork's own `sed -i` stay refused (decision 8 and the line below); any successful Read counts (decision 9).
  AC1 is the ticket's Done when line unchanged; AC2 to AC10 are this plan's reach. Coverage: 10 mapped, 0 fixed of 10
  (AC9 by the 42 existing tests).

- Cause, measured 2026-11-29 before any code change: Claude Code often writes a subagent's successful tool result line
  with no `toolUseResult` field. The check reads only `toolUseResult` (and @-mention attachments), so it sees neither
  the Read nor the Write of that transcript, and refuses every Write over an existing file. The transcript path, the
  mtime and the timestamps are right.
- Counts over the local subagent transcripts, successful timestamped results with no `toolUseResult` against results
  with it: code-fork Read 1407 against 174, code-fork Write 993 against 96, coder Edit 20639 against 37703, coder
  Write 1658 against 2298. The architect's sweep of all 28,725 subagent transcripts: 43,827 absent-shape Read, Write
  and Edit results, none with `is_error`, none without a timestamp, none on a line with a second `tool_result`.
- What such a line still holds: `type: "user"`, `timestamp`, and `message.content[]` with a `tool_result` block that
  has `tool_use_id` and no `is_error`. The path is only in the assistant line before it: a `tool_use` block with the
  same `id`, `name` (Read, Write or Edit) and `input.file_path`.
- Error results are separate: 370 code-fork Write errors carry a string `toolUseResult` and `is_error: true`.
- `api-request-blob` and `data-flow-records` lines repeat both blocks with their own `type`. They count as nothing.
- Replay of 4 real denied code-fork Writes through the hook: all 4 refused, also with the file's mtime one second
  before the fork's last result.
- Orchestrator constraint (agent-evals-c3-owner, 2026-11-29): a Write over a file another session changed after the
  read is still refused, and every other case stays as it is. No full suite on this machine, by the user's ruling of
  2026-11-28.
- The latest matching result line decides, not the largest stamp; the stamp is the result line's, never the call's. The
  comparison with the mtime does not change.
- A Bash edit in the absent shape carries no `bashEditDiff`, so a fork's own `sed -i` still leads to a refusal until
  it reads the file again. Unchanged.
