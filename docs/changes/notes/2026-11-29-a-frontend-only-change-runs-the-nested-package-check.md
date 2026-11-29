---
type: "Change"
change_type: "fixed"
title: "A frontend-only change runs the nested package's own check"
description: "In a repo whose only package.json sits in a subfolder, a change of that folder's files discovers the folder's lint, type check and tests instead of no command."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-29T08:22:00-06:00"}
seq: 4
kind: "fix"
components: ["script/check-discovery", "script/gate-commands"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_check_discovery.py::FrontendInSubfolderTest::test_a_frontend_package_gets_its_lint_type_check_and_test_steps_in_order"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`check_discovery.py` builds the package part from each changed nested package folder (sorted) when the root package gives no step. A path selects the folder unless it is a notes path, a Python path or a docs path that is not package source. The steps are the folder's lint script (else eslint), type-check script (else `tsc --noEmit` with a tsconfig) and tests (its `test` script, else the runner its dependencies name), run with the folder's own lock file's manager, else the root's. A repo that names its own test command gets no test step. An npm folder with no script for a step runs the tool as `(cd <folder> && npm exec -- <tool>)`. The phase gate (`gate_commands.py`) picks a nested package's manager by the same rule. The step logic is shared with the root package (`package_steps`), and root commands are unchanged. `and_steps` keeps an operator inside a parenthesised subshell in its own step, so `(cd frontend && npm exec -- vitest run)` is one step for the Expected red check and one receipt row.

A change of notes paths or of docs paths that are not package source, including a Markdown file under the folder, and a Python file under the folder, discover the same command as before. A package source file (JS, TS, CSS, HTML or JSON) in a docs folder under the package selects the folder.

## Evidence

Reproduced in a temp Django repo with `frontend/package.json` only: `full_check.py` on a frontend-only change printed `not run (the change touches no part of the discovered check)`, which the close-branch fallback does not match. The same run now gives the package's lint, type check and tests. No real branch is known to have closed this way.

Tests:

- `tests/scripts/test_check_discovery.py::FrontendInSubfolderTest::test_a_frontend_package_gets_its_lint_type_check_and_test_steps_in_order`
- `tests/scripts/test_check_discovery.py::FrontendInSubfolderTest::test_the_package_manager_is_the_folders_lock_file_else_the_roots`
- `tests/scripts/test_check_discovery.py::FrontendInSubfolderTest::test_a_repo_with_its_own_test_command_runs_it_and_no_frontend_test_step`
- `tests/scripts/test_check_discovery.py::FrontendInSubfolderTest::test_a_notes_only_change_under_the_frontend_folder_selects_no_frontend_step`

## Result

Without the change, a frontend-only change discovers no command and the first three tests fail. The notes-only test pins unchanged behavior.

## Watch

—

## Back-out

Revert the change; a frontend-only change in such a repo discovers no command again.
