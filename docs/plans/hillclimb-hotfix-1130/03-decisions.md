# Design Decisions — hillclimb-hotfix-1130

> Research: ./02-research.md
> Status: 19/19 resolved

Depth: DEEP, backend only (four phases, scripts and one skill file).

## Queue

- [x] P1. Research questions not leak-checked: ruled by agent-evals-c3
- [x] D1. Print size limit — from backend-architect
- [x] D2. Second page print in one Bash call — from backend-architect
- [x] D3. Reprints and a refused quote — from backend-architect
- [x] D4. The last part of a page — from backend-architect
- [x] D5. Moments file and verb — from backend-architect
- [x] D6. Report from the file — from backend-architect
- [x] D7. Waste kinds, one owner — from backend-architect
- [x] D8. Steering files a run loaded — from backend-architect
- [x] Q1. ⚠ Quotes in the moments file; answered by agent-evals-c3
- [x] Q2. ⚠ Meter for reworded lines; answered by agent-evals-c3
- [x] Q3. ⚠ Finished runs under the new checks; answered by agent-evals-c3
- [x] Q4. ⚠ AC9 held by a verb; answered by agent-evals-c3
- [x] Q5. ⚠ AC7 cut of the main waste list; answered by agent-evals-c3
- [x] N1. Moments the main session adds (group `run`); ruled by agent-evals-c3
- [x] G1-G9. Design gaps of the full plan, ruled by the lane session (G3 and G9 widen); G7 by agent-evals-c3; G10 by the lane session

## Conduct (every reviewer, coder and verifier brief carries these)

- Lane `bench/hillclimb-recall` holds a sealed planted fixture that grades this work. Never look at its branch, worktree, transcripts or `proposals/` registration.
- Never walk, glob or search `~/.claude/projects`. Never run `hillclimb_reads.py list` on session 74021271. `check` on runs 2969aa165e38 and 0622b7786b16 discovers lanes of that session again: do not run it there.
- Never read or copy the user's words into a file.

## Resolved

Every ruling below was made by agent-evals-c3 on 2026-11-30 (a session, not the user). D1 to D8 are this lane's picks from the architect's brief, accepted by that session on the same day. None cuts a criterion.

### 1. P1 Leak check
- **Choice:** skip the leak check and research the questions as written. The permission system denied the dispatch of `spec-leak-check`, reason "Destructive or Unwanted Actions". It did not run, and nobody did its job in another form.
- **Reasoning:** agent-evals-c3 ruled so on 2026-11-30; the user can overrule.
- **Alternatives rejected:** running the agent from the main session: it routes around the denial.
- **Trade-off accepted:** the research questions were not checked for leaked intent. The final report says so.

### 2. D1 Print size limit
- **Choice:** keep PAGE_CHARS and PAGE_BYTES. The 30,000-byte limit is a constant of `lib/harness_limits.py`. Label, agent type and left-out lines are capped or summed in the print. A print above the limit less a margin is a loud stop.
- **Reasoning:** the limit was measured as 30,000 UTF-8 bytes. The largest print of run 11da15ff8f47 is 25,653 bytes now; the worst case the code permits is about 28,600.
- **Alternatives rejected:** a lower PAGE_BYTES: every stored run re-pages, and the left-out lines stay unbounded.
- **Trade-off accepted:** a machine that sets `BASH_MAX_OUTPUT_LENGTH` below 30,000 is not covered.

### 3. D2 Second page print in one call
- **Choice:** the print row records the POSIX session id and its leader's start time. A second page print (`next`, or `show` of a page) in one Bash call prints no page and exits 1, only when CLAUDE_CODE_SESSION_ID is set. A failed look-up prints a stderr line and does not refuse. No NOT_WHOLE check of tool results.
- **Reasoning:** each Bash call has its own POSIX session, measured, also in pipes and subshells. D1, D3 and D4 close the known paths.
- **Alternatives rejected:** session id or a time gap: readers share one session id and run in parallel, so good readers are blocked. A NOT_WHOLE check: it re-opens finished runs.
- **Trade-off accepted:** macOS is unchecked. Two prints started in parallel inside one call are not caught.

