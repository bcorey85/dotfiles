# Research Questions

1. How does `claude/.claude/scripts/gates/inline_interpreter_hint.py` decide between its answers (inline deny, foreground full-suite deny, cap rewrite, cap deny)? Trace the flow from the hook payload to the emitted decision.
2. How do `foreground_full_suite` and `background_deny_text` in `claude/.claude/scripts/lib/memory_cap_scope.py` classify a command as a full-suite run, and what text does the deny carry today?
3. What do `lib/uncommitted_change.py`, `lib/change_added_ranges.py`, `lib/source_paths.py` and `lib/git_raw_diff.py` return?
4. How do other gates resolve the repo and working folder a command runs in (`cd` targets, `git -C`, payload cwd) before reading git state (`lib/shell_directory.py`, `lib/shell_command.py`)?
5. How are test files under `tests/scripts/` named relative to the scripts under `claude/.claude/scripts/`, and what does `toolkit_paths.py` hold?
6. What commands do `tests/run.sh`, `tests/parallel_tests.py` and `tests/lint.sh` accept, and how do `lib/check_scope.py` and `lib/memory_cap_scope.py` recognize each form?
7. What test patterns exist in `tests/scripts/test_inline_interpreter_hint.py` and `tests/scripts/test_memory_cap_scope.py` for driving the hook with a payload, building a temporary git repo with a dirty tree, and asserting on deny text?
8. Where do `CLAUDE.md` and `docs/toolkit-script-rules.md` state the scoped-run rule, and what exact wording do they use for the scoped command?

## Exploration Map

- `claude/.claude/scripts/gates/inline_interpreter_hint.py` — hook entry and answer ordering
- `claude/.claude/scripts/lib/memory_cap_scope.py` — full-suite detection and deny text
- `claude/.claude/scripts/lib/check_scope.py` — command classification
- `claude/.claude/scripts/lib/uncommitted_change.py`, `claude/.claude/scripts/lib/source_paths.py` — change and path helpers
- `claude/.claude/scripts/lib/shell_directory.py` — folder a command runs in
- `tests/scripts/` — hook and scope tests, `toolkit_paths.py`
- `tests/run.sh`, `tests/parallel_tests.py`, `tests/lint.sh` — runners
- `CLAUDE.md`, `docs/toolkit-script-rules.md` — rule wording
