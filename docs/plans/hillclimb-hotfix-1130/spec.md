# Hillclimb hotfix: whole pages, moments in a file, steering files held by a verb, a template line

> Ticket: ./00-ticket.md (four queue items; criteria 1 to 10 are its Done-when lines in order)
> Research: ./02-research.md (goal-blind, produced before design began; its questions were not leak-checked, see block 1 of the ledger)
> Decisions: ./03-decisions.md (the design-resolution ledger)
> Date: 2026-11-30

<!-- Source precedence: on anything concrete, THIS file wins over the ledger (which records why, not what). A disagreement between them is a spec bug — report it. -->

## Summary

A hillclimb page print always fits the harness's Bash result, a Bash call prints one page, and the quote comes from the end of the page. Each reader saves its moments, quotes included, to a file in the run's folder that `check` requires and the report reads. When `check` exits 0 it prints the toolkit steering files the run loaded, and a new verb holds an answer for each long one. The queue template asks for a check that shows the result.

## Phase Status

- [x] Phase 1: Pages that arrive whole, contracts folded in (risk: high)
- [x] Phase 2: Moments saved as the reader goes (risk: high)
- [x] Phase 3: Steering files and their answers (risk: high)
- [x] Phase 4: Queue template line (risk: low)
- [x] Phase 5: Close pass — /close-branch parallel review, one fix, fix-diff gate, recap (risk: high)

No Phase 0 and no walking skeleton: one phase for each queue item, each useful alone. The shared forms are in Data below.

## Decisions

1. P1 Leak check — skipped (its dispatch was denied; ruled by agent-evals-c3).
2. D1 Print size — PAGE_CHARS and PAGE_BYTES stay; a 30,000-byte limit in `harness_limits`; label, agent type and left-out lines are capped or summed; a print over the limit less a margin is a stop.
3. D2 One page for each Bash call — by POSIX session and leader start time, only with CLAUDE_CODE_SESSION_ID set. Trade-off: two parallel prints in one call are not caught.
4. D3 Reprint — plain `next` on a waiting page prints it whole, exit 0; a refused quote prints no page, exit 1.
5. D4 Quote — wholly in the last 2,000 characters of the body, in `check_quote`. Recorded quotes keep counting.
6. D5 Moments — `moments.jsonl`, `lib/reader_moments.py`, verb `moments`, a done row for each group.
7. D6 Report — `check` prints the file path and counts; main reads the file with Read.
8. D7 Kinds — the reader brief owns them; the script stores any non-empty `kind`.
9. D8 Steering files — collected in `check`'s page pass, live line count, printed only on exit 0.
10. Q1 Quotes — stored; mode 0600; never committed; text that promises no transcript text is corrected.
11. Q2 Meter — see After `/code`.
12. Q3 Old runs — no marker; they re-check INCOMPLETE.
13. Q4, ticket AC9 — the `steering` verb holds the answers.
14. Q5 The main waste list — the kinds the brief lacks move there, then the list goes.
15. N1 Main's moments — group `run`, with a quote already in the file from a reader.
16. G1 G2 G4 G5 G6 G8 — `--done` refuses with unread pages; labels are the kinds; no pruner; rows after `until` name no file; `check` writes `steering.json`; `invoked_skills` fields are confirmed by keys first.
17. G3 G9 — `hillclimb_waste.py` saves its moments as `mechanical` rows; the steering roots widen to `~/dotfiles` and `~/agent-evals`.
18. G7 — the template line gets its own meter scenario, on and off runs.
19. G10 — `check` prints a `kinds` line.

## Approaches Considered and Not Taken

Four.

- A lower PAGE_BYTES: every stored run re-pages, and the left-out lines stay unbounded.
- A test of each tool result for a whole page: it re-opens finished runs.
- Moments as rows of `reads.jsonl`: it promises no text and has a strict grammar.
- A time gap or the session id as the one-page test: readers share one session id and run in parallel.

## Constraints

- Conduct, for every reviewer, coder and verifier: lane `bench/hillclimb-recall` holds a sealed planted fixture that grades this work. Never look at its branch, worktree, transcripts or `proposals/` registration. Never walk, glob or search `~/.claude/projects`. Never run `hillclimb_reads.py list` on session 74021271. `check` on runs 2969aa165e38 and 0622b7786b16 discovers lanes of that session again: do not run it there. Never read or copy the user's words into a file. Fixtures hold made-up text.
- Never touch `moment_price.py`, `settings.json`, the closing skills or any CLAUDE.md but `claude/.claude/scripts/CLAUDE.md`. Every page is still read and quoted.
- No full suite on this machine: the gate is the GitHub script-tests run. Every test command below runs alone with this prefix: `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=8G -p MemorySwapMax=0`, after `free -g` shows 8 GB available and `df -h /tmp` 4 GB free.
- A live check runs on a small one-ticket session, or on a stored run whose page list names no recall-lane transcript. No reader run of more than 6 readers.
- A test is added only for a ticket criterion or for a failure a person will likely hit that loses work, writes a wrong record, crashes or ships a defect unseen. Never a test of a private helper or of wording.
- Python 3.10, no new dependency. `hillclimb_reads.py` is at 800 lines: each new rule goes in the lib module that knows it, and the file stays under 1000.
- Size = added plus removed lines, moved code apart. More than twice a phase's estimate stops for a report before review.
- Harness 2.1.332 stores a Bash result above 30,000 UTF-8 bytes and shows the first 2 KB; a failed call shows its head and tail, about 5,000 characters each (exercised, 2026-11-30).
- Run 11da15ff8f47 renders to 655 pages now; the largest print is 25,653 bytes and the largest overhead 1,624 bytes (exercised). No item of it names the recall lane.
- Each Bash call has its own POSIX session (`os.getsid(0)`), also in a pipe, a subshell and a nested `bash -c` (exercised on Linux; macOS declared-only).

