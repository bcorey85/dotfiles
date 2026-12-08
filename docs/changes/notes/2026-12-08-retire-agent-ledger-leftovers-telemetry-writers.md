---
type: "Change"
change_type: "removed"
title: "Retire agent-ledger leftovers: telemetry writers local-only, check scripts and fake_ledger deleted, agent-cost SPEND removed, ledger_deferred renamed deferred_findings"
description: "The telemetry writers write only to their local jsonl files; the ledger check scripts, fake_ledger and the agent-cost SPEND view are gone, and ledger_deferred is now deferred_findings."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-08T08:46:38-06:00"}
seq: 5
kind: "user-rule"
components: ["script/telemetry", "script/agent-cost", "script/deferred-findings"]
evidence: ["judgment"]
watches: []
test: ""
asked: "2026-12-08: agent-ledger is deprecated, so remove its leftover code, tests and doc pointers from the toolkit"
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

The telemetry writers (`ledger-write`, `log-escape`, `log-scan`, `log-spec-run`, the review log writers) write only to their local jsonl files. `log-escape-check`, `log-review-check`, `_ledger.sh` and `fake_ledger.py` are deleted with their tests. `agent-cost` drops its SPEND section. `ledger_deferred.py` is renamed `deferred_findings`. The writers no longer pass `--local`, and `ledger-write` no longer accepts it; `ledger-write --local-path <type>` still prints a type's file for the audit lanes. `audit/review.md` replaces the paragraph that marked counts from the escapes, scans and plans files partial when a ledger was found with a rule that marks windows before 2026-12-08 partial on a machine that had one.

## Evidence

judgment

## Result

No script reads or writes the agent ledger; the remaining writers and their tests pass.

## Watch

-

## Back-out

-

