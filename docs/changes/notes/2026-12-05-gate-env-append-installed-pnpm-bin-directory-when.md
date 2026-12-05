---
type: "Change"
change_type: "fixed"
title: "gate_env: append installed pnpm bin directory when pnpm is off PATH"
description: "gate_env.check_env appends the first standard directory holding an executable pnpm when a JS/TS repo runs checks with pnpm off PATH."
generated: {"by": "antigravity/gemini", "at": "2026-12-05T09:19:14-06:00"}
seq: 3
kind: "fix"
components: ["skill/code", "shared/review-loop"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_gate_env.py::CheckEnvTest::test_a_node_repo_without_pnpm_on_path_appends_the_installed_pnpm_dir_after_pyenv_shims"
queue: "code-gates-fail-with-setup-fault-when-pnpm-is-off"
---

## Change

- `claude/.claude/scripts/lib/gate_env.py`:
  - Added `has_node_manifest(repo)` and `pnpm_bin_dir(repo, environment)` and called `_apply_pnpm_path` in `check_env(repo, env)`.
  - When a JS/TS repo (`package.json`, `pnpm-lock.yaml`, or `pnpm-workspace.yaml` in the repo or an immediate child directory) lacks `pnpm` on `PATH`, `check_env` appends the first standard directory holding an executable `pnpm` (`$PNPM_HOME`, `~/.local/share/pnpm`, `~/Library/pnpm`, Volta, mise, asdf, fnm, nvm, Homebrew, `/usr/local/bin`, or `<repo>/node_modules/.bin`), keeping `$PYENV_ROOT/shims` ahead on `PATH`.

## Evidence

judgment

## Result

`coder_gate.py`, `full_check.py`, `criteria_dry_run.py`, and `gate_commands.py` find `pnpm` without relying on the session `PATH` (`test_gate_env.py`: 30 tests OK).

## Watch

-

## Back-out

Revert the `gate_env.py` change.
