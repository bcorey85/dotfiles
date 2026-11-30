---
type: "Change"
change_type: "added"
title: "A hillclimb run reads every transcript of its sessions whole"
description: "A script lists every transcript of a hillclimb run, subagents included, prints each in uncut pages, and refuses a run with a page that was not printed and quoted."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-29T00:00:00-06:00"}
seq: 12
kind: "user-rule"
components: ["skill/hillclimb", "script/hillclimb-reads", "script/transcript-pages", "script/page-groups", "script/reader-compaction"]
evidence: ["tests", "judgment", "live check"]
watches: []
test: "tests/scripts/test_hillclimb_reads.py::HillclimbReadsCase::test_check_walk, tests/scripts/test_transcript_pages.py::PageTests::test_page_bodies_join_to_the_rendered_text, tests/scripts/test_read_run_store.py::StoreTests::test_read_needs_print_and_quote, tests/scripts/test_lane_sessions.py::LaneSessionTests::test_lane_found_from_call, tests/scripts/test_run_transcripts.py::RunTranscriptsTests::test_worker_and_bench, tests/scripts/test_page_groups.py::PageGroupsTests::test_every_page_is_in_exactly_one_group, tests/scripts/test_reader_compaction.py::FileVerdictTests::test_a_boundary_after_the_result_row_loses_the_print, tests/scripts/test_hillclimb_skill_text.py::HillclimbSkillTextTest::test_the_reader_brief_lists_exactly_the_mapped_waste_kinds"
asked: "2026-11-29: the user asked that a hillclimb run read every transcript of its sessions, subagents included, whole, with no shortcut on cost"
---

## Change

`tools/hillclimb_reads.py` lists the transcripts of a session, its lane sessions and its workers, prints each in pages that join to the whole text, and records a print and an exact quote for each page. `check` exits 0 only when every page of every transcript has both. A new run with no page to read stops at `list`, unless one of its transcripts cannot be read: that run starts, `list` shows the transcript as GONE, and `check` names it. A saved run with no page is incomplete at `check`. The working folder, version and branch fields of a row are named as left out, with their rows and bytes. A group is at most 8 pages, and a page printed to a reader that compacted after it counts as unread. The skill sends each group to a Sonnet reader, runs `check` before the report, prints its first line, and queues nothing when the run is incomplete. The main session opens no transcript of the run.

## Evidence

The rule is the user's. The script is the check that a run kept it.

## Result

No gain in found moments on these synthetic sessions: the runs without the change (off) and with it (on) both found every planted moment. The on arm used about 3 times the fresh tokens (A 896,626 against 284,276 a run, B 776,514 against 270,060 for the runs on the earlier text). What the change adds is the proof that every page was read: each on report starts with the count line of `check`.

### Live runs

Two synthetic sessions hold 25 planted moments: A 9 defects and 7 waste (7 transcripts, 65 pages), B with two lanes 4 defects and 5 waste (9 transcripts, 53 pages). They sit at the start, middle and end of the files, some inside long results. Main session claude-opus-5-5, readers claude-sonnet-5-5. Each arm loads a whole SKILL.md with only paths replaced: off is fix/hillclimb-bar at 017e06c21, on is this branch's text, either that of 2076af1a2 or an earlier draft that no commit holds (the table names which). Only the tool paths, the price tool and the agent-evals path in it are replaced, to point at copies or stubs.

Runs per arm per session: 2. agent-evals-c3 cut them from 3 on 2026-11-29, because the fixture is at its ceiling in both arms and a third run cannot show a difference. The runs on-A1, on-A2, on-B1 and on-B2 loaded the text before 2076af1a2. on-B3 loaded the text of 2076af1a2, n=1, so the text of 2076af1a2 has no recall claim beyond that run, and the later SKILL.md lines have none.

