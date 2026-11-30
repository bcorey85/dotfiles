# The Stop hook asks for one timed retry when a /code run dies on a server error

> Ticket: ./00-ticket.md (queue item main-session-sits-idle-for-hours-after-a-code-run)
> Research: ./02-research.md (goal-blind, produced before design began)
> Decisions: ./03-decisions.md (the design-resolution ledger)
> Date: 2026-11-30

<!-- Source precedence: on anything concrete, THIS file wins over the ledger (which records why, not what). A disagreement between them is a spec bug: report it. -->

## Summary

A main session whose /code run died on an overload or 5xx error may not end its turn until it has launched one background wait that names the run, or has relaunched it. `gates/overload_retry.py` folds over the last 8 MB of the transcript, and `gates/staged_claim_gate.py` calls it on Stop. It keeps no state file and needs no settings, skill or CLAUDE.md line.

## Phase Status

- [x] Phase 1: The Stop check and its tests (risk: low)
- [x] Phase 2: Close pass — /close-branch parallel review, one fix, fix-diff gate, recap (risk: high)

Contracts are folded into Phase 1: there is a single slice and one function between the two modules.

## Decisions

1. Retry — SendMessage to the failed fork's id, not a fresh `/code resume`.
2. Scope — /code forks only, under the summary name `/code` or its plugin form `/claude:code`.
3. One retry in all — after a wait, every later failure passes with any id until a /code run finishes or the user types.
4. Reason — two lines: the whole wait command with the id, then the resume and the blocker rule.
5. Not covered — 429 and rate limits, headless sessions, SubagentStop.
6. Failures — fail open with a stderr line; the added Stop time is measured and reported.
7. No block — quotes, success notices, failed test runs, a wait launched after the failure and still running.
8. Wiring — a module called from `staged_claim_gate.py` on Stop, and nothing else.
9. Reader — `script_utils.transcript_tail_lines`, 8 MB; records are parsed only from the first line that holds the failure words. Trade-off: a wait further back costs one extra block; a notice further back is missed.
10. Failure — status `failed`, and the last `(error type …)` detail of the summary is `server_error` or an HTTP 5xx.
11. Shapes — the user record and the mid-turn `queued_command` attachment; nothing else.
12. Wait — a main-session background Bash with `sleep`, a Monitor or a CronCreate whose input holds a pending id, and whose result is not an error. It clears all pending ids and marks waited.
13. Relaunch — a `code` Skill call, or a SendMessage `to` a pending id, clears pending and does not mark waited.
14. Reset — a `finished` /code notice or a typed message clears pending and waited.
15. Two failed runs — one block, one command; the wait is `api_error_stop.SERVER_ERROR_WAIT_SECONDS`.
16. Headless — a notice whose record's `entrypoint` starts with `sdk` is ignored.
17. Placement — one module; the Stop payload's `background_tasks` is not read.

## Approaches Considered and Not Taken

Three.

- A Notification, UserPromptSubmit or StopFailure hook: needs a settings line, and cannot see at turn end whether a wait was launched.
- A per-session state file with a dedupe id: a second copy of what the transcript holds, stale after /clear, and it needs a lock.
- Reading the fork transcripts for API errors: cannot tell a delivered notice or a launched wait, sees 429 too, and fires on runs already resumed.

## Constraints

- No edit to `lib/loop_transcript.py`, `lib/session_registry.py`, `lib/script_utils.py`, any CLAUDE.md, `settings.json` or any skill.
- Python 3.10, no new dependency. The module is under 170 lines. The gate gains about 4 code lines plus docstring text.
- No full-suite and no lint command in any box (user ruling). Verification runs single test files.
- The gate runs on every main-session Stop: with no failure words in the tail it must parse no record.
- `stop_hook_active` already returns before every check, so there is one block per stop chain. A failure that arrives inside a chain is judged at the next Stop. A turn that a peer message starts with a failure still pending blocks once more.
- The pre-commit change-file check (`.githooks/change-file-check`) refuses a `claude/.claude/scripts/` change with no `docs/changes/notes/20*.md` file, so Phase 1 holds one.

## External Contracts

