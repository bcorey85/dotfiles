DUCK     Phase 3: New `lib/transcript_waste.py` (moments of one transcript by two tables), `tools/hillclimb_waste.py <run>`, two test files, an owner line and two real-data runs.
DUCK     Phase 4: Adds the waste step to the hillclimb skill, rewords two brief lines, updates the text test, runs the rule meter.
DUCK     Phase 5: `/close-branch`, then the one reader run, with tokens recorded in the shared note.

PRIOR FINDINGS
1. BLOCKER match texts: fixed. The "Text of an error result" table gives every text, the `compact_file_reference` layout is stated, and "built-in denial" is gone (03-decisions.md block 17). The literals come from Claude Code 2.1.332 and real rows, which are outside the tree, so I could not settle them. The order of the table creates N1.
2. BLOCKER poll brief line: partial. Slow, two-call and edit-broken polls are back with the readers in intent. The new wording depends on a list the reader never gets (N2).
3. GAP queue copies: fixed. "never make one", a test for "one report with queue copies only is none", and "model-visible" is defined. A pairing hole remains (N3).
4. GAP transport rows: fixed. `makes_own_calls` is in the Reuse Map and the rules, and a blob test is listed. It exists and passes only `user` and `assistant` (`script_utils.py:56`, `:1346`).
5. GAP X, Y, X: fixed. Text, Edit clause and tests are present.
6. GAP order by cost: partial. The sort key is named and request usage is labelled "input tokens". The key itself, `item_chars`, is undefined (N4).
7. GAP Bash operand: partial. The operand, sed and relative-path rules are stated. The helpers named for them cannot carry them out (N5).
8. GAP untested ACs: fixed. One test covers the harness kinds and the PreToolUse denial. AC17 and AC18 are Manual-verified boxes, as signed off. The torn last line and the `not opened` count still have no proof, and no AC asks for one.
9. GAP reader run in Phase 4: fixed. Moved to Phase 5 and removed from the Phase 4 note text.
10. GAP skill lines and quotes: partial. The quote stand-in is stated and covers SKILL.md "Each moment carries ... a short quote". The "goes to the reader whose group holds the row" route cannot always be followed (N6).
11. GAP rule-meter scenario: fixed. Asked for at the start of the phase, with a stop and an owner as the fallback.
NITs on row time, compaction counting, "parsed N of M" and the Phase 4 lint item: all fixed.

NEW FINDINGS

