---
type: "Change"
change_type: "removed"
title: "Retire agent-ledger readers warnings and audit queries"
description: "Remove ledger_cli.py and switch ledger_deferred.py, verify_common.py, review_fix.py, claude-doctor.sh, and /audit lanes to read flat ~/.claude/*.jsonl directly."
generated: {"by": "agy/gemini-4-neon", "at": "2026-12-06T15:47:32-06:00"}
seq: 11
kind: "user-rule"
components: ["script/ledger-deferred", "script/verify-common", "script/review-fix", "skill/audit"]
evidence: ["user-ask"]
watches: []
test: ""
asked: "2026-12-06: Retire agent-ledger across dotfiles and agent-evals against TAO.md"
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

Deleted `claude/.claude/scripts/lib/ledger_cli.py`, switched `ledger_deferred.py` and `verify_common.review_ran` to read `~/.claude/review-findings.jsonl` via `script_utils.read_jsonl`, removed `missing_ledger_warning()` from `review_fix.py` and ledger checks from `claude-doctor.sh`, and updated `/audit` (`review.md`, `skills.md`) and `claude/.claude/README.md` to use flat JSONL logs.

## Evidence

User explicitly instructed retiring `agent-ledger` across `dotfiles` and `agent-evals` after reviewing it against `~/agent-evals/TAO.md`.

## Result

Zero toolkit readers invoke `ledger`, wait on exit-75 cache retries, or warn when `ledger` is absent.

## Watch

None (deletion / user-ruled retirement).

## Back-out

Revert the commit on `refactor/retire-ledger`.
