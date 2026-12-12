---
type: "Change"
change_type: "changed"
title: "Escape sources write a findings JSON: seed verb, PR comment fields, prod attribution file"
description: "Escape sources write a findings JSON that the writer reads: a seed verb, PR comment commit and user fields, and a prod attribution file."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-11T17:35:55-06:00"}
seq: 13
kind: "fix"
components: ["script/fix-loop-end", "script/prod-escape", "skill/pr-comments"]
evidence: ["tests"]
watches: []
test: "tests/scripts/test_fix_loop_end.py::SeedAndEscapeTest.test_two_defects_in_one_file_log_two_rows_filled_from_the_seeded_findings"
---

## Change

fix_loop_end gains a seed verb that stamps a findings JSON (seeded_at, line_commit snapshot, stage from PR comment user_type) and an escape verb that hands the seeded file to log_escape. The old escape-spec path is removed. fetch-pr-comments keeps commit_id and user_type per comment and per review. prod_escape writes prod-escape-<merge12>.json on verdict ours in place of the log-escape fields line.

## Evidence

tests/scripts/test_fix_loop_end.py, test_prod_escape.py and test_log_escape.py cover the seed, escape and prod paths.

## Result

The model no longer types a row field; each escape source writes the findings JSON the writer reads.

## Watch

-

## Back-out

Revert the seed and escape verbs, the jq fields and the prod attribution file.
