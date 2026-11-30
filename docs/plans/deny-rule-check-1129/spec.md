# A session-start check reports a deny rule missing from the live settings file

> Ticket: ./00-ticket.md (queue item a-check-fails-when-a-claude-code-deny-rule)
> Decisions: ./03-decisions.md
> Date: 2026-11-29

## Summary

A new `gates/deny_rule_check.py` compares the live `permissions.deny` list with the settings file that git tracks in the dotfiles clone, and prints each missing rule by name. `gates/calibration_guard.py`, already a SessionStart hook, runs it.

## Phase Status

- [x] Phase 1: The deny rule check (risk: low)

## Decisions

Reasons are in 03-decisions.md.

1. D1 Wiring — `calibration_guard.py` prints the report first, then its own note. Never with `--live`.
2. D2 Clone — the folder that holds `scripts/`, from the module's own `os.path.realpath`. Git is asked there. No clone prints nothing.
3. D3 Tracked copy — `settings.json` at HEAD and at the merge base of HEAD and `origin/master`; the rules of both, HEAD's first.
4. D4 Live rules — the rules of `settings.json` in the live config folder. `settings.local.json` there is gitignored, has no tracked copy and applies to one project only: it is not read.
5. D5 Live folder — the folder that holds `session_registry.sessions_dir()`: `$CLAUDE_CONFIG_DIR`, else the home config folder.
6. D6 A live `settings.json` that cannot be read as settings — the check counts none of its rules, so every tracked rule is named; the heading names the file.
7. D7 No live `settings.json` — print nothing.
8. D8 A failure inside the check — one stderr line, exit code unchanged (fail open).

## Constraints

- Read only. Never write a settings file. Read only `permissions.deny`; print rule strings and file paths only, never another key or value, and never text from a JSON error.
- No network. Each git call has a 2-second timeout.
- Python 3.10, standard library and the toolkit's own modules. Line length 120, complexity at most 10, named intermediates, early returns.
- Touch only the files named below. Never edit `settings.json`, or any CLAUDE.md except the one owner line.
- Tests read no real settings file and no real clone: fixture folders and a fixture git repo, and no `CLAUDE_CONFIG_DIR` from the environment.
- No full suite on this machine: no `tests/run.sh`, `full_check.py` or `unittest discover`. Every test command runs under `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=8G -p MemorySwapMax=0`, with output to a log file.

## External Contracts

- Claude Code SessionStart hook: plain stdout with exit 0 becomes session context. `calibration_guard.py` already relies on it.
- `script_utils.git_output(cwd, *args, timeout)`: the output, or None when git fails, is missing or times out.
- `calibration_guard.py --live [--session-pid]`: prints nothing; exit code unchanged.

### Acceptance Criteria

- **Criteria file**: `acceptance-criteria.md` beside the plan

## Phase 1: The deny rule check

### Changes Required:

#### 1. The check

**File**: `claude/.claude/scripts/gates/deny_rule_check.py` (new)

- `denied_rules(settings_text) -> list[str]`: the `permissions.deny` list. An absent `permissions` or `deny` key gives `[]`. Text that is not a JSON object, or a `permissions` that is no object, or a `deny` that is no list of strings, raises `SettingsFormError` (a `ValueError` whose text is fixed and holds nothing from the file).
- `tracked_rules(clone_folder) -> list[str]`: the rules of `git show HEAD:./settings.json` and of `git show <merge base>:./settings.json`, HEAD first, no repeats. A text git does not give adds nothing. With no `origin/master`, HEAD alone. A tracked copy that breaks the form raises through to D8.
- `live_rules(settings_file)`: the deny list of the live `settings.json`, or None when an OSError, undecodable bytes or a `SettingsFormError` says it cannot be read as settings.
- `missing_rules_report(live_folder, clone_folder) -> str`: "" when the live `settings.json` does not exist, git gives no tracked copy, or nothing is missing. Otherwise text that Claude reads: a heading that says git tracks these deny rules and the live file lacks them, one `  - <rule>` line per missing rule in tracked order, for a file that cannot be read as settings a heading that names the file and says the check counted none of its rules, and an instruction to tell the user and to change no settings file.
- `print_report()`: the entry point. Resolves D2 and D5, writes the report as UTF-8 bytes, and catches any `Exception` from the check with one stderr line that names the gate and the exception's type. A comment says it fails open.

