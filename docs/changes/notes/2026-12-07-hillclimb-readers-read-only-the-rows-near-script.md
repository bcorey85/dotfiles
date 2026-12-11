---
type: "Change"
change_type: "changed"
title: "Hillclimb readers read only the rows near script-flagged anchors"
description: "A hillclimb reader sees only the rows around rows a script flags; silent hook rows, shared-block groups and turn-start splits are gone, collapse moments come from hillclimb_waste.py, and readers launch in one message."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T13:51:53-06:00"}
seq: 17
kind: "user-rule"
components: ["skill/hillclimb", "script/hillclimb-reads", "script/hillclimb-waste"]
evidence: ["replay", "live run"]
watches: []
asked: "2026-12-07: cut the token cost of a hillclimb run, which the user found too costly to use"
---

## Change

`lib/transcript_anchors.py` flags anchor rows in each transcript: the mechanical moments of `transcript_waste`, failed, empty or missing results, hooks that blocked, failed or printed output (additional context a hook added is left out), runs of four or more lookup calls, human and inbound messages, the assistant text that ends a turn, agent, message and skill calls and their results, and file writes and git calls that make a commit. It walks rows through `transcript_pages.transcript_rows`, the renderer's own walk. `lib/run_rendering.py` renders each transcript with only the rows from 6 before to 3 after each anchor. Every other run of rows prints as one gap line and counts as left out (`no anchor near`). `lib/transcript_pages.py` also prints a header line only for a hook_success row with exit 0, no content, no stderr and an empty or `{}` stdout, which the model never saw. A group holds at most 4 pages or 96,000 characters (was 8 and 180,000). `hillclimb_waste.py --collapse-file PATH` saves a `collapse` moment at the first Bash, Read, Edit, Write or search call of each transcript whose command or path names the file, under any home, repo or worktree copy; a mention in file content or a search pattern does not count. The skill runs the scoreboard before the waste script, passes it the candidates, and launches every reader of a round in one message, with no cap of 6.

Deleted: shared prompt-block items, their `shared` groups and the hash pass (`run_rendering.hash_pass`, `add_shared_items`, `shared_text`, `hillclimb_reads.group_shared_texts`, `is_shared_group`, `transcript_pages.shared_item_id`, `SHARED_MIN_TRANSCRIPTS`); turn-start group splitting (`ItemPages.turn_pages`, `transcript_pages._turn_pages`, `_has_human_text`); and the reader brief's collapse rule. With windows, shared blocks no longer cut pages (36 pages with them against 37 without in replay), and turn cuts add a group (11 against 10).

## Evidence

Cost model fitted on run d624bb0a7e29: reader responses = 4.1 + 1.37 x pages, context = 31k + 13k x pages, so a group of n pages costs (4.1 + 1.37n)(31k + 6.5n k). Per page, with one fork wake per reader, cost is lowest at 4 to 5 pages a group. Silent hook_success rows were 34% of transcript bytes. Replay of the same run: pages went from 101 to 51 with silent hooks left out, and to 36 with windows. Every one of the 17 non-collapse rows the baseline readers flagged is on a shown row.

## Result

Arms: off is master's skill, run d624bb0a7e29; on is this branch's skill, run 910d6d45a59e, on the same two sessions. Off: 18 readers, 18.92M read-phase tokens, 17 non-collapse reader moments and 3 collapse files. On: 10 readers, 5.26M read-phase tokens; of the off arm's 17 non-collapse moments, 13/17 found by readers and 1/17 by script; collapse files matched 2/3 on the proof day's scoreboard, 3/3 in replay with verify-prep passed.

Proof run 910d6d45a59e on sessions 55602f7e and dbf1a0b0 with --until 2026-12-07T13:27:44Z, read phase, against baseline d624bb0a7e29: total 18.92M against 5.26M tokens (-72%). Readers: 18 against 10, 107 against 36 pages printed, 16.49M against 4.24M tokens, cache read per printed page 138k against 102k. Fork: 38 against 20 responses, 2.43M against 1.02M tokens. Moments: the proof readers saved 23, and the baseline readers saved 23. Of the baseline's 17 non-collapse moments, the proof found 13 by reader and 1 (row 259, classifier denial) as a mechanical row. Its readers passed on 4 (dbf1a0b0 rows 168, 749, 768, 982), all on printed pages. It found 6 the baseline did not. Collapse: script_utils.py (559) and refactor_flow.py (843) match the baseline. verify-prep was not a scoreboard candidate on the proof day; in replay with it as a candidate, it matches at 843.

## Watch

The next live /hillclimb run: total tokens against this run, and whether a moment the reader needs sits in a gap.

## Back-out

Revert the branch commits; a run made after this change has no `shared_hashes`, so start a fresh run with `list` (no `--run`).
