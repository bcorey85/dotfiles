---
type: "Change"
change_type: "changed"
title: "The review loop reports stray files and no longer puts them back"
description: "The review loop's Step 5.2 lists each file a fix pass changed outside the round's files that no finding names, saves its diff to `<run folder>/round<r>-strays.diff`, and reports it in a new `strays:` result line in place of putting it back; /code, /review, /close-branch and /fix show a non-empty `strays:` line to the user."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-11T15:44:32-06:00"}
seq: 10
kind: "user-rule"
components: ["agent/review-loop", "skill/code", "skill/review", "skill/close-branch", "skill/fix"]
evidence: ["user rule"]
watches: []
test: ""
asked: "2026-12-11: the user ruled that the review loop stops putting back stray files and reports them instead, since the put-back reverts edits a fix needs"
proof: ["user ruling 2026-12-11: no stray put-back", "change note 2026-11-22-review-loop-puts-back-files-a-fix-pass-changed"]
unmeasured: "A step removal and a result-line format the user ruled; no rule-meter arm grades a put-back that no longer runs."
queue: "432"
---

## Change

- `_shared/review-loop.md` Step 5.2 (Strays) no longer puts a stray file back. It appends each stray's diff to `<run folder>/round<r>-strays.diff` and carries the file and that path to the result block.
- Strays are kept in `<state>`, and a `fix_removed_guard` put-back drops that pass's own entries from `strays`.
- The result block gains `strays: <one line each: file, and the diff path; none when no pass left one>`.
- The fix-coder prompt line that said a stray file may be put back after the pass is gone.
- The pre-pass tree stays: Step 5.3 (Guards) puts every file of the pass back on `fix_removed_guard`, and the stray listing diffs against it.
- `/review`, `/code`, `/close-branch` and `/fix` show each `strays` line that is not `none` in their report (`/code`'s `stop.md` or phase-end report, `/close-branch`'s recap, `/fix`'s `review-stop.md`). No new route or stop.

Reverses the prose-loop form of `2026-11-22-review-loop-puts-back-files-a-fix-pass-changed`. The scripts it added (`review_driver.py`, `review_core.py`, `stray_guard.py`) are unused and stay on disk for #395 phase 2.

Rule files edited: `claude/.claude/skills/_shared/review-loop.md`, `claude/.claude/skills/review/SKILL.md`, `claude/.claude/skills/code/SKILL.md`, `claude/.claude/skills/close-branch/SKILL.md`, `claude/.claude/skills/fix/SKILL.md`.

## Evidence

user rule

## Result

A fix pass's stray file stays in the tree and the user sees it named with its diff. No rule-meter run: see `unmeasured`.

## Watch

Joins the #395 two-week watch: in prose-loop runs, count `strays:` lines that are not `none` and whether the user kept or reverted each stray file, beside the escapes, asks and cost per kept fix `finding_value.py` reads.

## Back-out

Revert the commit.
