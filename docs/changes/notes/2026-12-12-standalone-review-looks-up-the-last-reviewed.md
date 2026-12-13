---
type: "Change"
change_type: "fixed"
title: "Standalone review looks up the last reviewed commit"
description: "Standalone /review now looks up the last reviewed branch commit in saved credit and keeps the same diff base across rounds and resumes."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-12T20:22:13-06:00"}
seq: 52
kind: "procedure-rule"
components: ["skill/review", "script/review-credit", "script/review-driver"]
evidence: ["local replay", "test run"]
watches: []
asked: "2026-12-12: the user selected #505 to make standalone review find its previous base in a fresh session."
proof: ["2026-12-12: scratch/505_replay.py ran full_check.py and loop_credit.py record in an isolated Git repo. In a new process, review_credit.py standalone-base returned the credited commit 7966e454e rather than the branch merge base c8ed948d9. git diff and the untracked listing kept second.py, app.py, staged.py and tests/case.spec.ts but not first.py. source_paths.py returned the untracked test.", "2026-12-12: on fix/standalone-base-505 after a merge of master, review_credit.py standalone-base returned 7be74f36d, a folded commit based on 792bb0c59. The seven focused review, credit and merge test files passed all 97 tests."]
---

## Change

`claude/.claude/skills/review/SKILL.md` runs `python3 ~/.claude/scripts/lib/review_credit.py standalone-base '<repo>'` once on a new standalone review. It uses the JSON `base` for every round and saves it for resume. Explicit bases, phase reviews and `findings=` keep their own paths.

`claude/.claude/scripts/lib/review_credit.py` and `claude/.claude/scripts/review/review_driver.py` share the default selection. Start at the newest first-parent commit whose code matches a recorded review, otherwise the branch merge base. Fold in merged changes so reviewers see the branch’s own edits. If folding the reviewed commit conflicts, retry from the branch merge base. The command returns a reason alongside the base. It does not write credit. `claude/.claude/scripts/CLAUDE.md` names the owner.

## Evidence

Before the change, `check` reported only that the code had changed. A fresh session that fell back to the merge base included a file already reviewed. The replay used separate processes, disposable Git history and isolated credit records. No model ran.

## Result

The second review kept the newer commit, staged and unstaged edits and an untracked test. Credit for uncommitted work did not advance the base until a matching commit existed. A clean merge excluded the upstream-only file. A conflicting merge widened the diff to the branch; an unresolved conflict even at that base stopped the lookup. Torn credit, an amended commit and a different branch did not narrow the review. A narrow review still failed a whole-branch credit check.

With no branch merge base, the new command stops and asks for `base=<ref>` rather than silently omitting committed work. The headless driver retains its existing HEAD fallback.

## Watch

On the next standalone review that pauses for a ruling, compare the saved base with the resumed diff. The replay checked the command, not live model behavior.

## Back-out

Revert the command, driver delegation, owner line and skill change together. No credit data needs conversion.
