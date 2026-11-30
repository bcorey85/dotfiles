DUCK     Phase 1: moves the stored-result test into `lib/stored_result.py`, makes it tag-first and header-parsed, and prints only a header line for four row kinds.
DUCK     Phase 2: moves rendering out of `hillclimb_reads.py` into generators that hold one transcript. Skips files with mtime before `since` in render, reader look-up and lane discovery. Folds the no-row and other-file lines into counts.

Phases 3 to 5 were not reviewed (other shard). No call was denied. I opened no transcript, no agent-evals path, and neither the ledger nor the research. Four sources came back as "saved to ~/.claude/projects/..." previews, so I re-read them in ranges from the repo instead.

GAP      Phase 2 change 2 / change 4  The lane-search stale skip is never wired into the command.
         Evidence: change 4 adds `lane_sessions(..., since_epoch=None)`. The only production caller is `tools/hillclimb_reads.py:86`, `lane_sessions.lane_sessions(current, heads, until_epoch)`, inside `resolve_sessions(scope, heads, until_epoch)`. Change 2 lists `apply_file_facts`, `other_files` and `check`, never `resolve_sessions` or `discover`; `rg resolve_sessions spec.md` returns nothing.
         Reading: the default is None, and None means "no file counts as old". If the call is not edited, every `test_lane_sessions.py` case passes while `list --since` and `check` still read every lane file whole (AC9), and the AC20 old-parent note never prints. No criterion goes through the command.

GAP      Phase 2 change 3  `look_up(prints, since_epoch)` breaks callers the plan does not name.
         Evidence: "`check` looks up readers with the run's `since_epoch`" names one production call. The other is `hillclimb_reads.py:581` in `reader_verdicts(rows)`, used by `next` (614) and `quote` (697); it has no `run` in scope.
         Reading: (a) required argument: `next` and `quote` raise TypeError until `reader_verdicts` takes the run, and the three existing one-argument test calls (lines 81, 86, 94) fail, against "GREEN before the change". (b) default None: `next` and `quote` still open every stale file of the reader's session.
         Enumerated: `rg "reader_compaction\.look_up\("` -> 2 production sites, 1 named; `rg "compaction\.look_up\(" tests/scripts` -> 3 one-argument test calls.

GAP      Phase 2 change 4  Whole-file fork-parent reads are scoped as a list, and one is missed.
         Evidence: "`_read_head` takes an old file's fork parents from its head rows" covers `lane_sessions.py:236`. `_parent_row_ids` (`lane_sessions.py:134`) also calls `whole_file_fork_parents(transcript)` on each copy of the session's own transcript. No bullet says to skip or head-read an old copy there; `_launcher_rows` skips it.
         Reading: an old own copy is still mapped whole, against the rule "an old file ... not opened".
         Enumerated: `rg "whole_file_fork_parents\("` -> 2 call sites (134, 236), 1 covered.

GAP      Phase 2 Agent-run vs D4/Q2 and AC9  "Same pages and groups" contradicts dropping old unnamed stored files.
         Evidence: Agent-run: "the same items with pages, page counts, shared hashes and groups. Only the two count lines and the outside-window byte totals differ." D4: "an unnamed stored file older than it is no item." Today `add_unnamed_stored` (`hillclimb_reads.py:239-257`) makes an item for every unnamed stored file, with no time test. Such items pack into groups (`assign_groups`).
         Reading: on a window with one old unnamed stored file, the Phase 2 code correctly drops an item and can re-pack groups, so the criterion fails, or the coder keeps the file to pass it. The criterion must except those items. The removed per-item no-row lines also differ and are not listed.

GAP      Decisions Q1/Q2, Phase 2 change 4 vs AC9  The plan narrows an AC whose text is unchanged.
         Evidence: AC9 "`list --since` and `check` open no transcript last written before the window, and name the same pages and groups". Q1 lets discovery open heads of old files, up to 4 MiB; Q2 drops items. `plan_check.py owner` returned owner `user`: "only the user's recorded sign-off (who and when) cuts, narrows or rewords a criterion".
         Reading: as written, AC9 is failed by the plan's own design. I can doubt, but cannot settle without the ledger, whether the user's who-and-when sign-off for Q1 and Q2 is recorded. Confirm it before coding.

GAP      Phase 2 change 2 / change 6 / External Contracts  The old-shape reader of `other_files` is dead code, and its test cannot fail.
         Evidence: the only read of `run["other_files"]` is `list_text` (`hillclimb_reads.py:439`). Both paths to it, `new_run` (487) and `list --run` (515), call `add_discovered` -> `apply_file_facts` first, which overwrites the key (135). `cmd_check` also overwrites it (849) and never prints it. `show`, `next` and `quote` do not read it.
         Reading: the list shape from an old run never reaches `other_files_totals`. The two-shape branch and the "third shape is a StopError" contract are unreachable through any verb, and "an old run with a list in `other_files` still loads" passes with or without them. What AC15 needs is a run with old-code page hashes going through `check` AND `list --run`; the only such step is a manual `check`, and `list --run` on the old run is never exercised.
         Enumerated: `rg 'other_files"\]' claude/.claude/scripts` -> 1 write, 1 read.

