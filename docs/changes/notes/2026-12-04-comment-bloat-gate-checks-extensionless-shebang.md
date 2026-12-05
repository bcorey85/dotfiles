---
type: "Change"
change_type: "fixed"
title: "comment-bloat-gate checks extensionless shebang scripts"
description: "comment-bloat-gate checks extensionless scripts whose first line is a sh, bash, zsh, or python shebang."
generated: {"by": "antigravity/gemini", "at": "2026-12-04T00:00:00-06:00"}
seq: 24
kind: "fix"
components: ["script/comment-bloat-gate"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_comment_bloat_gate.py::ShebangFileTest::test_shebang_scripts_are_checked_and_plain_extensionless_files_are_skipped"
queue: "comment-bloat-gate-skips-extensionless-shebang"
---

## Change

Added `claude/.claude/scripts/lib/shebang.py` (`shebang_interpreter`) and updated `comment_bloat_gate.py` so a file with no code suffix whose first line is a `sh`, `bash`, `zsh`, or `python*` shebang is checked with that language's comment rules instead of returning early.

## Evidence

Extensionless scripts under `scripts/.local/bin/` carry a bash or python shebang and were previously skipped by `CODE_FILE` suffix matching, allowing 4+ line non-kept comment blocks through.

## Result

Writes and edits to extensionless shell and python scripts are checked for private-workflow markers and unkept comment blocks, while extensionless files with no shebang remain skipped.

## Watch

-

## Back-out

Revert the `comment_bloat_gate.py` edit and remove `lib/shebang.py`.
