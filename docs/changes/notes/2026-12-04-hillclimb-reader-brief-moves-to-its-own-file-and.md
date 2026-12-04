---
type: "Change"
change_type: "changed"
title: "Hillclimb reader brief moves to its own file and drops non-defects"
description: "The hillclimb reader brief lives in skills/hillclimb/reader-brief.md so each reader launch is a one-line prompt, and readers list only real waste or defects."
generated: {"by": "antigravity/gemini-4", "at": "2026-12-04T11:57:01-06:00"}
seq: 4
kind: "user-rule"
components: ["skill/hillclimb"]
evidence: ["live reader check"]
watches: []
asked: "2026-11-30: move the hillclimb reader brief to a file named in a one-line prompt and stop readers returning checked non-defects or their own retries"
unmeasured: "Verified live with one Sonnet reader on a 2-turn synthetic fixture (check exit 0, 3/3 planted moments caught, 0 non-defects/self-retries); the full planted-waste recall bench is paused on bench/hillclimb-recall."
---

## Change

Extracted the inline reader brief from `skills/hillclimb/SKILL.md` into `skills/hillclimb/reader-brief.md` (reducing `SKILL.md` from 192 to 144 lines). Updated step 3 of `SKILL.md` to launch each reader with a one-line prompt naming `~/.claude/skills/hillclimb/reader-brief.md`, the run id, and the group. Replaced "however small" in `reader-brief.md` with an explicit rule to list no checked non-defect, no "looks fine" line, nothing the reader itself did, and no moment resting on a page outside its group.

## Evidence

Live Sonnet reader run started with the one-line prompt on a synthetic fixture with planted repeat waste and work defects; `test_hillclimb_skill_text.py` passes.

## Result

`hillclimb_reads.py check` exited 0 (`read 1 of 1 transcripts, 1 of 1 pages, every read page quoted`), `moments.jsonl` recorded all 3 planted moments (1 repeat, 2 defects) with 0 checked non-defects and 0 self-retries.

## Watch

Next multi-group hillclimb run: confirm readers finish all pages from the one-line prompt with zero checked non-defect rows.

## Back-out

Restore the inline reader brief in `skills/hillclimb/SKILL.md` and remove `skills/hillclimb/reader-brief.md`.
