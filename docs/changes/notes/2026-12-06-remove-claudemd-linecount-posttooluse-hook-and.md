---
type: "Change"
change_type: "removed"
title: "Remove claudemd_linecount PostToolUse hook and record 2026-12-06 docs-kind rulings"
description: "Remove the claudemd_linecount.py PostToolUse Write|Edit hook after the work hook census showed 93,565 fires, 34 spoke, and only 2 of 29 warnings followed by an edit to the same file."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-06T09:31:10-06:00"}
seq: 2
kind: "user-rule"
components: ["script/claudemd-linecount"]
evidence: ["census"]
watches: []
asked: "2026-12-06: user approved cutting claudemd-linecount.py after reviewing hook fire census and keeping calibration-guard.py."
---

## Change

- Delete `claude/.claude/scripts/gates/claudemd_linecount.py` and `tests/scripts/test_claudemd_linecount.py`.
- Remove `"claudemd-linecount"` from `RunGateTest.PORTED` in `tests/scripts/test_review_fixes.py`.
- Remove the `claudemd_linecount.py` PostToolUse `Write|Edit` hook registration from `claude/.claude/settings.json`.
- Record 2026-12-06 `docs-kind` rulings (`KEEP` for `2026-11-02-coder-updates-the-docs-a-fix-makes-stale.md`, `INCONCLUSIVE (kept)` for `2026-10-25-coder-hand-back-gate-lists-stale-comment-and-doc.md`).

## Evidence

Work hook census across 15,214 transcripts (toolkit repos excluded): `claudemd_linecount.py` spawned Python on 93,565 `Write|Edit` calls, spoke 34 times, and in `block-detail.txt` only 2 of 29 warnings were followed by an edit to the same file. `lib/steering_limit.py` stays for `steering_files.py` and `steering_answers.py`.

## Result

Every `Write|Edit` call skips spawning `claudemd_linecount.py`.

## Watch

None (hook deletion).

## Back-out

Restore `claude/.claude/scripts/gates/claudemd_linecount.py`, `tests/scripts/test_claudemd_linecount.py`, the `PORTED` entry in `tests/scripts/test_review_fixes.py`, and the `settings.json` PostToolUse `Write|Edit` registration from git.
