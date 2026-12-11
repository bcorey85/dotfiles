---
type: "Change"
change_type: "changed"
title: "comment-bloat gate splits each line into prose, code and data"
description: "The comment-bloat gate sorts each line once into prose, code and data; markers count in prose and code, and the plan-path and provenance list also counts in string data of shipped non-test files outside agent-evals."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T09:19:28-06:00"}
seq: 9
kind: "fix"
components: ["script/comment-bloat-gate"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_comment_bloat_gate.py::test_a_plan_path_in_an_agent_evals_string_passes_but_one_in_its_comment_blocks"
---

## Change

- `lib/source_text.py` gains `line_texts`, which sorts each line's text into prose (comment and docstring lines, a
  trailing comment), code (text outside strings) and data (string text, lines of a multi-line data string, lines the
  caller names as data, such as shell heredoc bodies). A one-line triple-quoted string on its own line after `(`, `[`,
  `{`, `,` or `=` is data, by the same rule as a multi-line one.
- The gate classifies the file once. The marker check and the comment-block cap both read that split.
- Marker search by kind: the plan-path and provenance list searches prose, code and, outside test files and
  agent-evals checkouts, data; the other markers search prose and code with test-name arguments kept; the two
  eval-domain words search prose and test names only, never in an agent-evals checkout. A JSON file's values are records: only
  its comment lines are searched.
- The old per-context branches are deleted: `legacy_marker_rows`, `legacy_comment_lines_of`, `searchable_text`,
  `marker_hit` and `comment_numbers_of`.
- Both block messages (marker and comment-block cap) now say the edit is already in the file on disk and must be edited
  again to change it, before the listing of lines.
- The comment-block cap stays in this gate: no work log splits its blocks from the marker blocks.

## Evidence

census: 20 commits in 90 days on the gate, at least 6 moving whether a marker in a string counts; two sightings of a
block on a plan path held as data in an agent-evals script, where the edit had landed anyway.

Old gate (f9e60169c) against the new, scratch comparison. Tests set: 355 entries, 0 differ, parsed 355 of 355 in both.
Real corpus (dotfiles and agent-evals git-tracked files; `/node_modules/` paths dropped because the old gate's cap
check ran over 8 minutes on 200k-line bundles): 7702 entries, 52 differ, parsed 7702 of 7702 in both. All 106 differing
marker rows are old-blocks-new-passes, all in agent-evals checkout files, with no cap difference: plan path or provenance
in data of an agent-evals file, 99 rows (80 plan path in a one-line string, 18 plan path in a heredoc body, 1 `per the
plan` in a one-line string); general markers in heredoc bodies, 7 rows (Phase 1, Phase 2, Phases 1, decision ledger in
5 shell files). No unlabelled difference.

## Result

Phase 1: the gate, source_text, sweep, shell-statement and review-fix test files pass unchanged (278 tests). The old
marker search reuses the new test-name split, so the repo has one copy of that loop.

Phase 3: the new test fails on the old gate (the string case exits 2) and passes on the new one; no existing test is
edited or deleted. The gate, source_text, sweep, shell-statement and review-fix test files pass (279 tests), and
`tests/lint.sh` on the gate, its test file and this note exits 0.

## Watch

-

## Back-out

Revert the commit.
