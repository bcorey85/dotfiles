---
type: "Change"
change_type: "fixed"
title: "hillclimb reads agy transcripts and takes moments without a heredoc"
description: "hillclimb_reads.py moments takes --json lines, and transcript waste names agy run_command calls by CommandLine."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T16:00:13-06:00"}
seq: 11
kind: "fix"
components: ["script/hillclimb-reads", "script/hillclimb-waste", "skill/hillclimb"]
evidence: ["session"]
watches: []
test: ""
---

## Change

`hillclimb_reads.py moments` takes a repeatable `--json <line>` in place of stdin, and the reader brief shows that form. `transcript_waste.call_target` reads `CommandLine` after `command`.

## Evidence

session

## Result

agy reader subagents save moments without a heredoc, so prefix-allow approval matches. agy `run_command` calls show their command line in place of `true`.

## Watch

-

## Back-out

Revert the dotfiles commit on fix/agy-skills-and-hillclimb.
