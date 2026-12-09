---
type: "Change"
change_type: "changed"
title: "The jsonl row writer is named append-jsonl-row, and a ledger on PATH never stops its rows"
description: "telemetry/ledger-write is renamed telemetry/append-jsonl-row, every caller is updated, and a test pins that the escape, scan and spec-run writers append their jsonl row when a ledger binary is on PATH."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-08T18:50:44-06:00"}
seq: 9
kind: "fix"
components: ["script/telemetry", "skill/review", "skill/audit", "skill/peer-review"]
evidence: ["census"]
watches: []
asked: "2026-12-08: the user approved renaming the writer in the three skill/review scripts; it adds no code there and moves nothing onto review_core"
proof: ["2026-12-08 tests/scripts/test_append_jsonl_row.py run: 21 tests OK, append-jsonl-row appended each row to its jsonl file"]
test: "tests/scripts/test_append_jsonl_row.py::AppendJsonlRowTest.test_a_ledger_on_path_still_gets_each_row_appended_to_its_jsonl_file"
---

## Change

`claude/.claude/scripts/telemetry/ledger-write` is now `append-jsonl-row`; its stderr lines start `append-jsonl-row:`. This is a procedure change: every caller names the new path. The edited rule files are `claude/.claude/skills/audit/review.md`, `claude/.claude/skills/audit/skills.md`, `claude/.claude/skills/peer-review/SKILL.md`, `claude/.claude/skills/review/log-review-finding`, `claude/.claude/skills/review/log-review-metrics` and `claude/.claude/skills/review/review-scope`. The scripts `claude/.claude/scripts/telemetry/log-escape`, `claude/.claude/scripts/telemetry/log-scan`, `claude/.claude/scripts/telemetry/log-spec-run` and `claude/.claude/scripts/lib/_kv.sh`, `docs/toolkit-script-rules.md` and the tests name it too. The ledger branch was already gone from the writer: agent-evals #297 removed it. Before keeping it deleted, a repo-wide search outside `docs/changes` for `ledger query|write|init|log`, `command -v ledger` and `AGENT_LEDGER` found no reader or writer of the ledger in claude/, opencode/, omp/ or scripts/; the only hits are plan-format test fixture text. One new test runs log-escape, log-scan and log-spec-run with a `ledger` binary first on PATH and checks each appends its row to its jsonl file.

## Evidence

census

## Result

The writer's test file, the log-spec-run, log-review-metrics and telemetry-switch tests, the full suite and lint pass. The new test fails on the writer before #297, which sent the row to `ledger write` when a ledger was on PATH.

## Watch

-

## Back-out

Rename `append-jsonl-row` back to `ledger-write` across the callers.
