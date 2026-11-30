# Acceptance Criteria — hillclimb-hotfix-1130

> Written before implementation. The closing Verify phase reconciles these
> against the test suite.

- **AC1** — A page that `next` reprints reaches the reader whole, or does not count as read.
- **AC3** — A second `next` in one Bash call prints no page.
- **AC4** — The quote for a page must come from its last part, so a preview of the first part cannot pass.
- **AC5** — Each reader saves its moments, quotes included, to the run's folder through a `hillclimb_reads.py` verb as it goes, and `check` names a group with no saved list. A report written after `/compact` gives each quote from that file.
- **AC8** — When `check` exits 0 it prints each toolkit steering file the run loaded, git-ignored folders of claude/.claude left out, with its line count, and marks each over 150 lines.
- **AC9** — The report has one line for each marked file: the lines a check or reviewer rule could hold and the no-ops, or `none`. A marked file with no line makes the report incomplete.
- **AC11** — Saving a moment whose quote is not on the page named is refused, and nothing from that save is kept, even when an earlier line of the same save was good.
- **AC12** — The saved moments file is readable by its owner only, whichever command created it.
- **AC13** — Running the mechanical waste report twice on one run leaves each printed moment saved once, and the second run reports none new.
- **AC14** — `check` lists no steering file when it exits 1, and never lists a project repository's own CLAUDE.md.
- **AC15** — Answering a marked steering file with a line number the file does not have is refused, and the answers command exits 1 until every marked file has an answer.
- **AC16** — A group whose pages are all read but has no saved moments list is told so by `next`, with the command that saves it.

## Manual only

- **AC2** — A page with its header and footer stays under the size at which the harness stores a Bash result, shown on the largest page of that run.
  Shown by an Agent-run scratch render of the stored run printing numbers only (largest print under 29,000 bytes); the harness's storing behavior cannot be driven from the suite.
- **AC6** — The report's waste check has one line per kind: the count and up to three moments with quotes. The full list is in the file, and the report names its path.
  The report is model-written prose; held by the skill text and the meter runs (on and off arms), not by a test.
- **AC7** — `## Find the moments` points to the reader brief's waste kinds and repeats none.
  Held by a text search of the skill file after the change, plus the meter runs.
- **AC10** — The template line asks for a command or a file read that shows the result, and says to name a test only for a bug that loses work, writes a wrong record, crashes or ships a defect unseen.
  Held by a text search for the new line and the absence of the old one, plus the meter scenario.
- **AC17** — After `/compact`, a report built from the moments file shows each quote with no row lacking one.
  Needs a real compaction in a live session; Agent-run on a small session.
- **AC18** — A report with no line for a marked file, or with fewer answers than marked files, says it is incomplete and queues nothing.
  Model behavior under the skill text; held by the meter scenario for the two report rules.
- **AC19** — A page whose print would exceed the size limit stops loudly, naming the item, page and size, and records nothing as read.
  No suite test is named for it in the plan; shown by the Agent-run render and a scratch check.