- **Claude Code task notice, turn start** (`exercised`): `type: user`, str content starting `<task-notification>`, `origin.kind: task-notification`, `entrypoint` on the record. If it changes, failures are missed and behavior is as today.
- **Claude Code task notice, mid-turn** (`exercised` for 353 finished, waiting and killed notices): `type: attachment`, `attachment.type: queued_command`, `attachment.commandMode: task-notification`, text in `attachment.prompt`. `declared-only` for a failed one, which has never been seen: the test puts the incident's text into a real mid-turn record.
- **Notice fields** (`exercised`, 1,553 of 1,553): task-id, then status, then summary straight after it. Optional fields stand between task-id and status. `result` comes after summary and may quote another notice, so only the first match at the text's start is read.
- **Failure detail** (`exercised` for 529; `declared-only` for other 5xx and for `server_error` with no HTTP part, seen in API-error records only): `(error type server_error, HTTP 529, request id …)`.
- **Failure words** (`exercised`, all 33 failed notices): `terminated early due to an API error`.
- **SendMessage to a failed fork's id resumes it** (`exercised`): the later notice carries the same task-id.
- **A finished background Bash wakes the session** (`exercised`: 3,775 notices, sleeps of 900 to 3,500 s).
- **Stop hook payload** (`exercised` by the gate's own tests): `hook_event_name`, `stop_hook_active`, `transcript_path`.
- **`guarded(name, check, *args)`** (internal, `exercised`): turns a raise into one stderr line and None. The module raises OSError and never swallows it.

## Reuse Map

| Unit | Location | Use |
|---|---|---|
| `transcript_tail_lines` | `lib/script_utils.py:1208` | the 8 MB tail; raises OSError (missing from the research inventory) |
| `transcript_record`, `record_blocks`, `block_input` | `lib/script_utils.py:1332`, `:1357`, `:1367` | parse a line; a record's tool_use blocks with ids, and tool_result blocks |
| `prompt_text` | `lib/user_prompts.py` | a prompt typed at turn start |
| `runs_in_background` | `lib/tool_call_flags.py` | the Bash background flag |
| `SERVER_ERROR`, `SERVER_ERROR_WAIT_SECONDS` | `lib/api_error_stop.py` | error name and wait length |
| `guarded`, `stop_block.block_line` | `gates/staged_claim_gate.py`, `lib/stop_block.py` | fail-open call and output, unchanged |
| `run_gate` pattern | `tests/scripts/test_announced_step.py` | subprocess test of the gate |
| **new** `retry_reason` and its fold | `gates/overload_retry.py` | no unit reads a notice's status and summary with waits after it; `turn_launched_background` is turn-scoped, reads the whole file and counts any launch |
| **new** notice parse | same file | `loop_transcript`'s regex gives task-id only and may not change; `cut_off_turn.is_task_notification` misses attachments. One module by pick 17 |
| **new** `user_typed` | same file | `prompt_text` misses a message typed mid-turn |

## Dependencies

None to install.

## Implementation Steps

1. `gates/overload_retry.py`: the module below, with its docstring.
2. `gates/staged_claim_gate.py`: import, one guarded call, docstring line.
3. `tests/scripts/fixtures/overload_retry_notices.jsonl`: three records.
4. `tests/scripts/test_overload_retry.py`: the cases below.
5. `docs/changes`: one note and the rebuilt pages.
6. Measure the Stop time and run the replay sweep.

## Acceptance Criteria

- **Criteria file**: `acceptance-criteria.md` beside the plan

## Phase 1: The Stop check and its tests

### Overview

The whole behavior, from a real notice record to the block text. Size estimate: about 450 added lines in all (module 145, gate 6, tests 260, fixture 3, note 36), without generated pages.

### Changes Required:

#### 1. The check

**File**: `claude/.claude/scripts/gates/overload_retry.py` (new)
**Changes**: a module docstring that states the rule in plain terms (what is a failure, a wait, a relaunch, a reset; not a hook itself; raises OSError), the same `sys.path` line as `announced_step.py`, then:

```python
TAIL_BYTES = 8 << 20  # covers the largest measured distance from a notice to the next Stop (4.06 MB)
FAILURE_WORDS = "terminated early due to an API error"
NOTICE = re.compile(r"\s*<task-notification>\s*<task-id>([^<]+)</task-id>(?:(?!<summary>).)*?"
                    r"<status>([^<]+)</status>\s*<summary>(.*?)</summary>", re.S)
CODE_RUN = re.compile(r'Agent "/(?:claude:)?code(?=[\s"])')     # not /code-steps
ERROR_DETAIL = re.compile(r"\(error type (\w+)(?:, HTTP (\d{3}))?")
CODE_SKILLS = ("code", "claude:code")
WAIT_TOOLS = ("Monitor", "CronCreate")

def queued_command(record, command_mode): ...   # the attachment dict of that commandMode, else None
def origin_kind(holder): ...                    # holder["origin"]["kind"], else None
def notice_text(record): ...                    # attachment prompt, or user content with origin task-notification
def code_notice(record): ...                    # (task id, status, summary) of a /code notice, else None
def is_server_failure(summary): ...             # LAST ERROR_DETAIL: type == SERVER_ERROR, or HTTP starts with "5"
def user_typed(record): ...                     # mid-turn: commandMode "prompt" and origin human; else prompt_text
def is_wait(name, tool_input, pending_ids): ... # background Bash with "sleep", or WAIT_TOOLS; id in json.dumps(input)
def is_relaunch(name, tool_input, pending_ids): ...  # Skill in CODE_SKILLS, or SendMessage `to` in pending_ids

def failed_call_ids(records): ...             # tool_use ids whose tool_result is_error

class RetryState:   # pending_ids (ordered, no repeats), waited
    def read_record(self, record): ...          # skip isSidechain; typed, then notice, then assistant tool calls
    def read_notice(self, record, task_id, status, summary): ...
    def read_call(self, name, tool_input): ...

def retry_reason(transcript_path): ...
```

Rules of the fold, in file order:
- `isSidechain` records are skipped.
- A typed message clears pending and waited.
- A notice whose record's `entrypoint` starts with `sdk` is ignored. Otherwise:
  - status `completed` and a summary that ends `" finished"` clears both.
  - status `failed`, a server failure and not waited adds the id.
  - anything else does nothing.
- Only `type: assistant` records make calls. A call whose `tool_result` has `is_error` true never counts: collect the failed `tool_use` ids of the folded records first (refused waits are 8 of 944 real ones), then fold. A wait clears all pending ids and sets waited. Else a relaunch clears pending. With nothing pending, a call is never a wait.

`retry_reason`:
- None for an empty path, with no stderr (existing gate tests pass `""`).
- Reads the tail, finds the first line that holds `FAILURE_WORDS`, and returns None when there is none. Nothing before that line can matter, since waited needs a failure first.
- Folds the rest through `transcript_record`, skipping None.

The reason, exactly two lines, ids joined by `, `:

```python
(f"/code run {ids} died on an API server error. Before you stop, run this with Bash run_in_background: "
 f'`sleep {SERVER_ERROR_WAIT_SECONDS}; echo "Send {ids} a message to go on"`\n'
 f"When it ends, SendMessage {ids}. If that fails too, report it as a blocker.")
```

Follow the repo layout rule: name an inner call's result before you pass it on.

#### 2. The gate

**File**: `claude/.claude/scripts/gates/staged_claim_gate.py`
**Changes**: `import overload_retry`; inside `if is_main_session:`

```python
        retry = guarded("overload_retry", overload_retry.retry_reason, hook.get("transcript_path"))
        reasons.append(retry)
```

Name the new check in the docstring's "On Stop only" sentence.

#### 3. Tests

**Files**: `tests/scripts/test_overload_retry.py` (new), `tests/scripts/fixtures/overload_retry_notices.jsonl` (new)
**Changes**: the fixture holds the two incident notices (lines 1075 and 1110 of the LED-101 session) and one real mid-turn /code `finished` attachment. Keep every key the module reads plus the record's other scalar keys. Replace home paths, cwd, branch, slug, session and prompt ids, request ids and people's names with neutral text. Keep the task-ids: they are random. Other notices are built from these by replacing text.

Each test writes a transcript, runs the real gate by subprocess (`run_gate` shape of `test_announced_step.py`, `CLAUDE_SKIP_HOOKS` removed, script path from one environment variable that defaults to the tree) with `last_assistant_message` "Done.", and asserts the output, exit 0 and the stderr. No mocks. Cases:

Blocks:
- A 529 notice blocks; the reason holds the whole wait command with the id and the blocker sentence.
- The same when the notice arrives mid-turn (incident text in the real attachment).
- `server_error` with no HTTP part, HTTP 503 under another error type, and the `/claude:code` form (one test, subtests).
- Two failed ids give one block, one command, both ids.
- The failure after a relaunch by `code` Skill, and after a SendMessage to the id, blocks with the new failure's id (the incident's second stop).
- The notice inside the tail of a transcript over 8 MB blocks.
- A peer message and Stop hook feedback do not reset: a pending failure before one still blocks.
- A wait or relaunch whose tool_result is an error (a hook denial, a validation error) does not count.
- No wait: a foreground Bash sleep, a background Bash with no sleep, a wait with no id, a wait launched before the failure, a sidechain wait, the same call inside an `api-request-blob` record.
- After a wait and then a `finished` /code notice, and after a wait and then a typed message (turn start and mid-turn), a new failure blocks: each resets.

