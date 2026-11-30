Plan review round 1 (unsharded), 2026-11-29. No test suite was run; the reviewer prototyped `full_suite_places` and `step_moves_directory` from the spec's text.

DUCK     Phase 1: Adds a suite-step place walk to `memory_cap_scope.py`, a new `one_script_change.py` (git-status pair rule and deny text), one `elif` in `inline_interpreter_hint.py`, hook tests, an owner line and a change note.
DUCK     Phase 2: Runs `/close-branch` over the diff, reruns the touched tests and lint, and waits for CI.

BLOCKER  Phase 1 step 2, `step_moves_directory`: a wrapper that moves the directory is still judged in the caller's folder, against AC6
         Evidence: AC6 says the suite still runs for "a wrapper that moves the directory". The spec covers only `wrapper_moves_directory` (env and sudo only, `lib/shell_command.py:1044-1058`) and `systemd-run --working-directory`. `program_words` and `step_is_full_suite` also peel `uv run`, `poetry run` and `docker exec/run` (`RUNNER_WRAPPERS`, `lib/shell_command.py:109`), and `systemd-run` has other options that change the place.
         Reading: From a toolkit checkout holding the pair, the plan's code denies a suite that runs somewhere else. `env --chdir` gave no place, as the plan intends.
         The shared property: the step runs somewhere other than `placed_commands`' `directory`.
         Two forms move the folder through the program's own flags: `npm --prefix`, `pnpm -C`, `yarn --cwd`, and `unittest discover -s <other repo>`.
         Not affected: `make -C`, `go -C`, `poetry -C`, `uv --directory ... run`, `nsenter`, `chroot`, `ssh`.
         Enumerated: 12 wrongly placed. Wrappers (8): `uv run --directory`, `docker exec`, `docker exec -w`, `docker run`, `systemd-run -M`, `--root-directory`, `-p WorkingDirectory=`, `--property=WorkingDirectory=`. Program flags (4): `npm --prefix`, `pnpm -C`, `yarn --cwd`, `unittest discover -s`. 12 is a floor.

GAP      Phase 1 step 3, `test_file_for`: the ticket's "its test file" becomes one file name, and scripts with a differently named test are never denied
         Evidence: the spec gives `tests/scripts/test_<stem>.py`. AC1 says "one script ... plus its test file". AC5 exempts only "another script's test".
         Reading: The narrowing has no entry in Decisions or Out of Scope. Record the cut as a ruling, or widen the match.
         Enumerated: 52 of 144 scripts have no exact-name test; a loose text search names 38 of those in at least one test file and 14 in none (it overcounts).

GAP      Phase 1 step 1 and Reuse Map: the listed test helpers ignore `ONE_SCRIPT_CHANGE_HOOK`
         Evidence: `run_hook_payload` and `run_hook_with_scope` hard-code `HOOK` (`tests/scripts/test_memory_cap_scope.py:27`, `:448-450`). `run_hook_payload` takes no `env`.
         Reading: The Agent-run criterion then runs the new hook. The old hook finds its lib through its own path, so it needs a worktree of `8186e3ea9`.

GAP      Phase 1 step 3, `script_and_test` and `deny_text`: only a failing `git status` is reported, though AC6 says a git error is
         Evidence: `git_output` and `work_tree_top` return None for a failure as for no repo.
         Reading: The plan must say how the cases are told apart, or say that only the status error is reported.

NIT      Phase 1 step 3: "Then the Q4 sentence" has no wording.

NIT      Phase 1 step 2: `bash $(git rev-parse --show-toplevel)/tests/run.sh` gives the place `/tests/run.sh`, because the substitution text is gone before `UNREAD_FOLDER` sees the word. The Doubt tests cover `$X` but not `$(...)`.

VERDICT: NEEDS CHANGES (1 blocker, 3 gap)
