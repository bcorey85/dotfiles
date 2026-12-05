---
type: "Change"
change_type: "fixed"
title: "Fix duplicate-check failures in git_preflight and shape_rust_sql"
description: "Resolve duplicate_code.py failures in git_preflight.py and shape_rust_sql.py that broke script-tests CI on master."
generated: {"by": "antigravity/gemini", "at": "2026-12-04T00:00:00-06:00"}
seq: 24
kind: "fix"
components: ["script/git-preflight", "skill/refactor"]
evidence: ["judgment"]
watches: []
test: ""
---

## Change

Renamed `run_git` to `preflight_git` in `claude/.claude/scripts/tools/git_preflight.py` (collided with `deferred_push_check.py`) and extracted `_skip_ws_and_line_comment` and `_scan_common_token` in `claude/.claude/skills/refactor/scripts/shape_rust_sql.py` so `_tokenize_rust` and `_tokenize_sql` share the common tokenizer code.

## Evidence

GitHub Actions `script-tests.yml` run `47485118616` failed `duplicate-check` on these two files on `master`.

## Result

`tests/duplicate_code.py`, `tests/lint.sh`, and `test_git_preflight.py`, `test_shape_clones.py`, and `test_duplicate_code.py` all pass.

## Watch

-

## Back-out

Revert this commit.