GAP      Phase 1 changes 1 and 3  Header grammar has two readings, and one breaks a test file the phase does not edit.
         Evidence: D1 and change 1 say the header is `Full output saved to: <path>`; Constraints say the real line is `Output too large (<size>). Full output saved to: <path>`. Both test fixtures hold `Output too large. Full output saved to: ` with no size. The plan updates only `test_transcript_pages.py`.
         Reading: a coder who anchors on `Output too large (<size>).` makes the fixtures at `test_hillclimb_reads.py:716` and `:974` parse as not stored. The named stored file then becomes an item of its own, and the "GREEN" test file fails though the plan does not list it. A coder who searches for `Full output saved to:` passes. State the exact form, or put `test_hillclimb_reads.py` in Phase 1.
         Enumerated: `rg '^PERSISTED' tests/scripts/test_transcript_pages.py tests/scripts/test_hillclimb_reads.py` -> 2 constants, 1 updated.

GAP      Phase 2 Agent-run fallback  The fallback branch is underspecified and may not cover how the run fails.
         Evidence: "with `/usr/bin/time -v` and a 600 s limit ... If that run is killed or goes over the cap ... `list` with no `--since` sums the transcripts' sizes first and stops with exit 1, naming the size and the `--since` to use. Its limit comes from the measured ratio of bytes to peak."
         Reading: (1) A new run renders everything twice (D3). A 600 s timeout is also "killed", but a bytes-to-peak limit says nothing about time. (2) Which `--since` to name is not defined: a fixed offset, the newest N bytes by mtime, and the last row time are all valid readings. (3) The sum runs after `discover`, whose lane search with no `--since` still reads files whole; a kill there would not be prevented. AC6 hangs on this branch. Whether the run hits 600 s cannot be settled here: it needs the real session.

GAP      Phase 2 change 5 vs AC7  Items and transcripts disagree on the no-row line.
         Evidence: "a transcript with no page and not gone prints no line of its own. One line counts them: `items with no row in the window`". AC7: "one count line for the items with no row". `item_line` (`hillclimb_reads.py:455-459`) prints `no row in the window` for any item with no page, including an empty stored file.
         Reading: an empty unnamed stored file keeps a per-item "no row in the window" line and is outside the count. A second coder would fold all page-less items in. Say which.

NIT      Reuse Map  "`run_transcripts.written_before` (no mtime test for a stale file exists)" is contradicted by `run_transcripts.py:255`, `file_mtime_or_zero(transcript_file) < cutoff`, which skips files older than a cutoff that includes `since_epoch`. Its stat-failure answer is the opposite: 0.0 counts as stale there, `written_before` gives False. Say whether that line moves to `written_before`.

NIT      Phase 2 change 1  A plain `for entry, rendering in generator:` keeps the previous rendering bound while the next is made, so "yields, then drops it" in the generator cannot meet the weak-reference test alone. Each consumer (`list`, `check`, `new_items_with_rows`, hash pass) must drop its own name. The test catches it; one line in the plan saves a round.

NIT      Phase 2 change 1  `check` runs `look_up_readers` AFTER `render_settled` today (850-853). Folding a verdict "while the text is alive" needs the look-up and `index_rows` before the page pass. The plan does not state the reorder.

NIT      Phase 2 change 4  "Each time a search stops there ... a note names the session" gives one note per branch per file, because `_any_row_holds` runs once per call in `branch_sessions`. State whether notes are deduplicated.

NIT      Phase 2 change 2  `apply_file_facts` runs before any rendering, so it cannot know which stored files are named. It must drop every old file, which is safe because `stored_reader` reads names from the disk. The wording "leaves out an unnamed stored file" suggests a test it cannot make.

NIT      Phase 2 shape  Five code files, four test files, `scripts/CLAUDE.md`, a note and generated pages pass the 10-file mark, with no `— atomic:` reason.

NIT      Both phases  "(GREEN before the change)" is written over test files the same phase edits: Phase 1 flips an assertion in `test_transcript_pages.py`, and Phase 2 adds red tests to `test_lane_sessions.py` and `test_reader_compaction.py`. Only the pre-existing cases can be green before.

Claims that hold (checked against the tree): HEAD is 1639bf279; `hillclimb_reads.py` is 933 lines; every Reuse Map symbol I looked up exists at its stated module (those of `code_context`, `loop_transcript`, `script_utils`, `shell_command`, `shell_command_words`, `transcript_lines`, `api_error_stop`, and the test helpers); `api-request-blob` and `api-request-shape` are in `PRINTING_TRANSPORT_KINDS` and no existing test pins either; `stored_names`, `_result_texts` and `is_inside_tool_results` have no caller outside `transcript_pages.py`; `list_text` is the only printer of the per-file lines; the shared holder is the smallest item id today (`add_shared_items`); block hashes do not depend on the shared set.

Claims I cannot settle (subject is real transcripts): the 23,185-file mtime, fork-link and `gitBranch` counts, the 139 MiB peak, the real stored-header shape, and that CLAUDE.md text also sits in a row other than `prompt_snapshot` (AC4 depends on it; Phase 1 tests only a fixture row).

VERDICT: NEEDS CHANGES (0 blocker, 9 gap)