### 4. D3 Reprints and a refused quote
- **Choice:** a plain `next` on a page that waits for a quote prints it whole and exits 0. A refused or empty quote prints the reason and no page, and exits 1.
- **Reasoning:** the harness cuts the output of a failed call to its head and tail, so a page printed with exit 1 does not reach the reader whole. A takeover reader's first plain `next` gives the whole page.
- **Alternatives rejected:** reprint whole with exit 0 on a bad quote: the refusal is easy to miss and the tokens repeat.
- **Trade-off accepted:** one more call after a refused quote.

### 5. D4 The last part of a page
- **Choice:** the quote lies wholly in the last 2,000 characters of the body; a shorter body counts whole. Tested in `check_quote`, so `next` and `quote` both get it. Recorded quotes keep counting.
- **Reasoning:** the harness preview holds the first 2 KB of a stored result.
- **Alternatives rejected:** last line or last K lines: one line can be 20,000 characters.
- **Trade-off accepted:** a body under about 4,000 characters can overlap the preview; such a page is never stored.

### 6. D5 Moments file and verb
- **Choice:** `moments.jsonl` in the run folder, owned by a new module `lib/reader_moments.py`. Verb `moments <run> <group>` reads JSON lines on stdin; `--done` writes the group's done row. Each row has a `kind` field. `check` names each group with no done row. Exact duplicates drop on save. The quote must be on the page named. `next` on a read group with no list says to save it.
- **Reasoning:** quoting in JSON is exact and a bad line fails with its line number.
- **Alternatives rejected:** rows in `reads.jsonl`: it promises no text and has a strict grammar. A pipe line: quotes hold pipes. Any saved moment as the completion test: a half-saved group passes.
- **Trade-off accepted:** each save renders the item once.

### 7. D6 Report from the file
- **Choice:** `check` prints the moments file's path and per-group counts; the report reads the file with Read.
- **Reasoning:** the file is no transcript, so the main session may open it.
- **Alternatives rejected:** a print verb: it needs paging under the byte limit.
- **Trade-off accepted:** main reads JSON lines.

### 8. D7 Waste kinds, one owner
- **Choice:** the reader brief owns the kinds. The script stores `kind` as non-empty text and holds no list.
- **Reasoning:** AC7 wants one copy.
- **Alternatives rejected:** a kind table in a script: a second owner.
- **Trade-off accepted:** a misspelled kind is stored.

### 9. D8 Steering files a run loaded
- **Choice:** collected during the page pass of `check` from attachment rows `instructions.files[].path`, `nested_memory.path`, `invoked_skills`, the `Base directory for this skill:` text and the agent types, mapped to the toolkit roots (`~/dotfiles/claude/.claude/`, `~/agent-evals/`), worktree copies included. Live lines are counted at check time with one constant and one line count that the gate and `check` share. The list prints after the first line, only when `check` exits 0.
- **Reasoning:** the row shapes were counted in run 11da15ff8f47, labels only.
- **Alternatives rejected:** a second read of the transcripts; listing the toolkit folder, which is not the loaded set.
- **Trade-off accepted:** a transcript last written before the window is not opened, and the output says so.

### 10. Q1 Quotes in the moments file
- **Choice:** quotes are stored. The file has mode 0600, is pruned with its run folder and is never committed. Text that promises no transcript text in that state is corrected.
- **Reasoning:** ruled by agent-evals-c3 on 2026-11-30.
- **Alternatives rejected:** a paraphrase for the user-correction kind: it narrows AC5.
- **Trade-off accepted:** the user's words are in a machine-local state file that the tool writes at run time. The lane itself still copies none.

### 11. Q2 Meter
- **Choice:** (a) a line that only names a verb, a flag or a refusal the script enforces needs no run; (b) the two report rules (one line per waste kind with count and up to three moments; one line per marked steering file) each need on and off runs, and HC16 and HC17 run on the shipped text; (c) kinds moved into the brief: if the meter cannot run readers, `unmeasured` says so and the report names the exact lines, which agent-evals-c3 puts to the user before it ships. No anchor row is needed when no hillclimb block is named in `docs/rule-anchors.md`.
- **Reasoning:** ruled by agent-evals-c3 on 2026-11-30; METHOD.md lets no session waive a run.
- **Scenarios (agent-evals-c3 with agent-evals-06, 2026-11-30):** this lane drafts both scenarios of (b) in `bin/rule_meter_scenarios.json`, in its own agent-evals worktree off origin/bench-base, never the shared checkout, and pushes with `bench_base_push.py --root <worktree>`. It writes them after `/code` settles the SKILL.md text and copies the final lines word for word. Both arms run before the report, at the smallest run count METHOD.md allows. If `proposals/` is on bench-base, its recall-lane registration is never opened.
- **Alternatives rejected:** a waiver.
- **Trade-off accepted:** the branch waits on the runs before it ships.

