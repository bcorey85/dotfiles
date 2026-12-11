---
type: "Change"
change_type: "fixed"
title: "Skill and review prose names only commands and files that still exist after the ledger retirement"
description: "Skill and review-script prose no longer points at the retired ledger's commands, check scripts or the old deferred-findings tool name."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-08T09:10:35-06:00"}
seq: 6
kind: "fix"
components: ["skill/audit", "skill/close-branch", "skill/escape", "skill/review"]
evidence: ["judgment"]
watches: []
test: ""
---

## Change

Procedure and deletion edits only, no judgment rule: `audit/review.md` replaces the paragraph that marked counts from the escapes, scans and plans files partial when a ledger was found with a rule that marks windows before 2026-12-08 partial on a machine that had one; `close-branch/SKILL.md` runs `tools/deferred_findings.py` and drops the hung-ledger timeout note; `escape/SKILL.md` names the local escape files; `log-review-check` is deleted; `log-review-finding`, `log-review-metrics`, `review-scope` and `review-scope-check` drop the ledger key rename, the `--local` flag and the ledger test block from their headers and bodies.

## Evidence

judgment

## Result

Procedure rule, no meter run: each edit names a command or file. One real run per step on 2026-12-08: `deferred_findings.py` printed `deferred: none for dotfiles@refactor/retire-ledger-leftovers`; the audit step's jq over review-escapes.jsonl counted 123 eng-spec escape rows; `log-review-finding kind=run` appended its row to review-findings.jsonl.

## Watch

-

## Back-out

Revert the commit.