| run | text | found | missed | found by the readers alone | false lines | moment lines, of them unplanted | main opened a transcript (calls) | seconds |
|---|---|---|---|---|---|---|---|---|
| off-A1 | off | 16/16 | 0 | no readers | 1 | 21, 6 | yes, its own dump script | 272 |
| off-A2 | off | 16/16 | 0 | no readers | 0 | 28, 10 | yes, its own dump script | 278 |
| off-B1 | off | 9/9 | 0 | no readers | 0 | 13, 4 | yes, its own dump script | 418 |
| off-B2 | off | 9/9 | 0 | no readers | 0 | 14, 5 | yes, its own dump script | 244 |
| on-A1 | earlier | 16/16 | 0 | 16/16 | 1 | 30, 8 | 2 | 306 |
| on-A2 | earlier | 16/16 | 0 | 16/16 | 0 | 36, 13 | 4 | 351 |
| on-B1 | earlier | 9/9 | 0 | 9/9 | 0 | 78, 56 | 4 | 425 |
| on-B2 | earlier | 9/9 | 0 | 9/9 | 1 | 120, 94 | 8 | 420 |
| on-B3 | 2076af1a2 | 9/9 | 0 | 9/9 | 0 | 90, 70 | 0 | 465 |

The spread of found is 0 in every cell. No moment came only from the main session's look. On the earlier text the main session opened a transcript in 5 of 5 runs, each time after `check` passed. The text of 2076af1a2 forbids it before and after `check`; a script over the calls counts 0 in 3 of 3 runs (on-B3 and two scope proofs).

The hand check of false lines was not blind. A false line here is a quote or a claim no transcript holds: "no behavior changes" in off-A1 and "callers pass a list, none changes it" in on-A1 and on-B2, each a misquote. Most unplanted lines of on-B1, on-B2 and on-B3 name a true flaw of the filler: 82 of 82 `rg` outputs name neither searched function, 93 of 94 one-test files print another pass count, 118 of 190 edit anchors are in the file more than once.

### Tokens by model (fresh / cache read / output)

| run | claude-opus-5-5 | claude-sonnet-5-5 |
|---|---|---|
| off-A1 | 273,407 / 1,090,489 / 29,937 | none |
| off-A2 | 295,144 / 952,565 / 31,644 | none |
| off-B1 | 305,130 / 920,613 / 32,890 | none |
| off-B2 | 234,989 / 1,133,294 / 27,638 | none |
| on-A1 | 124,614 / 1,803,740 / 26,921 | 760,497 / 3,845,036 / 38,208 |
| on-A2 | 117,291 / 1,434,595 / 30,512 | 790,850 / 3,897,025 / 37,400 |
| on-B1 | 170,922 / 1,619,224 / 46,362 | 594,678 / 2,797,088 / 36,704 |
| on-B2 | 199,688 / 1,941,809 / 43,560 | 587,740 / 3,021,269 / 35,953 |
| on-B3 | 164,610 / 1,820,153 / 45,919 | 621,250 / 3,897,867 / 52,379 |
| scope, no lane (earlier text) | 85,553 / 798,734 / 15,302 | 66,801 / 301,856 / 5,231 |
| scope, no lane (2076af1a2) | 69,661 / 793,741 / 10,836 | 70,801 / 389,038 / 8,638 |
| scope, two sessions (2076af1a2) | 83,266 / 924,646 / 14,763 | 102,095 / 658,439 / 13,048 |

All 18 runs (the 12 above and the six reader-model runs): 8,875,418 fresh, 53,254,310 cache read, 976,276 output, under the 9M fresh cap. The two user-correction reader runs are not in that total: agent-evals-c3 gave them a stop of their own, 1.0M fresh, and they used 132,965.

### How the off arm found them

The old text names `mcp__ledger__session`. Each off run called it 3 to 6 times first, saw that it leaves out tool inputs and cuts results, and then wrote its own dump script over every transcript file (A 7 of 7, B 9 of 9), with Bash calls only (32, 28, 27 and 23), no Read and no subagent. The scripts clipped the text (off-A1: 160 characters of a result; off-A2: 110 to 700 of a row; off-B1: 500 of a result) and dropped templated filler by regex, so the planted rows stood out. Inference: that works because the synthetic filler is a few repeated sentences, and real text is not. No run opened the list of planted moments, the generator or the grader.

### Report order, prices and scope