### 12. Q3 Finished runs
- **Choice:** no run.json marker and no old-run code. `check` names each group with no list.
- **Reasoning:** ruled by agent-evals-c3 on 2026-11-30.
- **Alternatives rejected:** a marker.
- **Trade-off accepted:** older runs re-check as INCOMPLETE.

### 13. Q4 AC9 held by a verb
- **Choice:** a verb reads one answer per marked file: the file, then the lines a check or reviewer rule holds and the no-ops, or `none`. It refuses a line number the file does not have, exits 1 naming each marked file with no answer, and prints `N of N marked files answered`. The report carries that line unchanged under the check line. No line, or N short: the report is incomplete and queues nothing. The page verdict of `check` stays as it is.
- **Reasoning:** ruled by agent-evals-c3 on 2026-11-30; a skill rule alone is the defect the item records.
- **Alternatives rejected:** a skill rule only.
- **Trade-off accepted:** one more verb and state file.

### 14. Q5 The cut of the main waste list
- **Choice:** the kinds the brief lacks move there, then the main list is cut. Main keeps the pointer to the brief's kinds and "add each one you see across the whole run", for what no single group can see (wrong owner, two agents on one question, a pass that changed nothing).
- **Reasoning:** ruled by agent-evals-c3 on 2026-11-30.
- **Alternatives rejected:** a cut with no move: it loses kinds.
- **Trade-off accepted:** the moved lines may be unmeasured (Q2 c).

### 15. N1 Moments the main session adds
- **Choice:** they go through the `moments` verb under the group name `run`. Main has no page open, so such a row takes its file, row and a quote already in the file from a reader's moment.
- **Reasoning:** ruled by agent-evals-c3 on 2026-11-30: the list in the file is then full and survives /compact.
- **Alternatives rejected:** main's moments only in the report.
- **Trade-off accepted:** a `run` quote is checked against the file, not a page.

### 16. G1, G2, G4, G5, G6, G8 Small gaps of the full plan
- **Choice:** G1 `--done` refuses while the group has an unread page. G2 each waste line of the brief has a short label, which is `kind`. G4 no pruner is built: no toolkit script prunes a run folder, and the file goes when the folder goes. G5 rows after `until` name no steering file. G6 `check` writes `steering.json` when it exits 0. G8 the `invoked_skills` field names are confirmed by keys only before the reader is written.
- **Reasoning:** the architect's calls, taken by this lane on 2026-11-30 under agent-evals-c3's order to go on.
- **Alternatives rejected:** G1 leave it to `check`. G6 rerun discovery in `steering`: its list could differ.
- **Trade-off accepted:** every waste line of the brief changes (Q2 c).

### 17. G3, G9 Gaps that bear on a criterion
- **Choice:** G3 `hillclimb_waste.py` saves each moment it prints in `moments.jsonl` as a `mechanical` row (kind, harness flag, the printed line), so the full list is in that one file; the file, rows and target of the line stand for its quote, as the skill says today. A second run saves no equal row again. G9 the roots of D8 widen: every `.md` of `~/dotfiles` (worktree copies included) that the run loaded, so `~/dotfiles/CLAUDE.md` and `docs/toolkit-script-rules.md`, and `~/.claude/CLAUDE*.md` files that are no link.
- **Reasoning:** AC6 wants the full list in the file; AC8 wants each toolkit steering file. Ruled by this lane on 2026-11-30: each choice keeps the criterion whole.
- **Alternatives rejected:** G3 the report names a second command for the mechanical list: the file then holds half. G9 only `claude/.claude` and agent-evals.
- **Trade-off accepted:** `hillclimb_waste.py` writes a file.

### 18. G7 Meter for the AC10 template line
- **Choice:** a third scenario, on and off runs whose arms write queue files. It reuses an existing HC export and fixture, at the smallest run count METHOD.md allows. G3 and G9 are accepted, with AC8's roots also covering `~/agent-evals/CLAUDE.md` and the skills and agents that ran; a `docs/` file counts only when a load row names it.
- **Reasoning:** ruled by agent-evals-c3 on 2026-11-30: `unmeasured` is for a rule the meter cannot grade, and this one it can.
- **Alternatives rejected:** HC16 and HC17 only, the line reported as unmeasured.
- **Trade-off accepted:** more runs before the report.

