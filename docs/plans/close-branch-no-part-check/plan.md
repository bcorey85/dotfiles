# close-branch: a frontend-only change runs the nested package's own check

## Scope

- In: `claude/.claude/scripts/code/check_discovery.py`, `tests/scripts/test_check_discovery.py`, one change file under `docs/changes/`.
- Out: `full_check.py`, `full_check_gate.py`, `review_loop_scoped_tests.py` and their tests (another lane edits them), close-branch/SKILL.md, every CLAUDE.md.

## Phase Status

- [x] Phase 1: discover the nested package's check (risk: low)

## Phase 1: discover the nested package's check

Today a repo with `manage.py` and only `frontend/package.json` has a Python part and no package part, so a frontend-only change discovers no command. In `check_discovery.py`:

1. When the root package gives no package part, build one from each changed nested package folder (`nested_package_folders`), folders in sorted order, steps joined in the one `PACKAGE_PART`. A root package that gives a package part stays as it is.
2. Only a path that is neither a notes path (`notes_paths.is_notes_path` with the declared notes) nor a Python path (`source_paths.is_python_path`) selects a nested folder's commands. So a docs-only or notes-only change, and a Python file under `frontend/`, discover the same command as today.
3. A nested folder's steps, in order: its `lint` script, else eslint when a dependency; its type-check script, else `tsc --noEmit` when it has a tsconfig; its tests: the `test` script, else the runner its dependencies name. Tests are left out when the repo names its own test command (`guesses_tests` False), as for the other parts.
4. Reuse `gate_commands.package_script_command`, `package_binary_command` (None for npm in a subfolder: leave that step out), `typecheck_script_name`, `js_test_runner` and `package_manager`. The manager comes from the package folder's own lock file, else the root's. Share the step logic with `package_part_commands` instead of a second copy; root commands stay byte-identical.
5. Update the module docstring and the touched function docstrings.

Tests in `test_check_discovery.py`: the `FrontendInSubfolderTest` cases that expect None for a frontend change now expect the frontend command and still no `manage.py`. Add: lint, type check and test steps in order; pnpm lock in the package folder; no test step with a root `make test`; a frontend plus Python change runs both parts; a notes-only change under `frontend/` discovers no frontend step; a package with nothing to run discovers None. A deeper package folder `apps/web` with an empty package.json stays None. No change to `test_full_check.py`.

### Success Criteria

#### Automated Verification

- [x] The discovery tests pass - `python3 tests/parallel_tests.py test_check_discovery.py`
- [x] The full-check tests still pass - `python3 tests/parallel_tests.py test_full_check.py`

## Plan Deviations

- Item 4: an npm package's binary in a subfolder runs as `(cd <folder> && npm exec -- <tool>)` in place of being left out, and the phase gate (`gate_commands.script_package_commands`) picks a nested package's manager the same way. Both from the branch review; see 03-decisions.md.