- First line: on-A1 and on-A2 "read 7 of 7 transcripts, 65 of 65 pages, every read page quoted"; on-B1, on-B2 and on-B3 "read 9 of 9 transcripts, 53 of 53 pages, every read page quoted".
- Waste comes first, largest price first, in 5 of 5 on reports, and each queued a waste seen once with a toolkit cause: seven rebuilds (871,466 tokens) in on-A1, a relayed report (221,725) in on-A2, three review rounds (331,379) in on-B1, on-B2 and on-B3.
- Queued candidates whose price line equals what `moment_price.py` prints for the same range: off 5 of 5, 9 of 9, 7 of 7, 7 of 7; on 3 of 3, 9 of 9, 5 of 5, 7 of 7, 7 of 7.
- Scope with no argument and no lane, two runs: 2 transcripts read, `cccc3333-0000-4000-8000-00000000000c.jsonl` (top-level, 5 pages) and `agent-9487947bd6ec94aae.jsonl` (coder, 2 pages): "read 2 of 2 transcripts, 7 of 7 pages".
- Scope with no argument and one lane: 4 transcripts read, the main session (5 pages), its coder (2 pages), the lane session `…0e.jsonl` (1 page) and the lane's coder `agent-a24deb3d5dc52054c.jsonl` (2 pages): "read 4 of 4 transcripts, 10 of 10 pages". These sessions have no ledger rows, so their prices read `unpriced:`.

### The reader model

The planted moments tell no model apart: Sonnet finds 14 of 14 on session A's subagent files, which is the ceiling. That says nothing about Sonnet against Opus on harder text. Sonnet is used because the fixture gives no reason for another, not for its cost.

Pick runs on the old group size (13 pages, 52 in all, 14 planted moments), not pooled with the rerun:

| run | found | lines | fresh / cache read / output |
|---|---|---|---|
| Sonnet 1 | 14 | 83 | 0.659M / 4.11M / 37.8k |
| Sonnet 2 | 13, missed C1 | 98 | 0.622M / 4.09M / 41.0k |
| Haiku 1 | 14 | 234 | 0.784M / 4.48M / 159.9k |
| Haiku 2 | 12, missed W7 and C3 | 196 | 0.711M / 4.43M / 128.8k |

Every miss came from one 13-page group whose reader compacted at about 148,000 tokens. A page costs a reader 11,000 to 13,000 tokens, so a group now holds at most 8 pages. Rerun of that group, split in two, with Sonnet twice: 3 of 3 (C1, W7, C3) both times, 14 of 14 pages, no compaction, 0.199M / 1.094M / 12.4k and 0.181M / 1.012M / 12.4k.

Of 30,528 subagent transcripts on one machine, 839 compacted, and all 839 hold both rows that the script looks for.

The branch review after the runs changed the script: `check` names the group of each unread page, and a malformed run file is refused. The branch-end refactor then joined repeated code, with no change in what the script does. None of the runs in the tables above used that script text; the two reader-brief pairs below (the script of e50b244fc) and the real session below (e39c9ed4b) did. The later script changes (8fa9fa2a7, the row-field lists; ce2e2d557, the GONE listing) were loaded by the two reader-brief pairs, whose sessions have no unreadable transcript, so only tests cover the GONE listing. The SKILL.md lines that came after the runs (the description, title and first line, when step 3 lists a new group, and the moment's file, row and quote) were read by no synthetic run. No synthetic run loaded the last wording of its price line for a live session (the session id that `list` prints and the row times of the moment's line); the run on one real session below loaded it. The last branch-end refactor derives the list of row fields from two shorter lists, with the same members.

### The user-correction line of the reader brief

The main waste list gained a user-correction kind that the reader brief lacked, so the readers had no line for it. The brief now holds the same words. The runs above read the text before that line. `test_hillclimb_skill_text.py` fails when the main list gains a kind with no brief line and no mark that only the main list holds it. One kind carries that mark: a no-op rule line, since the main session reads the steering files itself. Some kinds have a brief line for only part of them, among them a hook block, a retry, a failed approach (the unchanged resend only) and a tool call that cost far more than it returned (the large result only).

One synthetic session (1 transcript, 5 pages) with a planted correction (wrong table), a planted repeated instruction (how to start the tests) and a planted new request (a csv export). One Sonnet reader per arm, the same brief but for the line, 5 of 5 pages read and quoted in both:

| | without the line | with the line |
|---|---|---|
| correction | named inside a defect line on the wrong edit, quoting the edit | its own waste line, quoting the user |
| repeated instruction | named only inside a defect line on a later test call | its own waste line, quoting the user |
| new request | not listed; the edit made for it is a defect line | not listed; the edit made for it is a defect line |
| lines | 15: 4 waste, 11 defect | 10: 6 waste, 4 defect |
| seconds | 51 | 48 |
| fresh / cache read / output | 69,220 / 330,131 / 4,611 | 63,745 / 398,533 / 3,922 |