## External Contracts

- Claude Code Bash results (exercised): the 30,000-byte rule above. If the limit drops, a page is stored again and its quote comes from the tail, so it is refused as unread text, not counted.
- Claude Code steering rows (exercised by counts in run 11da15ff8f47): attachment `instructions` with `files[].path` (106 rows, 211 paths), attachment `nested_memory` with `path` (35), `invoked_skills` (17 texts, fields as Phase 3 step 2 says), `Base directory for this skill:` in user text (17), agent names in `agent_type`. If a form changes, that file is missing from the list.
- `reads.jsonl` and `run.json` (exercised): old rows stay valid; a print row gains two keys; `run.json` is unchanged.
- `hillclimb_reads.py` verbs and exit codes: `next`, `show`, `check` change as the phases say; `list` and `quote` keep theirs. The only reader of the output is the hillclimb skill (checked: `rg -l hillclimb_reads` names the skill, the tests, the two CLAUDE.md lines and the other hillclimb tools' docstrings).
- `claudemd_linecount.py` behavior stays as it is: its test must pass unchanged.

## Approach

`transcript_pages` keeps rendering and the quote rule. `page_print` owns what one print looks like and how large it may be. `bash_call` owns which Bash call a process is in. `reader_moments` owns the moments file and is the only writer of it. `steering_files` knows which files a row names and where they map; `steering_answers` knows a run's answers; `steering_limit` holds the line limit and count that a gate and `check` share. `hillclimb_reads.py` keeps the verbs.

### Data

All of it is in the run folder (`read_run_store.run_dir(run_id)`).

- `reads.jsonl`: a print row gains `call_session` (int) and `call_started` (text), or both `null`. An old row without the keys never matches.
- `moments.jsonl`: new, mode 0600, append-only. Rows, all keys required and no other key:

```json
{"record": "moment", "group": "t1", "kind": "repeat", "file": "<item label>", "page": 3, "row": 41, "times": "<t>..<t>", "target": "<function, file, test or command>", "what": "<what went wrong and its cost>", "quote": "<exact text>"}
{"record": "done", "group": "t1", "count": 4}
{"record": "mechanical", "kind": "failed", "harness": false, "line": "<the printed line of hillclimb_waste.py>"}
```

  `kind` is any non-empty text. `file` is stored as `run_rendering.entry_label`, whatever form was given. `page` is an int of 1 or more, `null` only in group `run`. `row` is an int or `null`. `times`, `target`, `what` and `quote` are non-empty text.
- `steering.json`: `{"files": ["<main-root path>", ...]}`, sorted.
- `steering-answers.json`: `{"<path>": {"check_lines": [..], "no_op_lines": [..]}}`. Both empty means `none`.

Constants: `harness_limits.BASH_RESULT_BYTES = 30_000`, `page_print.PRINT_BYTES = BASH_RESULT_BYTES - 1_000`, `page_print.LABEL_CHARS = 120`, `page_print.AGENT_TYPE_CHARS = 80`, `transcript_pages.QUOTE_TAIL_CHARS = 2_000`, `steering_limit.LINE_LIMIT = 150`.

### Verbs

Exit 0 is done, 1 is a stop with a reason, 2 is an argparse usage error.

| Verb | Result |
|---|---|
| `next <run> <group>` | The first waiting or unread page, whole, exit 0. A page that waits for its quote prints again the same way |
| `next ... --quote -` | Accepted: the next page, exit 0. Refused or empty: the reason, "run `next` without --quote for the page again", no page, exit 1 |
| `next` or `show` of a page, second page print in one Bash call | No page, exit 1: "this Bash call already printed a page; one page for each call". When a quote was accepted first, it adds that the quote is recorded and to run `next` in a new call |
| `next`, group read, no done row | Exit 0: "every page of group t1 was read; no moments list is saved", the `moments ... --done` command and the `show` page ranges of the group |
| `next`, group read, done row | Exit 0, the text of today |
| `moments <run> <group> [--done]` | `saved 3 moments for group t1 (1 already saved)`, plus `; group t1 is done, 12 in all` with `--done` |
| `check <run>` | First line unchanged, then the moments path with per-group counts, the kinds line, problem lines, and on exit 0 the steering list |
| `steering <run>` | First line `N of M marked files answered`, then one line for each marked file. Exit 1 when N < M or a line is bad |

## Dependencies

None to install.

### Reuse Map

Paths are below `claude/.claude/scripts/`.

| Need | Use |
|---|---|
| Run state, log rows | `lib/read_run_store.py` `record_print`, `record_quote`, `read_log_rows` (its body moves to `read_rows(rows_file)`), `is_printed`, `run_dir`, `RunStoreError` |
| Quote, escape, size, rendering | `lib/transcript_pages.py` `check_quote`, `escape_text`, `utf8_size`, `Rendering`, `_Renderer._row` |
| Run items, the one pass | `lib/run_rendering.py` `entry_label`, `page_pass`, `is_stale` |
| Page in group | `lib/page_groups.py` `group_of_page`, `NO_GROUP_NAME` |
| Arguments and targets of a verb | `hillclimb_reads.py` `require_item`, `require_page`, `require_rendering`, `find_item`, `group_pages`, `next_target`, `read_quote`, `emit`, `emit_result` |
| Process fields | `lib/process_group.py` `_ps_field`, `ProcessQueryError` |
| Writes and reads | `lib/script_utils.py` `append_jsonl`, `write_text_atomically`, `read_json_object` |
| Agent type of a worker | `lib/run_transcripts.py` `worker_agent_type`; its reverse `agent_name` goes beside it |
| Attachment shapes, as a reference only (other repo) | `~/agent-evals/bin/work_live_census.py:2727-2763` |

New units, and why no unit above covers them: `page_print.py` (`transcript_pages` knows no run id or footer), `bash_call.py` (`process_group` answers about a pid, not about the harness's call), `reader_moments.py` (D5), `steering_limit.py` (a gate and a tool share it, standard library only), `steering_files.py`, `steering_answers.py` (a run's state, not transcripts).

## Implementation Plan

### Acceptance Criteria

- **Criteria file**: `acceptance-criteria.md` beside the plan

## Phase 1: Pages that arrive whole

### Overview

A page print fits the Bash result, a Bash call prints one page, a reprint reaches the reader whole, and a quote proves the end of the page.

### Changes Required:

**Files**: `claude/.claude/scripts/lib/harness_limits.py`, `claude/.claude/scripts/lib/transcript_pages.py`, `claude/.claude/scripts/lib/read_run_store.py`, `claude/.claude/scripts/lib/process_group.py`, `claude/.claude/scripts/lib/bash_call.py`, `claude/.claude/scripts/lib/page_print.py`, `claude/.claude/scripts/tools/hillclimb_reads.py`, `claude/.claude/skills/hillclimb/SKILL.md`, `claude/.claude/scripts/CLAUDE.md`, `tests/scripts/test_hillclimb_reads.py`, `tests/scripts/test_transcript_pages.py`, `tests/scripts/test_read_run_store.py`, `tests/scripts/test_run_rendering.py`

Size — atomic: a page that prints whole counts as read only with the quote and call rules.

1. `harness_limits.py`: `BASH_RESULT_BYTES`, with a comment that says UTF-8 bytes, and that a larger result is stored and shows a short preview. Still no import.
2. `transcript_pages.py` `check_quote`: after the substring test, the quote must be in `body[-QUOTE_TAIL_CHARS:]`. A short body counts whole. The refusal says the quote must come from the last 2,000 characters of the page. The rules for a short, empty or absent quote stay.
3. `read_run_store.py`: `record_quote` uses `body.rfind(quote)`. `record_print` takes the call identity or `None` and stores `call_session` and `call_started`. New `printed_in_call(rows, call)`: whether a print row whose item does not start with `ref:` carries that identity.
4. `process_group.py`: `start_time(pid)`, from `_ps_field(pid, "lstart")`.
5. `bash_call.py`: `current_call()` gives a `BashCall(session, started)` from `os.getsid(0)` and `start_time`. It raises `ProcessQueryError` when `ps` fails or the leader is gone (empty text). The caller decides.
6. `page_print.py`: `page_text`, `quote_wanted`, `next_footer`, `show_footer` and `left_out_lines` move here from `hillclimb_reads.py`.
   - The header shortens the label and the agent type to their caps with a trailing `...`. Footer commands keep the full label, because the reader types it.
   - Page 1 prints one line, `left out: <kinds> kinds, <rows> rows, <bytes> bytes; list gives each kind`. `list` keeps `left_out_lines`.
   - `quote_wanted` says the quote is from the last 2,000 characters of the body.
   - `page_text` measures the whole print in UTF-8 bytes after escaping and raises `PrintTooLarge` (a `RunStoreError`) above `PRINT_BYTES`, naming the item, the page and the size. A `ref:` part takes the same path. Nothing is printed or recorded.
7. `hillclimb_reads.py`:
   - `print_and_record` loses `prefix`. With CLAUDE_CODE_SESSION_ID set and an item that is not a `ref:`, it reads the call identity and the fresh log rows before it emits, and stops when `printed_in_call`. On `ProcessQueryError` it prints one stderr line, records nulls and does not refuse; its comment says fail-open on purpose.
   - `cmd_next`: a printed target that waits with no `--quote` (`quote is None`) prints whole. A quote with a problem, an empty one included, is a `StopError`. An accepted quote goes on to the next page. The message of an accepted quote that meets the one-page rule says the quote is recorded.
   - The module docstring says the exit codes and one page for each call. Its "a page that still needs its quote" goes.
8. `SKILL.md` line 40: "It prints one page. Run it once in each Bash call: a second page in one call is refused. Read the whole page, then get the next one with an exact quote from the last 2,000 characters of the page you just read, as one unbroken string of at least 40 characters:". After the code block: "When it refuses the quote, run `next` without `--quote` for the page again."
9. Tests:
   - `test_hillclimb_reads.py`: `run_script` starts each call in a new session; the left-out line (:353), the bad-quote reprint (:410-423) and the footer callers (:881-895) and the no-quote `next` on a waiting page (:938-940, now exit 0 and the whole page) follow the change. New: two `next` calls inside one `bash -c` with the session id set give one print row and exit 1 for the second. New: a waiting page prints again whole with exit 0, and a bad quote prints no body.
   - `test_transcript_pages.py`: a quote from the first part of a long body is refused and one from its end is accepted.
   - `test_read_run_store.py`: the `record_print` callers only.
   - `test_run_rendering.py`: the two tests that call `next_page` twice in one process patch the environment with `clear=True`, so no session id reaches them. Nothing else changes there.
10. `claude/.claude/scripts/CLAUDE.md`: owner lines for the Bash result size, the page print and its limit, the Bash call identity and the process start time.

### Success Criteria

The reprint holds the whole page at exit 0, a refused quote prints no page, the largest print is below 29,000 bytes, a second page in one call does not print, and a quote from the first part of a long page is refused.

#### Automated Verification:

- [ ] **Test-verified**: pages, quotes and the one-page rule (the unchanged cases are GREEN before the change) — `python3 tests/parallel_tests.py test_hillclimb_reads.py test_transcript_pages.py test_read_run_store.py test_run_rendering.py test_process_group.py`
- [ ] **Lint-verified**: `bash tests/lint.sh claude/.claude/scripts/lib/harness_limits.py claude/.claude/scripts/lib/transcript_pages.py claude/.claude/scripts/lib/read_run_store.py claude/.claude/scripts/lib/process_group.py claude/.claude/scripts/lib/bash_call.py claude/.claude/scripts/lib/page_print.py claude/.claude/scripts/tools/hillclimb_reads.py tests/scripts/test_hillclimb_reads.py tests/scripts/test_transcript_pages.py tests/scripts/test_read_run_store.py tests/scripts/test_run_rendering.py`
- [ ] The owner line is present: `rg -q "lib/page_print.py" claude/.claude/scripts/CLAUDE.md`
- [ ] **Agent-run**: a scratch script renders run 11da15ff8f47 from its stored `run.json` items with no discovery and no `list`, and prints numbers only: the page count (about 655), the largest complete print with its page number, below 29,000 bytes.

#### Manual Verification:

- [ ] human-only: in a scratch config folder, with CLAUDE_CODE_SESSION_ID set, two `next` calls inside one `bash -c` on a two-page run — needs a scratch run folder created outside the checkout; covered by `test_a_second_page_in_one_bash_call_is_refused` (passed in the automated run).
- [ ] human-only: on that run, in a new Bash call, a scratch script that sets `page_print.PRINT_BYTES` to 200 — needs a scratch run folder outside the checkout; covered by `test_a_page_above_the_print_limit_is_refused_by_bytes_and_not_recorded`; the item calls the `next` verb and expects exit 1, the item, page and size named, no page printed and no print row added.

**Size estimate**: 230 added and 90 removed lines of code, 90 test lines.

---

## Phase 2: Moments saved as the reader goes

### Overview

Readers save moments with quotes through a verb, `hillclimb_waste.py` saves its own, `check` requires a list for each group, and the report is built from the file.

### Changes Required:

**Files**: `claude/.claude/scripts/lib/read_run_store.py`, `claude/.claude/scripts/lib/reader_moments.py`, `claude/.claude/scripts/tools/hillclimb_reads.py`, `claude/.claude/scripts/tools/hillclimb_waste.py`, `claude/.claude/skills/hillclimb/SKILL.md`, `claude/.claude/scripts/CLAUDE.md`, `tests/scripts/test_hillclimb_reads.py`, `tests/scripts/test_hillclimb_waste.py`, `tests/scripts/test_hillclimb_skill_text.py`, `tests/scripts/test_read_run_store.py`

1. `read_run_store.py`: `read_rows(rows_file)` from the body of `read_log_rows`. The docstring says `run.json` and `reads.jsonl` hold no transcript text and `moments.jsonl` holds quotes.
2. `reader_moments.py`, errors `MomentsError(RunStoreError)`:
   - `moments_file(run_id)`. `RUN_GROUP = "run"`.
   - `parse_lines(text)`: the stdin lines as moment dicts, or a raise with the stdin line number and the expected form. Input keys: `kind`, `file`, `page`, `row`, `times`, `target`, `what`, `quote`. `record` and `group` are no input keys.
   - `load(run_id)`: strict on the three record kinds. An unknown record is a stop with the file, line and expected form.
   - `_append_new(run_id, rows)`: the one writer. It creates the file with `os.open(..., O_CREAT, 0o600)` when absent, then `append_jsonl` for each row.
   - `save(run_id, group, moments, done)`: drops a moment equal to a saved one of the same group or an earlier one in the call, then writes the rest and the done row.
   - `save_mechanical(run_id, rows)`: writes each row that equals no saved mechanical row and no earlier row of the call; returns (written, already saved).
   - `done_groups(rows)` from done rows only. `counts_by_group(rows)` from moment rows only, sorted. `kinds_text(rows)` holds the tally: for each kind, sorted, moment rows and non-harness mechanical rows apart, plus the harness total (simplify, decision 25).
   - `matches_reader_moment(rows, file, row, quote)`: moment rows whose group is not `run`; mechanical rows are ignored.
3. `hillclimb_reads.py` `cmd_moments`, in `build_reads_parser` and `VERBS`:
   - The group is in `run["groups"]` or is `run`. Stdin is read unless it is a tty. No lines and no `--done` is a stop. Nothing is saved when any line fails.
   - A reader's group: the item exists, the page belongs to that group (a stop names the right group), and the quote is an exact substring of that page's body. A short quote is fine. Each named item is rendered once.
   - Group `run`: `page` is null, and (file, row, quote) match a moment a reader's group saved. `--done` is refused.
   - The module docstring gains the verb, and its "holds no transcript text" becomes: `run.json` and `reads.jsonl` hold none, `moments.jsonl` holds quotes.
   - `--done` saves the lines given with it and refuses while the group has an unread page.
4. `cmd_next`: the group-read row of the verb table.
5. `cmd_check`: each group with no done row adds the problem line `group t1: no moments list is saved`. Right after the first line it prints:

```text
moments: <path>: t1 4, t2 0, run 2
kinds: defect 2, failed 1 (+6 mechanical), repeat 3 (+4 mechanical); harness 5
```

6. `hillclimb_waste.py`: after `scan_run` it saves one mechanical row for each moment in print order (`kind`, `harness`, the escaped printed line) through `save_mechanical`, before it prints. The report stays byte for byte the same, plus one last line `moments file: <path> (<n> new, <m> already saved)`. A failed save prints the report, names the problem on stderr and exits 1. The docstring says it saves the moments. `transcript_waste.py` stays untouched.
7. `SKILL.md`:
   - Step 2: "Each line is a moment, saved in the run's moments file as a `mechanical` row; its file, row and target stand for its quote." The rest stays.
   - Step 4 gains: "For each group it says has no moments list, ask that group's reader to save it with `SendMessage`; when the reader is gone, launch a new one on the group."
   - Reader brief, first line: "...and save the moments you find. Your only write is the `moments` command; change no other file and dispatch no agent."
   - Reader brief, after "Read every page in order": an example heredoc of `moments <run> <group> <<'MOMENTS_END'` with one JSON object per line and its eight keys, then "After each page with a moment, save it before the next page. When the last page is quoted, run `moments <run> <group> --done`, also when you found none."
   - Reader brief, the waste lines, in place of the list of today:

```text
- `repeat`: a file, search or command run again with the same result, or a fact read again that the session already had
- `search`: calls that search for what the brief or an earlier result already gave, or many calls to find one file or fact
- `oversized`: a large result read for one line, or a call that cost far more than it returned
- `unused agent`: an agent whose result nobody used, two agents on one question, a report copied on unchanged
- `rework`: a rework round, or a review or fix round that changed nothing, or only wording
- `no-change pass`: a stage, lane or agent pass that ran and changed nothing (a review with no fix, a lane whose change was dropped)
- `poll`: a poll, a sleep, a wait on work that was already done
- `failed`: a hook block, a retry, a failed approach, a blocked or failed call sent again unchanged
- `no-op rule`: a rule line the session read that changed nothing it did
- `wrong owner`: a step in the wrong owner: the main session doing work a subagent, lane or script could own, or a hop that only relays
- `mismatch`: a model or context mismatch: Opus where Sonnet would do, a poll or an agent that re-reads context to do nothing
- `stop`: a stop for the user, or a stop for a ruling the session could make itself
- `correction`: the user corrected the session, repeated an instruction, or said a message was unclear; a new request is none of these
```

   - Reader brief: "A defect's `kind` is `defect`. Use a waste kind's exact word; an event that fits a waste line takes that kind." The defect lines stay. The returned list becomes "Return only the line `group <group>: done, <count> moments`, or `group <group>: stopped at page <n>: <reason>`."
   - `## Find the moments`: "Read the moments file `check` names. Merge two lines only when they are about one event. Then add each one you see across the whole run with `moments <run> run`: `page` is null, and the file, row and quote are those of a moment in the file. A moment that is no waste kind is a `defect`." The waste list goes; one line stays: "Waste comes first. Its kinds are the waste lines of the reader brief." The lines from "Then list each other moment that went wrong" stay. "Each moment carries its transcript file, row and the quote from the moments file."
   - Report, the waste check: "Before the log, write the waste check: the moments file's path, then one line for each waste kind of the reader brief and each other kind the `kinds` line names but `defect`. Each line: the kind, its count from the `kinds` line of `check`, and up to three moments from the file with file, row and quote, or `none`. For a `mechanical` row, its line stands for the quote. Harness rows get one line with their count. On the line for corrections, each moment also names the steering line that failed, or `no steering line`."
8. Tests:
   - `test_hillclimb_reads.py`: a helper saves the done row of each group where `check` is expected to exit 0; the done text (:425-433) and the no-text state test (:1019) follow. New: `check` names a group with no done row and exits 1, also when the file holds a mechanical row. New: `moments` refuses a quote that is not on its page and saves nothing, also when an earlier line of the call is good; a good call's quote is in the file, mode 0600.
   - `test_hillclimb_waste.py`: two runs on one run id leave one mechanical row for each printed moment line; assertions on the whole stdout take the added line.
   - `test_hillclimb_skill_text.py`: the first two tests, `BRIEF_LINES_BY_KIND`, `bullets_after` and their unused constants go; `test_the_waste_step_sits_between_list_and_the_reader_launch` stays.
9. `claude/.claude/scripts/CLAUDE.md`: the moments file's owner line; the waste-command line says it saves its moments through `reader_moments`.

### Success Criteria

A group with no done row makes `check` exit 1 and name it, with mechanical rows present too; after `moments ... --done` it is gone. A quote that is not on its page saves nothing. `moments.jsonl` has mode 600 whichever command made it, and a later session reads the quotes from the path `check` prints. The `kinds` line adds up to all rows. `## Find the moments` repeats no waste kind.

#### Automated Verification:

- [ ] **Test-verified**: the verb, `check` and the waste rows (the unchanged cases are GREEN before the change) — `python3 tests/parallel_tests.py test_hillclimb_reads.py test_hillclimb_waste.py test_hillclimb_skill_text.py test_read_run_store.py`
- [ ] **Lint-verified**: `bash tests/lint.sh claude/.claude/scripts/lib/read_run_store.py claude/.claude/scripts/lib/reader_moments.py claude/.claude/scripts/tools/hillclimb_reads.py claude/.claude/scripts/tools/hillclimb_waste.py tests/scripts/test_hillclimb_reads.py tests/scripts/test_hillclimb_waste.py tests/scripts/test_hillclimb_skill_text.py tests/scripts/test_read_run_store.py`
- [ ] The owner line is present: `rg -q "lib/reader_moments.py" claude/.claude/scripts/CLAUDE.md`
- [ ] The pointer is present: `rg -q "waste lines of the reader brief" claude/.claude/skills/hillclimb/SKILL.md`
- [ ] The main list is gone, no match: `rg -n "^- many calls to find one file or fact" claude/.claude/skills/hillclimb/SKILL.md`

#### Manual Verification:

- [ ] human-only: on a scratch run (needs run state created outside the checkout; covered by `test_two_runs_on_one_run_id_save_each_printed_moment_once`), save a moment, run `hillclimb_waste.py` twice, then `check`: the second run reports 0 new, `check` prints the path, the group counts and the kinds line, and a Read of that path shows the quote.
- [x] agent-verified: `rg -i -l hillclimb opencode omp` prints nothing, so there is no ported copy to patch. — `rg -i -l hillclimb opencode omp; echo rc=$?` -> no output, rc=1

**Size estimate**: 310 added and 40 removed lines of code, 115 added and 70 removed test lines.

---

## Phase 3: Steering files and their answers

### Overview

`check` prints the toolkit steering files the run loaded and marks the long ones. The `steering` verb holds an answer for each marked file.

### Changes Required:

**Files**: `claude/.claude/scripts/lib/steering_limit.py`, `claude/.claude/scripts/lib/steering_files.py`, `claude/.claude/scripts/lib/steering_answers.py`, `claude/.claude/scripts/lib/transcript_pages.py`, `claude/.claude/scripts/lib/run_transcripts.py`, `claude/.claude/scripts/gates/claudemd_linecount.py`, `claude/.claude/scripts/tools/hillclimb_reads.py`, `claude/.claude/skills/hillclimb/SKILL.md`, `claude/.claude/scripts/CLAUDE.md`, `tests/scripts/test_hillclimb_reads.py`

1. `steering_limit.py`: `LINE_LIMIT` and `line_count(file)`, which counts newline bytes and raises `OSError`. `claudemd_linecount.py` imports both and keeps its open-failure report and its return of 0.
2. `steering_files.py`. Only a file that a row or an agent type named is mapped; no folder is listed or walked.
   - `names_in_row(record)`: attachment `instructions.files[].path`, `nested_memory.path`, the skills of `invoked_skills`, and `Base directory for this skill: <dir>` in user text blocks, never in a tool result. The marker may follow other text on its line. A skill directory gives `<dir>/SKILL.md`. The fields are `skills[].content` (text, where `Base directory for this skill: <dir>` is read), `name`, and `path`, which holds `userSettings:<name>` and is no file path (confirmed by keys, 2026-11-30, 17 of 17).
   - `agent_file(agent_type)`: `~/dotfiles/claude/.claude/agents/<name>.md` when that file exists. `run_transcripts.agent_name(agent_type)` strips the worker form.
   - `main_root_path(name)`: the main-checkout path of a loaded `.md` file, or `None`. (1) Expand `~`; a path under `~/dotfiles-<x>/` becomes the same path under `~/dotfiles/`, and `~/agent-evals-<x>/` goes to `~/agent-evals/`, as text, so no worktree is opened or read. (2) Resolve links; apply (1) again when the result lands in a worktree. (3) Keep any `.md` under `~/dotfiles/` or `~/agent-evals/` (their CLAUDE.md files included), and `~/.claude/CLAUDE*.md` directly in `~/.claude` that is no link. (4) Anything else, project repos included, is `None`, and so is a file in a git-ignored folder of `~/dotfiles/claude/.claude` (`UNTRACKED_CLAUDE_FOLDERS`: projects, plugins, skills/synced, skills/herdr, skills/tuios, skills/.trash; decision 23). A file that is gone is mapped by its text.
   - `steering_lines(files, left_out, not_opened)`, in the order of `files`: `steering files loaded: 14, 3 over 150 lines`, then `  <file>: 194 lines, OVER 150` (or `missing`, or the read error), then `git-ignored files left out: n` (always, distinct files, no paths; decision 23), then `transcripts not opened (last written before the window): n` when n > 0.
3. `transcript_pages.py`: `Rendering` gains `steering_named`, filled in `_Renderer._row` where `named_stored` is. Rows before the window count, rows after `until` do not. The positional constructions in `plain_rendering` and `render_transcript` follow.
4. `cmd_check`: its `fold` adds `rendering.steering_named`, plus the agent file of `entry["agent_type"]`; no second pass. Stale transcripts are counted with `run_rendering.is_stale`. On exit 0 only, it writes `steering.json` in one atomic write and prints the block after the kinds line. A gone item has no rendering and is skipped; a transcript that was not opened adds no agent file.
5. `steering_answers.py`: `marked_files(files)` (live count over the limit; a missing file is not marked); `parse_lines(text, marked)`, strict: it refuses an unmarked file, a line number outside 1 to the line count, `none` with lines, and no lines without `none`, and saves nothing when any line is bad; `answered(marked, answers)`: an answer whose line number is gone counts as unanswered; `save` merges and writes in one atomic write.
6. `cmd_steering` (in `build_reads_parser` and `VERBS`), stdin lines `{"file": "...", "check_lines": [12, 40], "no_op_lines": []}` or `{"file": "...", "none": true}`. No `steering.json` is a stop: run `check` first; it writes the list when it exits 0. Empty stdin prints the state again. Output: `N of M marked files answered`, then for each marked file `<file>: check lines 12, 40; no-ops 88`, `none` or `no answer`. Exit 1 when short. `0 of 0 marked files answered` exits 0.
7. `SKILL.md`:
   - `## Read the environment`, the steering line: "Take the toolkit steering files from the list `check` prints. For each file marked over 150 lines, list the lines a check or a reviewer rule could hold, and the no-ops. Save them with `hillclimb_reads.py steering <run>`, one JSON line per file on stdin: `{"file": ..., "check_lines": [...], "no_op_lines": [...]}`, or `{"file": ..., "none": true}`. It exits 1 until each marked file has an answer."
   - `## Report`, first lines: "The first line is the first line that `check` printed, unchanged. Under it goes the first line that `steering` printed, unchanged, then one line for each marked file: the file, the lines a check or reviewer rule could hold and the no-ops, or `none`. A report with no such line, or with N short of M, says it is incomplete and queues nothing." The sentence about a `check` that exited 1 stays.
8. Test, in `test_hillclimb_reads.py`: a run under a temporary HOME whose transcript names a toolkit skill, `~/dotfiles/CLAUDE.md` through a `~/dotfiles-x/` path and a project repo's CLAUDE.md. `check` prints the first two with counts, marks the one over 150 lines and leaves the third out. `steering` exits 1 with no answer, refuses a line past the end, then exits 0. `test_claudemd_linecount.py` stays as it is.
9. `claude/.claude/scripts/CLAUDE.md`: owner lines for the steering line limit and count, the steering files of a run, and their answers.

### Success Criteria

`check` at exit 0 lists each toolkit steering file the run loaded with its line count and marks each over 150; at exit 1 it lists none. `steering` exits 1 until each marked file has an answer, and the report rule makes a missing line an incomplete report.

#### Automated Verification:

- [ ] **Test-verified**: the list, the mark and the answers (the unchanged cases are GREEN before the change) — `python3 tests/parallel_tests.py test_hillclimb_reads.py test_claudemd_linecount.py test_transcript_pages.py test_run_rendering.py test_run_transcripts.py`
- [ ] **Lint-verified**: `bash tests/lint.sh claude/.claude/scripts/lib/steering_limit.py claude/.claude/scripts/lib/steering_files.py claude/.claude/scripts/lib/steering_answers.py claude/.claude/scripts/lib/transcript_pages.py claude/.claude/scripts/lib/run_transcripts.py claude/.claude/scripts/gates/claudemd_linecount.py claude/.claude/scripts/tools/hillclimb_reads.py tests/scripts/test_hillclimb_reads.py`
- [ ] The owner line is present: `rg -q "lib/steering_files.py" claude/.claude/scripts/CLAUDE.md`

#### Manual Verification:

- [ ] **Agent-run**: on a small one-ticket session of this machine, after a run with every page read by at most 6 readers: `check` exits 0 and prints the list; a marked file then makes `steering` exit 1 until answered.

**Size estimate**: 340 added and 20 removed lines of code, 85 test lines.

---

## Phase 4: Queue template line

### Overview

The queue template asks for a check that shows the result.

### Changes Required:

**Files**: `claude/.claude/skills/hillclimb/SKILL.md`

1. In the heredoc of `## Queue`, the line under `## Done when` becomes `<a command or a file read that shows the result; name a test only for a bug that loses work, writes a wrong record, crashes or ships a defect unseen>`.

### Success Criteria

The template asks for a command or a file read and limits a test to the named bugs.

#### Automated Verification:

- [ ] The line is present: `rg -q "a command or a file read that shows the result; name a test only for a bug that loses work, writes a wrong record, crashes or ships a defect unseen" claude/.claude/skills/hillclimb/SKILL.md`
- [ ] The old line is gone, no match: `rg -n "the check that fails before and passes after" claude/.claude/skills/hillclimb/SKILL.md`

#### Manual Verification:

- [ ] N/A: one template line, checked by the search above and by the meter runs after `/code`.

**Size estimate**: 1 skill line.

---

## Phase 5: Close pass

### Overview

`/close-branch` over the whole branch diff.

### Success Criteria

quality checks green; every reviewer finding fixed, shown wrong, or (an ask that changes a ticket AC) put to the owner; the fix-diff gate passed; every acceptance criterion mapped to a test or explicitly retired; concentration counts stated; recap and smoke-test checklist delivered.

#### Automated Verification:

- [ ] **Test-verified**: the touched test files pass — `python3 tests/parallel_tests.py test_hillclimb_reads.py test_hillclimb_waste.py test_hillclimb_skill_text.py test_transcript_pages.py test_read_run_store.py test_run_rendering.py test_process_group.py test_claudemd_linecount.py test_run_transcripts.py`
- [ ] **CI-verified**: the GitHub script-tests run on the final pushed hash is green.
- [ ] **Agent-run**: every reviewer finding is fixed, shown wrong, or put to the owner; the fix-diff gate passed; every acceptance criterion maps to a test or is retired; concentration counts are stated; the recap is delivered.

#### Manual Verification:

- [ ] N/A: `/verify-branch` runs the branch-end checks.

## After `/code` (the lane session)

1. Change notes: `python3 ~/agent-evals/bin/build_changes.py new ... --root <worktree>/docs/changes`, one for each behavior change.
2. Meter: draft the scenarios in `bin/rule_meter_scenarios.json` in the lane's own agent-evals worktree off origin/bench-base: one for each of the two report rules (one line per waste kind; one line per marked steering file) and one for the template line of ticket AC10, which reuses an existing HC export and fixture. Final SKILL lines are copied word for word. Both arms run, plus HC16 and HC17 on the shipped text, at the smallest count METHOD.md allows, then `bench_base_push.py --root <worktree>`. The moved brief lines go to agent-evals-c3 with their exact text when the meter cannot run readers.

## Testing Strategy

Module rules are tested in the module or through the command a caller runs. Real-run proof is the Agent-run items.

## Out of Scope

Old-run markers; a lower PAGE_BYTES; a test of each tool result for a whole page; a machine with BASH_MAX_OUTPUT_LENGTH below 30,000; the macOS check of the POSIX session; a kind list in a script; a verb that prints moments; a pruner of run folders; shortening SKILL.md.

## References

- `00-ticket.md`, `02-research.md`, `03-decisions.md`
- Base commit: 3801f8197

## Plan Deviations

- 2026-11-30, ruling by session agent-evals-c3: Ticket #8 (AC8) is reworded to "each toolkit steering file the run loaded, git-ignored folders of claude/.claude left out", because those folders hold private memory or text a tool generates (decision 23).
- 2026-11-30, lane session (names only, no criterion): `tests/duplicate_code.py` failed the GitHub run of 77a99b6ca on names that other scripts already define. Renamed: `reader_moments.load` to `load_moments`, `parse_lines` to `parse_moment_lines`, `save` to `save_group`; `read_run_store.read_rows` to `read_state_rows`; `steering_answers.parse_lines` to `parse_answer_lines`, `read_answers` to `read_steering_answers`, `save` to `save_answers`; `hillclimb_reads.saved_text` to `saved_moments_text`.
