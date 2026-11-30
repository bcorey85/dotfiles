# unread-overwrite gate denies a code-fork Write to a run-folder file it just read
Source: ~/agent-evals/queue/unread-overwrite-gate-denies-a-code-fork-write-to.md

## Context
A /review resume fork drafted fix-findings.md in the wrong form, read it, and tried to rewrite it. The unread-overwrite check denied three Writes ("this session has not read it since it last changed") right after the Read. The fork has no Edit tool, and a scratchpad write is outside fork-write-scope, so the run stopped and the main session had to write the file.

## Done when
A test: a code-fork payload whose transcript holds a Read of the run-folder file after its own last Write passes the unread-overwrite check.

## Comments
none
