---
type: "Change"
change_type: "fixed"
title: "review_driver uses live coder_prompt and reads SKIPPED lines"
description: "The fix pass gets live coder_prompt (fence, SKIPPED line, scoped tests, files in scope, out-of-scope rule); a skipped finding is marked skipped, not fixed."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T09:51:01-06:00"}
seq: 10
kind: "fix"
components: ["script/review-core"]
evidence: ["none"]
watches: []
test: ""
---

## Change

`fix_prompt` calls `review_loop_prompts.coder_prompt`. `run_fix_step` reads `coder_report.skipped_issues` and passes the
skips to `review_core.py verify --skipped`, which gives them status `skipped`; round two's prior issues carry it.

## Evidence

None: a port of live settle_round_repair.

## Result

Not measured.

## Watch

None.

## Back-out

Restore the bullet-list fix prompt and drop `--skipped`.
