---
type: "Change"
change_type: "fixed"
title: "Match multi-file deletion lists and skip re-judging met rulings on unrelated fix passes"
description: "Match all paths in multi-file deletion findings (e.g. 'delete A and B', 'delete A, B and C'), and skip re-judging already-met rulings on later passes that touch none of their files."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-06T11:09:52-06:00"}
seq: 5
kind: "fix"
components: ["script/review-loop", "script/review-loop-script"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_review_loop_script.py::RulingCheckTest.test_an_unrelated_class_pass_after_a_met_ruling_skips_judge_while_undoing_it_is_caught"
queue: ["the-ruling-check-fails-a-later-fix-pass-for", "the-review-loop-reads-only-the-first-path-when-a"]
---

## Change

- Extended `names_deletion` in `review/review_loop_ruled_out.py` to match comma- and `and`-separated path lists (`delete A and B`, `delete A, B and C`, `delete the files A and B`) while still returning False for paths governed by another verb (`delete A and update B`).
- Tracked `met_ruling_files` in `review/review_loop_ruling_check.py`: once an earlier pass is judged `kept` for a ruling, later passes that touch none of that ruling's files skip re-judging it, while passes that do touch its files are still judged against it (with prompt guidance to check the current tree and judge `against` only if the pass undoes it).
- Updated `tests/folder_ceilings.json` for `review`.

## Evidence

census

## Result

`bash tests/lint.sh`, `python3 tests/duplicate_code.py`, `test_review_loop_coder.py` (60/60), and `test_review_loop_script.py` (400/400) pass.

## Watch

-

## Back-out

-
