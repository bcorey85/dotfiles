---
type: "Change"
change_type: "fixed"
title: "Fix verify-prep help, GitHub full-check, receipt payload, and fast ledger fallback"
description: "verify-prep answers --help, passes local full-check receipts and GitHub Actions runs to plan-verifier, and read_ledger stops immediately on missing cache_meta."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-04T22:00:00-06:00"}
seq: 16
kind: "fix"
components: ["script/verify-prep", "script/verify-log", "agent/plan-verifier"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_verify_prep_shared_rules.py::VerifyPrepFullCheckAndHelpTest.test_verify_prep_uses_stubbed_gh_run_for_full_check"
queue: "verify-prep-takes-a-passing-github-run-of-the-head"
---

## Change

Batched four `verify-prep` / `script_utils` fixes:

- Answer `--help` / `-h` in `verify-prep` with its usage line and exit 0.
- Stop retrying immediately in `script_utils.read_ledger` when `ledger` exits 75 with `no cache_meta`, falling back to the local record with 0 s of pauses instead of 84 s.
- Include the passed local full-check receipt in `verify-prep`'s `plan-verifier` payload so the verifier does not rerun the full suite on a tree that just passed.
- Fall back to `gh run list` in `verify_common.full_check_state` when no local receipt exists, accepting a passing GitHub run on HEAD (or an earlier commit differing only in notes paths) and reporting running/failed runs as not done in the payload.

## Evidence

judgment

## Result

All four fixes pass unit and full-suite checks in `tests/scripts/test_verify_prep_shared_rules.py`.

## Watch

-

## Back-out

Revert the branch commit on `fix/verify-prep-batch`.
