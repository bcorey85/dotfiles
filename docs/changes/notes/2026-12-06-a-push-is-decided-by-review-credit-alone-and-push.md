---
type: "Change"
change_type: "fixed"
title: "A push is decided by review credit alone and push_branch is the one push path"
description: "A push passes on review credit alone; every autostash is denied; push_branch.py is the one push path; the open-asks count and the push_asks check are gone."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-06T23:34:03-06:00"}
seq: 45
kind: "fix"
components: ["script/git-discipline-gate", "script/push-branch"]
evidence: ["tests"]
watches: []
test: ""
---

## Change

- A push is decided by `review_credit.check_credit` only. The saved-HEAD stores, the notes-only exemption and the open-asks count (`CREDIT_OPEN_ASKS`) are removed.
- Every autostash is denied; the denial names `tools/push_branch.py`, the one push path, which refuses a protected branch first, fetches through the preflight, runs `rebase --rebase-merges --no-autostash` onto the moved remote branch (stopping on a dirty tracked tree) and pushes master in a direct-edit repo.
- The `push_asks` check is gone.
- `scripts/CLAUDE.md` owner lines follow the code, with new lines for `lib/direct_edit_repo.py`, `lib/suite_receipts.py` and `review/round_cap_coverage.py`.

## Evidence

tests

## Result

One push rule (review credit) and one push command. Older notes that name `push_asks` stay as history.

## Watch

-

## Back-out

Revert the push-gate commits; the saved-HEAD stores, notes-only exemption and open-asks check return.
