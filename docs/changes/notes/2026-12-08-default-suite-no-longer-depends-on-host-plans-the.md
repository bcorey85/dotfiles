---
type: "Change"
change_type: "fixed"
title: "Default suite no longer depends on host plans, the python3 shim or load"
description: "Three dotfiles suite tests that failed from machine state now run the same on any host: the real-plan sweep in test_verifier_rows waits for REAL_PLANS=1, the herdr python3 stubs exec a real interpreter, and the code_wait driver test waits for the driver's exit."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-08T13:49:27-06:00"}
seq: 8
kind: "fix"
components: ["script/parallel-tests"]
evidence: ["census"]
watches: []
test: ""
---

## Change

- `tests/scripts/test_verifier_rows.py` RealPlansTest runs only with `REAL_PLANS=1`, as `docs/toolkit-script-rules.md` says: the default run never reads `~/dev`. All three tests still run in the `REAL_PLANS=1 bash tests/run.sh` sweep.
- `tests/scripts/toolkit_paths.py` gains `REAL_PYTHON`, the running interpreter from `sys.base_prefix`. The python3 stubs in the herdr-lane-resume and herdr-worktree-watch tests exec it in place of `sys.executable`, which is the mise shim when Python found itself through one on PATH.
- `tests/scripts/test_code_wait.py`: the last wait call in the start-while-a-driver-runs test waits up to 20 s for the driver to exit.

## Evidence

census: five sessions on 2026-12-08 hit the real-plan failure; the shim failure was reproduced with `exec -a python3`, the wait race with a stub driver that sleeps after printing.

## Result

The four shim tests fail before and pass after under the shim reproduction; the wait test fails before and passes after under the slow-exit driver.

## Watch

-

## Back-out

Revert the commit.