Passes (empty stdout, empty stderr unless said):
- Each wait kind with the id: background Bash sleep (`True` and `"true"`), Monitor, CronCreate.
- A failure notice more than 8 MB before the end of a large transcript (the tail is all that is read).
- A SendMessage to one of two pending ids clears both.
- A second failure after a wait, with the same id and with another id.
- A relaunch by `code` Skill, by `claude:code` Skill, and a SendMessage to the id.
- A failure followed by a `finished` notice, or by a typed message (turn start and mid-turn).
- 429; `authentication_failed`; an `sdk-cli` notice; SubagentStop; `stop_hook_active`.
- The notice text in a tool result, a user paste, a peer message (turn start and mid-turn), an assistant message and a `queue-operation` row. Each is the only copy in its transcript.
- /code-steps, a /review fork, a /fix fork and an Agent of another name, each failing with 529.
- A success, waiting or killed notice, or a failed test run with a server-error summary, each after a failed /code notice and a relaunch.
- An unreadable transcript (a path that does not exist): no stdout, one stderr line that names `overload_retry`. An empty path: no stderr.

#### 4. Change note

**Files**: `docs/changes/notes/` (one new note, the name `build_changes.py new` prints), `docs/changes/` generated pages
**Changes**: `python3 ~/agent-evals/bin/build_changes.py new "<title>" --by claude-code/claude-opus-5-5 --root /home/brandon/dotfiles-overload-retry/docs/changes`, kind `fix`, evidence `tests`, the measured Stop time in Result. Then rebuild the pages.