### 19. G10 A `kinds` line in `check`
- **Choice:** `check` prints one line with the count of each kind, readers' and mechanical moments apart, under the moments path line. It gives AC6 its counts.
- **Reasoning:** the architect's call, taken by this lane on 2026-11-30: a hand count over hundreds of rows is likely wrong.
- **Alternatives rejected:** the main session counts the rows.
- **Trade-off accepted:** the count holds a mechanical repeat that the main session judges needed.

### 20. Plan review round 1 (four gaps)
- **Choice:** (1) `test_run_rendering.py` is a Phase 1 file: two tests clear the environment. (2) :938-940 of `test_hillclimb_reads.py` follows the reprint rule. (3) `PrintTooLarge` (AC19) gets a Manual-verified scratch check. (4) The report has a line for every kind of the `kinds` line but `defect`; an event that fits a waste line takes that kind.
- **Decided by:** lane session, 2026-11-30, under the standing ruling of agent-evals-c3; no criterion is cut. The text was written by the lane session, not the architect: each is a file list, a check or one sentence.

### 21. Cap-reached review of Phase 1
- **Choice:** (1) The test of a page above the print limit runs one refused pass with `PRINT_BYTES` at 1 and compares the byte size it reports with the UTF-8 length of the same page printed with no limit. (2) Five assertions on a message's wording are deleted from `test_hillclimb_reads.py`, and `_and_said_so` leaves one test name. (3) `test_a_ref_print_does_not_block_the_page_that_follows_in_one_bash_call` and `test_a_call_that_cannot_be_identified_still_prints_and_records_no_call` are deleted; the code stays. (4) `BASH_RESULT_BYTES` stays at 30,000.
- **Reasoning:** the toolkit script rules bar tests of a message's wording and tests the plan does not name; the spec settles 30,000.
- **Later removal:** the review loop added two more tests, `test_a_repeat_part_and_a_page_in_one_bash_call_both_print` and `test_a_long_label_and_agent_type_are_capped_in_the_header_but_not_in_the_show_footer`; both were removed under the same ruling ("add no other test"), 2026-11-30. The code stays.
- **Decided by:** session agent-evals-c3, 2026-11-30 (cap-reached review of Phase 1: two findings fixed as worded, five wording assertions and two unnamed tests deleted, `BASH_RESULT_BYTES` = 30,000 confirmed as settled by the spec).

### 22. Cap-reached review of Phase 2
- **Choice:** (1) The one remaining docs finding is accepted as worded: lines 102 and 115 of the 2026-11-29 hillclimb change note are edited. (2) The helpers `piped_stdin_text` and `split_new` in `lib/script_utils.py` and the `saved_handback.py` call stay. (3) The main session ran test_handback.py, test_hillclimb_reads.py, test_hillclimb_waste.py, test_hillclimb_skill_text.py and test_read_run_store.py on this tree: 333 tests, 0 failed. Both Manual Verification items of Phase 2 were run and passed by the main session. (4) Size: about 440 code lines against an estimate of 350, under twice.
- **Reasoning:** the change note's present-tense claims were false after the diff; the helpers are shared owners already used by callers.
- **Decided by:** session agent-evals-c3, 2026-11-30 (cap-reached review of Phase 2; add no test).

### 23. Cap-reached review of Phase 3
- **Choice:** (1) AC8 is reworded to "each toolkit steering file the run loaded, git-ignored folders of claude/.claude left out". The folders are projects, plugins, skills/synced, skills/herdr, skills/tuios and skills/.trash. `check` prints one count of the loaded files it left out this way, with no paths. (2) `test_steering_refuses_a_partial_or_malformed_answer_and_saves_nothing` stays, with its wording assertion replaced by `assertNotIn("Traceback", ...)`. `test_check_leaves_out_untracked_claude_folders_and_maps_a_worktree_file_to_the_main_checkout` and `test_check_lists_the_agent_file_of_an_opened_transcript` are deleted; the code stays. (3) The docstring of `_is_untracked_claude_folder` names `UNTRACKED_CLAUDE_FOLDERS`. (4) `SKILL_BASE_MARKER` in `script_utils.py` and `fork_review.py` and the `read_run_store.py` docstring stay; test_fork_review_gate.py passes (40 tests).
- **Reasoning:** those folders hold private memory, or text a tool generates that no toolkit edit can change. The code fork had marked the first three accepted with no ruling, and a late repair added the last three with no ask.
- **Decided by:** session agent-evals-c3, 2026-11-30 (its reword of AC8; criteria owner `session`).

