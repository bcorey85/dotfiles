---
type: "Change"
change_type: "added"
title: "Register toolkit skills and support Antigravity CLI transcripts in hillclimb"
description: "Stow ~/.gemini/config/skills.json for agy skill discovery, add agy conversation and subagent transcript support to hillclimb scripts, and update hillclimb skill prose for agy."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-04T21:59:56-06:00"}
seq: 16
kind: "user-rule"
components: ["skill/hillclimb", "script/hillclimb-reads", "script/hillclimb-waste"]
evidence: ["user request"]
watches: []
test: ""
asked: "2026-12-04: register ~/.claude/skills in Antigravity CLI (agy) and make hillclimb scripts and skill prose read and audit agy conversation transcripts"
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

- Added `gemini` to `install/stow` (creating `~/.gemini/config` before stowing) and anchored the `exclude` patterns in `gemini/.gemini/config/skills.json` (`^\\.trash$`, `^_shared$`, `^synced$`) so all toolkit skills under `~/.claude/skills` register in `agy`.
- Added shared `claude/.claude/scripts/lib/agy_transcripts.py` to discover `~/.gemini/antigravity-cli/brain/<id>/.system_generated/logs/transcript.jsonl` and child `invoke_subagent` conversations.
- Wired `agy` transcript discovery, rendering, mechanical waste scanning, and token pricing into `api_error_stop.py`, `run_transcripts.py`, `transcript_pages.py`, `transcript_waste.py`, `hillclimb_reads.py`, and `moment_price.py`.
- Updated `claude/.claude/skills/hillclimb/SKILL.md` and `reader-brief.md` to support `invoke_subagent`, `send_message`, and explicit conversation IDs in `agy`.

## Evidence

User request on 2026-12-04. End-to-end verified on real `agy` transcripts (parsed 39 of 39 transcripts on disk; `hillclimb_reads.py list`, `hillclimb_waste.py`, `hillclimb_reads.py next`, and `moment_price.py` verified on a real multi-subagent `agy` conversation).

## Result

All 39 local `agy` transcripts parse cleanly across rendering, waste scanning, and pricing. `hillclimb_reads.py list` discovers top-level and child `invoke_subagent` transcripts with their roles.

## Watch

None.

## Back-out

Revert the branch commit; remove `gemini` from `install/stow` and delete `claude/.claude/scripts/lib/agy_transcripts.py`.