### Success Criteria

#### Automated Verification:

- [x] **Test-verified**: every case above passes — `python3 tests/parallel_tests.py test_overload_retry.py`
  - evidence: 2026-11-30: `systemd-run ... python3 tests/parallel_tests.py test_overload_retry.py` on this tree (6484fab64): 25 tests, OK, 0 failed.
- [x] **Test-verified**: the gate's staged-claim cases pass, with the one edited case of ruling 23 — `python3 tests/parallel_tests.py test_staged_claim_gate.py`
  - evidence: 2026-11-30: `python3 tests/parallel_tests.py test_staged_claim_gate.py` on this tree: 81 tests, OK, 0 failed.
- [x] **Test-verified**: the announced-step cases pass unchanged — `python3 tests/parallel_tests.py test_announced_step.py`
  - evidence: 2026-11-30: `python3 tests/parallel_tests.py test_announced_step.py` on this tree: 32 tests, OK, 0 failed.
- [x] **Agent-run**: with the gate call taken out, every "blocks" case fails.
  - evidence: 2026-11-30: in a copy of claude/ and tests/ (scratchpad `cp/`), the two `overload_retry` lines in `staged_claim_gate.py` commented out; `python3 tests/parallel_tests.py test_overload_retry.py` there: 25 tests, FAILED (failures=37) across 15 test methods, including the incident, mid-turn, tail, relaunch, two-id and staged-claim-together blocks cases. The main session then counted each `assert_blocks` call: 36 of 36 fail with the gate call out, 36 of 36 pass with it in. The repo's gate was not edited.