#### 2. Wiring

**File**: `claude/.claude/scripts/gates/calibration_guard.py`: `main` calls `print_report()` before it looks for the lock, not with `--live`. Its import runs so that a broken import cannot stop the seed guard. The docstring names the second job.

#### 3. Tests

**File**: `tests/scripts/test_deny_rule_check.py` (new). Fixture live folder and a fixture git repo with `claude/.claude/settings.json` committed. Tests:

- one rule removed from the live file is reported by name, and no other rule is
- an unchanged file reports nothing
- a live rule the tracked copy lacks is no finding
- a rule moved to `settings.local.json` is reported; a broken `settings.local.json` is not read
- no clone reports nothing; a clone with no commit reports nothing; a repo that does not track the file reports nothing
- no live `settings.json` reports nothing
- broken JSON in the live file (subtests, also a list at the top, a `deny` string and invalid UTF-8): the note names the file, no text of the file is printed
- a rule dropped by a local commit that `origin/master` still holds is reported
- a rule on `origin/master` that HEAD never held is no finding
- a rule HEAD added that `origin/master` lacks, removed live, is reported
- an env value or another key of the settings never appears in the output
- the live files' bytes are unchanged after a report
- through `calibration_guard.py` by subprocess, with the gates and lib copied into the fixture clone: the missing rule prints and exit is 0; `--live` prints nothing; a broken tracked copy gives exit 0, empty stdout and one stderr line; the seed note still prints after the report; a `deny_rule_check.py` that fails to import leaves the seed note printed and exit 0; `CLAUDE_CONFIG_DIR` picks the live folder

**File**: `tests/scripts/test_calibration_guard.py`: `run_hook` drops `CLAUDE_CONFIG_DIR` from its environment. No other change.

#### 4. Notes

- `docs/changes/` — written by the main session.
- `claude/.claude/scripts/CLAUDE.md` — one owner line, written by the main session.

### Success Criteria

#### Automated Verification:

- [x] **Test-verified**: the new tests pass (RED before the change: unknown file) — `python3 tests/parallel_tests.py test_deny_rule_check.py`
- [x] **Test-verified**: the seed guard and its callers are unchanged (GREEN before the change) — `python3 tests/parallel_tests.py test_calibration_guard.py test_mutation_lock.py`
- [x] **Lint-verified**: lint passes — `bash tests/lint.sh claude/.claude/scripts/gates/deny_rule_check.py claude/.claude/scripts/gates/calibration_guard.py tests/scripts/test_deny_rule_check.py tests/scripts/test_calibration_guard.py`
- [ ] **CI-verified**: the GitHub script-tests run on the pushed hash is green.

#### Manual Verification:

- [ ] N/A: the tests run the real hook by subprocess.

**Size estimate**: about 120 source lines and 260 test lines.

## Testing Strategy

Real files and a real git repo in a temporary folder; no mock of git. The hook runs by subprocess.

## Plan Deviations

- 2026-11-29: Adopt plan change. Ruled by the session, not the user at 2026-11-29 08:39. No acceptance criterion changes, so the code wins. deny_rule_check.py `LIVE_FILE_NAMES` counts the user config folder's `settings.local.json` as live (D4); a reviewer reports Claude Code 2.1.332 does not read it as a user-wide file (not checked by a live session). If D4 is dropped, the check counts only the live `settings.json` and the moved-rule test is reversed.
- 2026-11-29: Adopt plan change. Ruled by the session, not the user at 2026-11-29 08:39. Same finding as above (D4 assumed `settings.local.json` rules are in force; code at deny_rule_check.py:19 and 70-82 counts that file; acceptance criteria: none).
- 2026-11-29: D4 overturned. Ruled by agent-evals-c3 (session 74021271), not the user. The check counts only the live `settings.json`; the moved-rule test is reversed. No criterion text changes: 03-decisions.md holds the reason and the reading of AC1.