## Direction & Constraints

- Criteria walk, 2026-11-30 (lane session, from facts, nothing cut): (1) groups never change under `list --run`; `page_groups.add_groups` keeps each group and only adds new ones, so saved moments stay valid and a new group needs its own list. (2) Two readers that save at once lose nothing: `append_jsonl` writes each row as one O_APPEND write. (3) A steering file's line count is the live one (D8); the report adds no flag for a file changed since the run. Coverage: 12 mapped, 0 fixed of 12; 7 manual only with reasons.
### Measured on 2026-11-30
- Stored-result limit of the harness (2.1.332): 30,000 UTF-8 bytes, measured by the architect with generated text. A failed call shows its head and tail, about 5,000 characters each. `docs/plans/hillclimb-reads-1129` says characters; measured as bytes.
- Run 11da15ff8f47, rendered by code of this branch with no discovery: 655 pages now (993 before the waste lane's cuts), largest print 25,653 bytes (body 24,029, 29 left-out lines of 1,348 bytes), largest overhead of a print 1,624 bytes, no print of 29,000 bytes or more. No item of that run names the recall lane.
- Steering loads in run 11da15ff8f47 (labels and counts only): `attachment` type `instructions` with `files[].path` (106 rows, 211 paths), type `nested_memory` with `path` (35), type `invoked_skills` (17 skill texts), `Base directory for this skill:` in user text (17). Agent names are in `agent_type`.
- Each Bash call has its own POSIX session (`os.getsid(0)`), also in a pipe, a subshell and a nested `bash -c`. macOS is unchecked.
- `docs/rule-anchors.md` names no hillclimb block (architect's search).
- `T/test_hillclimb_reads.py:410-423` (bad quote reprints with exit 1) and `T/test_hillclimb_skill_text.py` (`BRIEF_LINES_BY_KIND`) assert what changes; both change with the code.

Phase 3 Agent-run result, 2026-11-30: run d3b1d5ec36a3 over one LED-97 ticket session (2 pages, 1 reader). `check` before reading: exit 1, no steering list. After both pages were quoted and the moments list saved: exit 0, one file listed (49 lines, none over 150); the project's own CLAUDE.md is not listed. The marked-file half ran on a made-up transcript that names the live `hillclimb/SKILL.md`, because a search for a real session that loaded a file over 150 lines was denied by the permission classifier: `check` exit 0 and "OVER 150", `steering` exit 1 with no answer, exit 0 after the answer.

## 24. Close pass rulings

Ruled by session agent-evals-c3, 2026-11-30.

- SKILL.md's reader brief gains "read each listed page with `show` before `--done`" for a reader that takes over a group whose pages were all quoted. No meter scenario of its own; it is listed as unmeasured.
- One test change: the `instructions` row of the steering test names a file that must be listed, so a dropped `instructions` row fails it. The other 11 test-intent findings are rejected.
- The Phase 3 marked-file half ran on a made-up transcript; on a real one it is needs-manual.
- The three ALLOWED_HITS entries stay: the steering list must name those install paths.
- `/refactor simplify` runs on the added lines; opt-in picks go to agent-evals-c3.
- No plan folder is untracked in this branch.
- Log, 2026-11-30: the 11 other test-intent findings (of 12) were rejected and are logged skipped, per ruling of agent-evals-c3. The two accepted changes (SKILL.md replacement-reader sentence, unmeasured; `instructions` row of the steering test names a file that must be listed) were applied by the code run. The main session ran test_hillclimb_reads.py and test_hillclimb_skill_text.py: exit 0; lint exit 0; tests/duplicate_code.py exit 0.

## 25. Simplify pass

Ruled by session agent-evals-c3, 2026-11-30.

- All three complexity findings are fixed in one coder pass: one JSON-lines generator in `read_run_store.py`; the kind tally in `kinds_text`; `map_name` returns a Path or None.
- The error names the bad line. Which of two bad lines comes first is free.
- `spec.md` Phase 2 step 2 is reworded to the tally in `kinds_text`. No new test.