- [x] **Agent-run**: real sweep. The new parse reads 1,553 of 1,553 or more delivered /code notices (report "parsed N of M") with exactly the two incident notices as server failures. The incident transcript cut after line 1129 blocks naming `af510fee3910ad97d`; cut after line 1106 it passes.
  - evidence: 2026-11-30: rerun by the main session on this code: parsed 1,558 of 1,558 delivered /code notices in `~/.claude/projects` (1,553 when the plan was written), exactly two server failures (`af1cd5adefb0ee435`, `af510fee3910ad97d`); no unparsed notice names /code. The gate run on the incident transcript cut after line 1129 blocks naming `af510fee3910ad97d`; cut after line 1106 it passes.
- [x] **Agent-run**: added Stop time, reported: gate subprocess median of 20 runs before and after on a transcript of about 4.6 MB and on the largest (139 MB).
  - evidence: 2026-11-30: from the change note's Result (median of 20 gate runs, not re-measured): +26.9 ms on 4.4 MB (56.0 to 82.9 ms), +16.5 ms on 139 MB (55.8 to 72.3 ms). `git log` shows `gates/overload_retry.py` and `staged_claim_gate.py` last changed in 4ff651c89 (Phase 1), so the gate code is unchanged since.
- [x] **Agent-run**: the note passes its check — `python3 ~/agent-evals/bin/build_changes.py --check --root /home/brandon/dotfiles-overload-retry/docs/changes`
  - evidence: 2026-11-30: `python3 ~/agent-evals/bin/build_changes.py --check --root /home/brandon/dotfiles-overload-retry/docs/changes` printed `ok: 1366 changes`, exit 0.
- [x] **Agent-run**: `gates/overload_retry.py` is under 170 lines, and the diff touches only this phase's files.
  - evidence: 2026-11-30: `wc -l gates/overload_retry.py` = 161 (limit 170). `git diff --name-only 32ddbe51222890c09731abb60d56ca2bdb00f10f` lists only: overload_retry.py, staged_claim_gate.py, docs/changes (changelog, fixes-by-script, index, the one note), docs/plans/overload-retry-1130 (ticket, questions, research, decisions, acceptance-criteria, spec), tests/scripts (fixture overload_retry_notices.jsonl, test_overload_retry.py, test_staged_claim_gate.py).

#### Manual Verification:

- [x] **Agent-run**: pipe `{"hook_event_name":"Stop","stop_hook_active":false,"last_assistant_message":"Done.","transcript_path":"<fixture copy>"}` into `python3 claude/.claude/scripts/gates/staged_claim_gate.py`; it prints a block whose reason holds `sleep 300; echo "Send af1cd5adefb0ee435` when the copy ends on the first incident notice. — evidence: `head -n1 fixture > fx1.jsonl; printf Stop-JSON | python3 claude/.claude/scripts/gates/staged_claim_gate.py` printed `{"decision": "block", "reason": "/code run af1cd5adefb0ee435 died on an API server error. ... `sleep 300; echo \"Send af1cd5adefb0ee435 a message to go on\"`...`, exit 0

---

## Phase 2: Close pass

### Overview

`/close-branch` over the whole branch diff.

**Files**: the Phase 1 files, for any fix the close pass makes.

### Success Criteria

#### Automated Verification:

- [x] **Test-verified**: the new test file passes — `python3 tests/parallel_tests.py test_overload_retry.py` The full check is skipped by the user's ruling of 2026-11-28, passed on by agent-evals-06; the GitHub script-tests run stands in for it.
  - evidence: 2026-11-30: `python3 tests/parallel_tests.py test_overload_retry.py` on this tree (6484fab64): 25 tests, OK, 0 failed.
- [x] **Test-verified**: the staged-claim cases pass — `python3 tests/parallel_tests.py test_staged_claim_gate.py` The full check is skipped by the user's ruling of 2026-11-28, passed on by agent-evals-06; the GitHub script-tests run stands in for it.
  - evidence: 2026-11-30: `python3 tests/parallel_tests.py test_staged_claim_gate.py` on this tree: 81 tests, OK, 0 failed.
