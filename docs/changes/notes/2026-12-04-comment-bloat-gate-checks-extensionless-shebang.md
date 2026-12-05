---
type: "Change"
change_type: "fixed"
title: "comment-bloat-gate checks extensionless shebang scripts"
description: "comment_bloat_gate.py reads the first line of extensionless files via lib/shebang.py and checks sh, bash, zsh, and python scripts with the matching comment leader."
generated: {"by": "claude-code/gemini-4-neon", "at": "2026-12-04T23:46:41-06:00"}
seq: 24
kind: "fix"
components: ["script/comment-bloat-gate"]
evidence: ["transcript read", "tests"]
watches: []
test: "tests/scripts/test_comment_bloat_gate.py::ShebangFileTest::test_a_bash_script_with_a_long_comment_block_is_blocked"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

Added `claude/.claude/scripts/lib/shebang.py` (`shebang_interpreter`) and `language_path_of` in `claude/.claude/scripts/gates/comment_bloat_gate.py` so extensionless files whose first line is a `sh`, `bash`, `zsh`, or `python*` shebang are checked with `.sh` or `.py` comment rules.

## Evidence

Seen on 2026-11-27: writing a new extensionless bash script under `scripts/.local/bin` with a 4-line header comment bypassed `comment_bloat_gate.py` because `CODE_FILE` only matched filename suffixes. Queue item: `comment-bloat-gate-skips-extensionless-shebang`.

## Result

Extensionless bash/sh/zsh/python scripts are checked for comment bloat and marker leaks; files without a shebang are still skipped. Verified by `test_comment_bloat_gate.py` (119 tests) and `test_shebang.py` (2 tests), 0 failed.

## Watch

None.

## Back-out

Revert the `language_path_of` edit in `claude/.claude/scripts/gates/comment_bloat_gate.py`, remove `claude/.claude/scripts/lib/shebang.py`, and revert the added tests.
