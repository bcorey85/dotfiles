---
type: "Change"
change_type: "fixed"
title: "Review autofix respects the pre-commit Ruff pin"
description: "Review autofix uses the Ruff release pinned by ruff-pre-commit or leaves Python files alone when no installed copy matches."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-12T18:13:46-06:00"}
seq: 49
kind: "fix"
components: ["script/format-files", "script/review-driver", "script/full-check"]
evidence: ["test run", "local replay"]
watches: []
test: "tests/scripts/test_format_files.py::RunFormattersTest.test_review_autofix_writes_only_with_the_pre_commit_ruff_version"
---

## Change

`claude/.claude/scripts/lib/pre_commit_format.py` reads the revision of each `ruff-pre-commit` repo, not the revisions of other hooks. For a pin, `claude/.claude/scripts/lib/format_files.py` checks the version in `.venv/bin`, `venv/bin`, then on PATH. Both `ruff format` and `ruff check --fix` use the same matching binary. No match, conflicting revisions or a commit hash instead of a release: warn and skip both writes. Changed-file lint prefers the same version but can still report errors with PATH Ruff, explicitly passing `--no-fix` on pinned projects. Without a Ruff hook pin the existing PATH commands stand.

`claude/.claude/scripts/lib/gate_env.py` and `claude/.claude/scripts/code/gate_commands.py` share the existing virtual environment search order with the formatter. No installation, change to repository configuration or change to review credit.

## Evidence

Test run and local replay on temporary files. Before the fix, a review formatting pass with PATH Ruff 0.17.6 replaced `noqa: N815` with a suppression that Ruff 0.15.12 rejected with N815 and RUF102, even with the pinned binary in `.venv/bin`.

## Result

After the fix, the same file passed `ruff check --preview` with 0.15.12 before and after `review_driver.format_review_files` in all four setups. The available pin (local or PATH) also cleaned up extra blank lines. A mismatched host alone or with a mismatched local binary left even the extra blank lines alone. All four reported a planted undefined name. With `fix = true` the fallback lint reported an unused import without deleting it. The hook revision scan agreed with a YAML reader on 297 of 297 local configs, including 237 with Ruff pins. No benchmark was rerun.

## Watch

-

## Back-out

Revert the formatter selection, shared virtual environment list and regression test together. There is no state to migrate.
