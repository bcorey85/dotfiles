DUCK     Phase 3: Adds `lib/transcript_waste.py` (one streamed pass per transcript, giving `Scan(moments, opened, unread_lines)`), `tools/hillclimb_waste.py <run>` to print the moments in two sections, two test files and an owner line.
DUCK     Phase 4: Adds the waste step to the hillclimb skill, rewords two brief lines, updates the skill text test, and has the main session do the rule-meter runs and the one reader run.
DUCK     Phase 5: Runs the close pass over the whole branch.

BLOCKER  Phase 3, change 1, Failed and Harness rows  The plan never gives some of the texts the classifier must match, and the coder may not look them up.
         Evidence: The Failed row lists "classifier denial, built-in denial" beside real literals such as `PreToolUse:`. The Harness row lists "a classifier with no verdict" and `compact_file_reference` rows with no field layout. Constraints: "a coder opens no real transcript". `docs/toolkit-script-rules.md` says to collect the real files before writing the grammar.
         Reading: The coder must invent three match texts and one row shape, then write fixtures in the same invented shape. "Fixtures copy the shape of a real row" cannot be met, the tests pass against the invention, and the real run prints `other` or nothing. AC11 fails with green tests. `INTERRUPT_PREFIX` exists (`loop_transcript.py:25`), and "The command was not started" is given as a literal. Those two are fine.
         Enumerated: `rg -n -F` for "compact_file_reference", "Permission to use", "File content (", "was not started", "tool_use_error" over claude/.claude/scripts, scripts, tests, 02-research.md and spec.md -> matches only in spec.md. "classifier" matches only the spec, a research section heading and unrelated gate comments or tests. "no verdict" has no transcript-text match. Missing from the plan: 4 (classifier denial, built-in denial, classifier with no verdict, `compact_file_reference` layout).

BLOCKER  Phase 4, change 1, Brief  The reworded poll line drops a waste kind that neither the script nor the readers then cover.
         Evidence: The new line is "a poll that repeats no call word for word, a wait on work that was already done". Phase 3's Poll rule needs "three or more times ... each within 120 s of the last, no Edit or Write between". 03-decisions.md D7: "a poll slower than one call per 120 s is left to readers". D9 rejected dropping the lines because "slow polls ... go unread".
         Reading: A word-for-word poll at 180 s gaps with changing output, one of only two calls, or one with an Edit between, is no script Poll. The new line tells readers to look only for polls that do not repeat word for word. This contradicts D7 and D9 and breaks AC13 ("keeps every waste kind that needs judgment"). The sleep wording is safe to drop, because every sleep step prints.

GAP      Phase 3, Delivery and Harness rows, against Approaches Not Taken  The plan both rejects and specifies a moment for each queue copy.
         Evidence: Rejected: "Counting each queue-operation copy as a delivery: the harness writes those copies, so every report becomes a moment." Delivery: "Queue-operation rows never count." Harness: "one moment per report with queue or notification copies".
         Reading: (a) A harness moment fires for any report with a queue copy, even when it reached the model once. By the plan's own words that is every report. (b) It fires only when the report is also in two or more model-visible rows. AC10 says "delivered more than once". "Model-visible row" is never defined either.

GAP      Phase 3, change 1  The plan does not say which row types hold calls and results, so transport copies can count as repeats.
         Evidence: `script_utils.py` `makes_own_calls`: "an api-request-blob record repeats earlier calls, so counting it counts each call twice". 02-research.md:48 says the same. The Reuse Map names only `record_blocks` and `block_input` for "Calls in a row", and those read any record with a message. `tests/scripts/fixtures/interrupt_then_resumed_transcript.jsonl:5` is an `api-request-blob` row holding a tool_result.
         Reading: A coder using the named helpers on every row counts a call and its blob copy as two calls with the same key and result: a false Repeat. A coder who finds `makes_own_calls` does not. The plan needs to name it and add a test row.
         Evidence-class: exercised (`claude/.claude/scripts/lib/script_utils.py` `makes_own_calls`, read)

GAP      Phase 3, Repeat row  Results X, Y, X for one key have two readings.
         Evidence: "same key and same result text, no error, two or more calls. A changed result ... is none."
         Reading: (a) Group by key and result hash: the two X calls are a Repeat. (b) Any change in the key's result sequence ends or cancels the repeat. Ticket: "A result that changed is no repeat". The only test is "a changed result is none", which both readings pass. The plan also does not say whether an Edit or Write between two equal results breaks a Repeat, as it does a Poll.

GAP      Phase 3, change 2  "ordered by cost, largest first" is undefined.
         Evidence: Each line carries two figures, "item ~<n> tokens (chars/4), request <m> tokens (usage)", and usage can be None. `USAGE_KEYS` (`code_context.py:19`) holds input, cache creation and cache read only, with no `output_tokens`.
         Reading: One coder sorts by request usage, so cache read dominates and long sessions rank by context size. Another sorts by item characters. Both must guess where `request: not read` goes. Delivery, `compact_file_reference` and other moments whose rows are user rows have no `usage`, so they all print `not read`. The `request <m> tokens` figure also leaves out output, and no line says so.

