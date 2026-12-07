---
type: "Change"
change_type: "fixed"
title: "agy sandbox mounts the hillclimb-reads state folder read-write"
description: "The agy settings copy allows write_file on ~/.local/state/hillclimb-reads, so sandboxed hillclimb readers write their run state without a BypassSandbox prompt."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T07:12:24-06:00"}
seq: 3
kind: "fix"
components: ["skill/hillclimb"]
evidence: ["session"]
watches: []
test: ""
---

## Change

`gemini/.gemini/antigravity-cli/settings.json` adds `write_file(/home/brandon/.local/state/hillclimb-reads)` to `permissions.allow`, matching the live agy settings the user edited on 2026-12-07. The agy sandbox mounts a `write_file` path read-write. The state path and Claude Code behaviour are unchanged. The reader brief already passes `next --quote` inline, with no heredoc.

## Evidence

session

## Result

agy hillclimb readers write `hillclimb-reads` state inside the sandbox. Not yet confirmed by an agy hillclimb run.

## Watch

-

## Back-out

Remove the allow line.