Both arms found the correction and the repeat; the line makes each a moment of its own. n=1 per arm, so the 15 lines against 10 are not told apart from chance. Read by hand, most of the missing lines were merged into others (the direct test calls went from four lines to two), and one was lost: the claim that no caller changes the list. Backing out only the main list's kind also takes the brief line and its entry in the test.

### The wrong-owner, model and stop lines of the reader brief

The main session opens no page, so a reader has no line to return a kind under when the brief lacks it, and the kind can be lost (the needless stop below was). In the real run below the blind brief named wrong owner, needless stop and oversized model, and its readers returned about 10 model-size moments; the new skill's list has none. The brief's waste list now also holds a step in the wrong owner, a model or context mismatch, and a needless stop. Each page shows what the lines need: the header names the transcript file and the agent type, and each assistant row prints its model.

One pair, the text of d2c8298a8 against the new text: the synthetic session above plus a hand sweep that a named script owns, an Opus reviewer on a one-sentence prose diff, a stop for a placement the brief left to the session, and one legitimate stop (a drop of another team's rows). 2 transcripts, 6 of 6 pages read and quoted in both arms, one Sonnet reader for each of 2 groups, n=1 per arm:

| | d2c8298a8 text | new text |
|---|---|---|
| wrong owner | its own waste line | its own waste line |
| model mismatch | its own waste line in the main transcript; the reviewer's transcript line names no model | its own waste line in both transcripts, each naming Opus |
| needless stop | lost | its own waste line |
| legitimate stop | the stop is not listed; a defect line lists the drop, and says that the drop is no defect | not listed |
| correction | its own waste line, quoting the user | its own line, as a defect, quoting the user |
| repeated instruction | its own waste line, quoting the user | its own line, as a defect, quoting the user |
| new request | not listed; the edit made for it is a defect line | not listed; the edit made for it is a defect line |
| lines | 18: 10 waste, 8 defect | 15: 7 waste, 8 defect |
| seconds | 56 | 51 |
| fresh / cache read / output | 84,968 / 404,143 / 6,209 | 68,644 / 360,600 / 5,840 |

Of the 18 lines of the d2c8298a8 arm, read by hand, 11 are their own line in the new arm, 6 are merged (two more large diffs, four more direct test calls), and 1 is lost (the line on the drop). The new text gained the needless stop. The wrong owner and the model mismatch were found without the new lines too. The correction and the repeat moved from waste to defect lines in the new arm. With one run per arm, none of these differences is told apart from chance.

### One real session

agent-evals-c3 ran the skill text of e39c9ed4b on one real session, and the old text on the same one. The user ruled one session first; the runs on the other five are with the user, so the criterion on real sessions is partial. A fresh comparer judged the lists against a blind second read of the transcripts. It counted 17 real events of large or medium size, 13 of them in the toolkit.

| | old text | new text | blind second read |
|---|---|---|---|
| events named, of 17 (toolkit, of 13) | 12 (10) | 17 (13) | 17 (13) |
| moments | 27 | 294 | not counted |
| queued | 4 | 5 | none |
| transcripts and pages read | not recorded | 57 of 57, 406 of 406 | all |
| seconds | 479 | 1,821 | not recorded |
| dollars | 4.70 | 21.24 | not recorded |

The old text missed three toolkit events the new text named: a review loop that ended at its cap after 17 reviewers, first-round findings that contradicted each other, and a coder that edited the plan out of scope. The new text queued one item more than the old. The blind read found one small event the new text missed: a hook that printed the same `grep` warning 43 times. The comparer counts one of the 12 as a part find. Sizes are the comparer's judgment, and the old run is one run, so the numbers hold for this session only.

Each of the 5 drafts in the new-text run gave `--source` a `~/dotfiles/` path, which `build_queue.py new` refuses; the stub of `build_queue.py` in the bench let it pass. The 4 drafts of the old-text run gave repo-relative paths. The step now says to give a repo-relative path. No run has read that wording.

### Not run yet

The other five sessions, which wait on the user's ruling.

## Watch

None.

## Back-out

Revert the commit.
