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
test: ""
---

## Change

- `lib/source_text.py` gains `line_texts`, which sorts each line's text into prose (comment and docstring lines, a
  trailing comment), code (text outside strings) and data (string text, lines of a multi-line data string, lines the
  caller names as data, such as shell heredoc bodies). A one-line triple-quoted string on its own line after `(`, `[`,
  `{`, `,` or `=` is data, by the same rule as a multi-line one.
- The gate classifies the file once. The marker check and the comment-block cap both read that split.
- Marker search by kind: the plan-path and provenance list searches prose, code and, outside test files and
  agent-evals checkouts, data; the other markers search prose and code with test-name arguments kept; the two
  eval-domain words search prose only and never in an agent-evals checkout. A JSON file's values are records: only
  its comment lines are searched.

## Evidence

census: 20 commits in 90 days on the gate, at least 6 moving whether a marker in a string counts; two sightings of a
block on a plan path held as data in an agent-evals script, where the edit had landed anyway.

## Result

Phase 1: the gate, source_text, sweep, shell-statement and review-fix test files pass unchanged (278 tests). The old
marker search reuses the new test-name split, so the repo has one copy of that loop.

## Watch

-

## Back-out

Revert the commit.