- [ ] **CI-verified**: the GitHub script-tests run on the final pushed hash is green.
- [x] **Agent-run**: every reviewer finding is fixed, shown wrong, or put to the owner; the fix-diff gate passed; every acceptance criterion maps to a test or is retired; concentration counts are stated; the recap is delivered.
  - evidence: 2026-11-30: all four reviewers ran; reviewer findings fixed, or listed under the 2026-11-30 agent-evals-06 ruling (asks 2 and 3, and the nit, stay listed); gate round 2 passed (fix-diff gate); every AC maps to a test (verify-log rows); concentration counts: gates 170 added lines (trigger 100, triggered), branch 170 (trigger 300), diff split docs 56% / tests 30% / code 14%. The `noqa` removal after gate round 2 was reviewed alone by code-reviewer (no findings). The closing fork printed no recap; the main session ran the Step 6 commands and delivers the recap in its report to agent-evals-06.

#### Manual Verification:

- [ ] N/A: `/verify-branch` runs the branch-end checks.

## Edge Cases

- **Own-turn API death:** StopFailure fires, not Stop. Unchanged.
- **Torn or cut line:** skipped by `transcript_record`; the reader drops the cut first line.
- **Resumed or compacted session:** same file, same answer. /clear starts a new file: nothing pending.
- **Forked conversation copy:** carries the parent's pending failure until the user types, at most one block per turn.
- **Session ignores the block:** the second stop passes; the next turn's Stop blocks again while the failure is pending.
- **A wait, or a SendMessage, names one of two ids:** clears both; a wait also marks waited (one retry in all).
- **No-op:** no failure words in the tail gives None before any parse.
- **The user presses Esc:** the interrupt record reads as a typed message and resets.
- **Two reasons at once:** `block_line` joins them as today. Its hidden-reply note makes the delivered text longer than the check's two lines; left alone.

## Notes

The plugin-name form `/claude:code` (49 notice lines seen) is read as /code: the same skill under its other name, so no new scope.

## Out of Scope

/review and /fix forks, other agents, 429 and login failures, headless sessions, subagent stops, checking that the session sends the message after the wait, the Stop payload's `background_tasks`, any settings, skill or CLAUDE.md line.

## Refactor Candidates (proactive — surfaced for `/refactor`, NOT part of this plan)

- Task notices are read in three places (`loop_transcript` regexes, `cut_off_turn.is_task_notification`, this module). One `lib/` reader could own the parse and both delivery shapes; `loop_transcript.py` is closed to this lane.
- `user_prompts.latest_prompt` and `prompt_text` miss a message typed mid-turn. `user_typed` could move there.

## Success Criteria

- `python3 tests/parallel_tests.py test_overload_retry.py` passes; without the gate call its block cases fail.
- The gate run on the incident transcript cut after line 1129 blocks with `sleep 300` and `af510fee3910ad97d`; cut after line 1106 it passes.
- `test_staged_claim_gate.py` passes, with the one edited case of ruling 23; `test_announced_step.py` passes unchanged.
- The added Stop time is stated at hand-over.
- The real diff is at most twice the 450-line estimate, or the coder stops and reports.

## Testing Strategy

One layer: the real gate by subprocess over transcripts in real record shapes. The case table is not repeated anywhere else.

## Plan Deviations

- 2026-11-30: ruling by session agent-evals-06 (Ticket #main-session-sits-idle-for-hours-after-a-code-run, owner `session`): the module size limit (AC text and Constraints) is under 170 lines, not 150; the stderr line in `staged_claim_gate.py` and its edited test stay (see 03-decisions.md ruling 23).
- 2026-11-30: ruling by session agent-evals-06 (Ticket #main-session-sits-idle-for-hours-after-a-code-run, owner `session`): AC12 covers a wait launched after the failure notice; a wait launched before it is not the retry and does not count; the code and the test `wait before the failure` stay (see 03-decisions.md ruling 24).
- 2026-11-30: a tool result with `toolUseResult.success: false` never counts as a delivered call either (not only `is_error`); the sketched `failed_call_ids` / `is_relaunch` became `undelivered_call_ids` plus inline code in `read_call` (found in the close pass; no criterion changed).

## References

- `/home/brandon/dotfiles-overload-retry/docs/plans/overload-retry-1130/03-decisions.md`
- `/home/brandon/.claude/projects/-home-brandon-agent-ledger-dev-LED-101/19bd7034-8e90-4ad5-97d1-f7fe4ea2f2b5.jsonl` (incident; lines 1075, 1095, 1106, 1110, 1129)
