---
type: "Change"
change_type: "fixed"
title: "A subagent's Read, Write or Edit result with no toolUseResult counts in the unread-overwrite check"
description: "The unread-overwrite check pairs a Read, Write or Edit call with its result line that has no toolUseResult, so a code-fork can rewrite a run-folder file it has read."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-29T01:09:37-06:00"}
seq: 1
kind: "fix"
components: ["script/unread-overwrite", "script/transcript-lines"]
evidence: ["test"]
watches: []
test: "tests/scripts/test_unread_overwrite.py::UnreadOverwriteTest::test_a_code_fork_write_to_a_run_folder_file_it_read_after_its_own_write_is_allowed"
asked: ""
proof: []
unmeasured: "No intake number counts false unread-overwrite denies; the sweep and the hook times are under Result."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

Claude Code often writes a subagent's successful tool result line with no `toolUseResult`. `lib/unread_overwrite.py` read only that field, so it saw neither the Read nor the Write and refused every Write over an existing file. It now also finds the Read, Write or Edit call of the path in an assistant record and pairs it, by tool_use id, with a successful user result line that has no `toolUseResult`. The last recorded result is found first and only calls after that line are paired, so the latest result still decides, by the result line's timestamp. A call with no result, an error result or any unclear shape counts as nothing. The last-writer lookup uses the same reader, so a deny can name a live subagent whose result has no `toolUseResult`. The byte search over a transcript moves to the new `lib/transcript_lines.py`. The test helper `tests/scripts/transcript_lines.py` is renamed `edit_transcripts.py`, because its name now belongs to the module.

Unchanged: a call whose input uses the alias `path` is not read (6 real lines, all in eval runs). A subagent's own Bash edit with no `toolUseResult` carries no `bashEditDiff`, so a Write after it is refused until the subagent reads the file again.

## Evidence

A code-fork was refused three Writes to a run-folder file right after it read the file. A replay of 4 real denied code-fork Writes was refused before the change, even with the file's mtime one second before the fork's last result. The new test has a code-fork Write a run-folder file, Read it and Write it again. 16 of the new tests fail against the old module (23 failures counting subtests), all in test_unread_overwrite.py. A test added at the branch check has another session's Write or Edit with no `toolUseResult` change a file after this session's Read: the Write is refused and names that session.

## Result

Over 28,750 local subagent transcripts, the reader gives a stamp for 43,823 of 43,829 such results; the 6 others are the `path` alias. In 14 of the 43,823 the stamp is that of an earlier result, as decided for parallel calls: it can only refuse more. At 34 real denials, 27 code-fork ones now have a stamp and 7 stay refused (5 coder, 2 code-fork). In the replay of the 4 denied Writes, all 4 pass with the mtime before the last result and all 4 are refused with it after.

Hook medians, old and new interleaved: new file 16.3 and 16.6 ms (40 runs), an existing file with a recorded result in a 3.5 MB transcript 16.4 and 16.4 ms (40 runs), a deny over a 139 MB transcript 495 and 526 ms (7 runs). A subagent Write of a file read with no `toolUseResult`, in a 14.4 MB transcript: refused in 715 ms before, allowed in 29.8 ms after (40 runs).

## Watch

Read the next code-fork and coder Write denies for a file the subagent had read.

## Back-out

Revert the branch's commits: `lib/unread_overwrite.py` takes back `line_around` and its own search, and `lib/transcript_lines.py` and `tests/scripts/test_transcript_lines.py` go away.