GAP      Phase 3, Re-read row  Which operand of a Bash reader is the file is not stated.
         Evidence: "a Bash reader with a path" and `BASH_READERS` (`cat`, `head`, `tail`, `sed`, `bat`, `less`, `nl`). `command_call_arguments` (`shell_command_words.py:67`) returns every word after the command name.
         Reading: For `sed -n '1,20p' f` the first non-option word is the script; for `head -n 20 f` it is an option value. Coders will differ on relative paths, `cd` prefixes and `sed -i`. A Read gives an absolute path, so joining a Bash open to it needs a rule. D7 says "the run's reopens are all by Bash".

GAP      Phase 3, change 3  AC17, AC18 and most of AC11 have rules and no test.
         Evidence: The test list has no case for `unread_lines`, the torn last line or the `lines not read: <n>` line (AC18). `test_hillclimb_waste.py` asserts that a missing transcript exits 1 "with the name", not that the other transcripts' moments still print (AC17). The only harness test is the delivery one: none covers `compact_file_reference`, NOT_STARTED, NO_VERDICT, INTERRUPTED, or a PreToolUse denial staying in the toolkit section (AC11).
         Reading: Phase 5 requires every acceptance criterion to map to a test or be retired. These have no owner.
         Enumerated: reading the "one test for each" list and the two command tests -> 6 uncovered behaviors (unread-line count and line, AC17's "still prints", four harness kinds counted as one group, PreToolUse split, torn last line, `not opened` count).

GAP      Phase 4, Agent-run reader run  It cannot be ticked in Phase 4.
         Evidence: "one reader run on the fixed window, after code, review and fixes pass" is a Phase 4 criterion. The branch review and one fix round are Phase 5 (`/close-branch`).
         Reading: Either the run happens in Phase 4, before the last review and fixes, which breaks Q4 in 03-decisions.md. Or Phase 4 stays open until Phase 5 is done, and the shared change note lands after the final reviewed hash. The plan needs to say which, for example by moving the box to Phase 5.

GAP      Phase 4, change 1  The script's moments do not fit the skill lines that consume them.
         Evidence: `SKILL.md:81` "Take every moment the readers returned". `SKILL.md:103` "Each moment carries its transcript file, row and a short quote ... Drop any candidate you cannot tie to a moment". `SKILL.md:184` asks for "the file, row and a short quote of each moment". `SKILL.md:32` "ask the reader that returned it". The Phase 3 output line has no quote, no reader returned it, and the plan changes none of these lines.
         Reading: The main session must decide whether a repeat was needed (AC13) but may open no page, and has no reader to ask for a script moment. Under line 103 a quoteless moment can be dropped.

GAP      Phase 4, Agent-run rule-meter  The scenario is an input nothing in the plan supplies.
         Evidence: "with the scenario from session agent-evals-06". D9: "agent-evals-06 is asked for the rule-meter scenario". The repo and plan folder hold no scenario, and the plan has no fallback if it does not arrive.
         Reading: Outside the tree: doubted, not settled (I was told to open nothing under agent-evals).

NIT      Phase 3, row times  `record_epoch` returns None for a row with no timestamp. The pages fall back to the previous row's time, then the head time (`transcript_pages.py` `_row`), and `Window.holds(None)` is False in a bounded window. Name the page rule, or such a row is in the pages and in no moment.

NIT      Phase 3, compaction  `is_compaction_row` is true for both the boundary row and the summary row (`reader_compaction.py`), so one compaction gives two rows. Say how "per compaction" and "20 requests after" count them.

NIT      Phase 3, Agent-run  "with 'parsed N of M' lines" names output the command does not print. It prints `transcripts: <n> read` and `lines not read: <n>` only above 0.

NIT      Phase 4  No Lint-verified item for `tests/scripts/test_hillclimb_skill_text.py`, which the phase edits.

Claims settled in the tree:
- Hold: `hillclimb_reads.py` is 933 lines. HEAD is the named base commit. Every Reuse Map helper I searched for exists where named (`loop_transcript`, `code_context`, `api_error_stop`, `script_utils`, `shell_command`, `shell_command_words`, `reader_compaction`, `transcript_lines`, `load_run` and `Window`). The test helpers named in `test_transcript_pages.py`, `HillclimbReadsCase` and `toolkit_paths.py` exist. `parallel_tests.py` takes several file names. `tests/lint.sh` and `test_run_transcripts.py` exist. `rg -i -l hillclimb opencode omp` printed nothing (exit 1). The skill text test's map holds both brief lines to reword. The run folder for 2969aa165e38 exists (listed by name only).
- Not settled, outside what I could open: row numbers and counts under Expected On The Window, the 88,000-character row, the memory figures, the mtime and fork-link measurements, and reader token baselines.
- Two large tool outputs were persisted under ~/.claude/projects. I did not open them; I re-read the needed ranges from the repo. I read 02-research.md only in part, by `rg`. I read 03-decisions.md, which this dispatch did not name, to check D7, D9 and Q4. No call was denied.

VERDICT: NEEDS CHANGES (2 blocker, 9 gap)