GAP      N1  Phase 3, text table  Quoted text turns a toolkit failure into a harness moment.  (created by the repair)
         Evidence: "holds `so the command was not started.`" and "holds `so auto mode cannot determine the safety of `", with "The harness rows of the table are tried first."
         Reading: An `Exit code 1` result that only prints those words (a failing run of this phase's own tests, or a failing search that shows them) matches a "holds" row before `Exit code <n>`. A `PreToolUse:` denial that quotes them does too. Each prints as NOT_STARTED or NO_VERDICT under Harness in place of Failed, against AC11. The ticket's first item is this class of bug: a mark matched anywhere in a result. No planned test has an error result that only quotes a harness phrase. The "PreToolUse denial beside them" test does not cover it.
         Enumerated: `rg -n 'holds `' ` on the Phase 3 table, read in the shard -> 2 "holds" matches. The other harness matches are "starts with".

GAP      N2  Phase 4, Brief  "a poll the script did not list" cannot be applied by a reader.  (created by the repair)
         Evidence: SKILL.md launches each reader with "the reader brief below, whole, with the run id and the group filled in". No change puts the waste output in the brief, and the brief forbids nothing about `hillclimb_waste.py` but never names it.
         Reading: (a) The reader reports every poll, because it cannot tell which were listed. (b) The reader skips fast polls on a guess, or runs the tool itself. Reading (a) is safe for AC13 but cancels the reword's purpose. Reading (b) can drop polls. The rule-meter run would measure a line whose condition its reader cannot check. State the script's own bound in the line, or say what the main session passes in.

GAP      N3  Phase 3, Delivery row  The pairing of messages and notifications has two readings for an agent that reports more than once.  (created by the repair; I do not reopen the ruled rule)
         Evidence: "An agent message and a later notification whose task id is that agent (`NOTIFIED_TASK`): one harness moment."
         Reading: For a resumed agent, rows M1, N1, M2, N2 with different texts give: (a) one moment per message, with its next notification; (b) one moment per agent; (c) also M1 with N2. The moment counts and costs differ. Two equal messages followed by a notification also match both rules, and the plan does not say whether that is one moment or two, toolkit or harness. `LoopTranscript` keeps lists for each id (`loop_transcript.py:208-212`), so several messages and several notifications for one agent is an expected shape. The only planned test has one of each.

GAP      N4  Phase 3, Cost and change 2  `item_chars` decides the print order and is not defined for moments of several rows.  (raised by the repair: it became the only sort key)
         Evidence: "ordered by item characters, largest first" and "the item's own characters". No rule says which characters.
         Reading: For a triple Repeat, (a) the sum of three results, (b) one result, (c) results after the first. For Failed with a chain and retry, the first error or all of them. For Delivery, with or without the queue rows named in the detail. For `compact_file_reference`, the row or the `filename`. For a sleep or an input-heavy call, whether the call's input counts. AC10 asks for each moment's own cost, and no test pins a number.

GAP      N5  Phase 3, `BASH_READERS` and Reuse Map  The named helpers drop the facts the new rule needs, and the function that gives the folder is not named.  (created by the repair)
         Evidence: `command_call_arguments` returns only word lists after the command name, with no step or folder. Quotes are resolved: `cat '$x' $HOME/y` returned `['$x', '$HOME/y']`, so a literal word and one "the shell expands" look the same. `(cd /y; cat f)` returned `['f']` with no sign of the group. `ShellDirectory` is only the state object. `shell_steps.placed_commands(command, start_dir)` already yields each simple command with its words and `directory`, with moves and `( ... )` groups applied (`shell_steps.py:149`).
         Reading: A coder using the named units writes a second folder walk and mishandles groups, or pairs lists by position. For the expansion rule the coder skips every word that holds `$` or a glob character, or reads raw words through `shell_expansion`. These give different re-reads. "Each operand that is a file" also does not say whether the file must exist on disk now, or is any other operand.
         Evidence-class: exercised (`placed_commands` and `ShellDirectory` read; `command_call_arguments` and `resolved_command_words` run with `python3 -I` on eight commands. Redirect targets are dropped correctly)

GAP      N6  Phase 4, change 1  A waste line does not say which group holds its row.  (created by the repair)
         Evidence: "a question about a line goes to the reader whose group holds the row". The line prints `<transcript label> | #<row>` and no page. Groups hold page ranges (`hillclimb_reads.py:295`, `:441`). `item_line` prints all groups of an item, joined by commas, and no row ranges. The main session may open no page.
         Reading: For a transcript that spans several groups the session cannot tell which reader to ask. It asks all of them or guesses one. Printing the page on the waste line, or asking each reader of that transcript, would settle it.

NIT      N7  Phase 3, INTERRUPTED  A user row can hold an error result and a text block that both start with `INTERRUPT_PREFIX`, or the two can be in adjacent rows. The plan does not say that this is one moment. Fixtures show the text-row form only (`tests/scripts/fixtures/interrupt_then_resumed_transcript.jsonl:2`).

NIT      N8  Phase 4 title  "Skill step and real-window runs": its real-window reader run moved to Phase 5 (created by the repair).

Not settled, outside the tree: the 2.1.332 literals, row shapes and row numbers under Expected On The Window, the 148-character stub, and reader token baselines. I opened no transcript and no `agent-evals` path, edited nothing and ran no test. No call was denied. I read 03-decisions.md (blocks 7 to 10, 16, 17 and Direction & Constraints) to check what is ruled.

VERDICT: NEEDS CHANGES (0 blocker, 6 gap)
