---
type: "Change"
change_type: "removed"
title: "Delete facade_module.py and patch script_core directly in tests"
description: "Delete lib/facade_module.py runtime module-subclassing glue and update tests to patch script_core directly."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-06T10:16:43-06:00"}
seq: 3
kind: "fix"
components: ["script/script-utils"]
evidence: ["tests"]
watches: []
test: "tests/scripts/test_script_utils.py::WorkTreeBlobRestoreTest.test_a_failed_atomic_write_returns_false_and_leaves_the_file_unchanged"
---

## Change

Deleted `claude/.claude/scripts/lib/facade_module.py` and removed its `install_facade` calls from `shell_command.py`, `script_utils.py`, `plan_format.py`, `review_loop_script.py`, and `full_check.py`, plus its entries in `tests/scripts/toolkit_paths.py` and `tests/scripts/test_adr_flow.py`. Updated the 14 `mock.patch.object` calls in `test_script_utils.py`, `test_review_loop_scope_guard.py`, and `test_review_loop_ruled.py` to patch `script_core` directly instead of relying on `gc.get_referrers` + dynamic `types.ModuleType` attribute forwarding.

## Evidence

`bash tests/lint.sh`, `python3 tests/duplicate_code.py`, and all 9 affected test files (`test_check_output`, `test_format_files`, `test_full_check`, `test_memory_sample`, `test_verify_common_review_ran`, `test_adr_flow`, `test_review_loop_ruled`, `test_review_loop_scope_guard`, `test_script_utils`) pass with 0 failures.

## Result

Split modules no longer mutate their own `__class__` at import time or walk `gc.get_referrers`; tests patch the defining module (`script_core`) directly.

## Watch

-

## Back-out

Revert the commit.
