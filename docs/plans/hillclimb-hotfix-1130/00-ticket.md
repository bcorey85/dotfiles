# Hillclimb counts a page read only when the whole page reached the reader; hillclimb keeps reader moments in a file and reports them in short form; hillclimb prints the steering files a run loaded so the environment read is not skipped; hillclimb queue template asks for a check that shows the result and never for a new test

Source: ~/agent-evals/queue/hillclimb-counts-a-page-read-only-when-the-whole.md
Source: ~/agent-evals/queue/hillclimb-keeps-reader-moments-in-a-file-and.md
Source: ~/agent-evals/queue/hillclimb-prints-the-steering-files-a-run-loaded.md
Source: ~/agent-evals/queue/hillclimb-queue-template-asks-for-a-check-that.md

## Hillclimb counts a page read only when the whole page reached the reader
## Context
Hillclimb run 11da15ff8f47, 2026-11-30. 7 of 1,197 `next` results came back as a stored-output preview (29.5 to 48.2 KB), and the reader opened the stored file for 2 of them. The other 5 pages were quoted from the preview and counted read, while `check` printed "993 of 993 pages". Pages of 29.5 KB pass the 27,000-byte page limit once the header and the footer are added, or two `next` calls share one Bash call. Lets the toolkit delete: nothing.

Second cause, run 2969aa165e38, 2026-11-30, as the waste lane reported it: a `NEEDS A QUOTE` reprint exits 1, and the harness shows about 10,040 of its 24,000 characters. A reader that takes over a group runs `next` with no quote, gets that cut reprint, quotes it, and the page counts as read. `cmd_next` in `hillclimb_reads.py` returns `STOPPED` after it prints the page.

## hillclimb keeps reader moments in a file and reports them in short form
## Context
The user asked on 2026-11-30 for a hotfix on what the hillclimb skill needs.

Run da5ebbd8a58b (2026-11-30) had 50 reader groups. Readers return their lists only into the main session's context. A compaction came before the report, and many quotes were gone, so the waste check printed rows with no quote, against the skill's own rule. The readers hold the only other copy, and the skill bars the main session from the transcripts.

The waste check lists each moment of each kind. In that report it held dozens of rows. The waste list is stated twice in the skill, in the reader brief and in `## Find the moments`.

It lets the toolkit delete: the second copy of the waste list, and the full waste check in the report.

Note: `hillclimb-reads-every-worker-and-subagent` is running and edits the same skill and script. Start after it lands, or in its lane.

## hillclimb prints the steering files a run loaded so the environment read is not skipped
## Context
The user asked on 2026-11-30 for a hotfix on what the hillclimb skill needs.

Run 7b2e280f2f1e (session a0b58526, 2026-11-30): `check` exited 0, and the main session counted the steering files but never listed the no-op lines of the two over 150 lines (hillclimb SKILL.md, 193; agent-evals CLAUDE.md, 196). `check` holds only the transcript pages, so nothing named the skipped step.

Another session is running an item on the same script (`hillclimb-list-dies-on-memory-for-an-orchestrating`): start after it lands, or in its lane.

It lets the toolkit delete: the line in `## Read the environment` that tells the session to count each file's lines.

## hillclimb queue template asks for a check that shows the result and never for a new test
## Context
The template in the hillclimb skill ends with "Done when: the check that fails before and passes after". Sessions read that as a test. On 2026-11-30 the run before this one queued two items whose Done when starts with a test that fails before and passes after. The agent-evals CLAUDE.md (Tests are not free) says a Done when names a check that shows the result and never asks for a new test by default. Every hillclimb run that queues reads the template.

What it lets the toolkit delete: nothing.

## Done when
- A page that `next` reprints reaches the reader whole, or does not count as read.
- A page with its header and footer stays under the size at which the harness stores a Bash result, shown on the largest page of that run.
- A second `next` in one Bash call prints no page.
- The quote for a page must come from its last part, so a preview of the first part cannot pass.
- Each reader saves its moments, quotes included, to the run's folder through a `hillclimb_reads.py` verb as it goes, and `check` names a group with no saved list. A report written after `/compact` gives each quote from that file.
- The report's waste check has one line per kind: the count and up to three moments with quotes. The full list is in the file, and the report names its path.
- `## Find the moments` points to the reader brief's waste kinds and repeats none.
- When `check` exits 0 it prints each toolkit steering file the run loaded, with its line count, and marks each over 150 lines.
- The report has one line for each marked file: the lines a check or reviewer rule could hold and the no-ops, or `none`. A marked file with no line makes the report incomplete.
- The template line asks for a command or a file read that shows the result, and says to name a test only for a bug that loses work, writes a wrong record, crashes or ships a defect unseen.

## Comments

none
