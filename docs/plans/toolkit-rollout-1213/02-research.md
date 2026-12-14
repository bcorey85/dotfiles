---
date: 2026-12-13
git_commit: a3d9113f60e971dd63b917919f384f93cf372bbc
branch: fix/toolkit-rollout-595-593
topic: Repository and agent-toolkit submodule layout, runtime paths, stow and install behavior, tests, CI, pin automation, GitHub settings, release tags
tags: [research, stow, install, submodule, ci, release-tags, runtime-state]
status: complete
---

# Research: agent-toolkit submodule layout, install/stow behavior, CI and release tags

**Source locations used.**

- The `agent-toolkit/` directory in this worktree is empty (submodule not initialized). Submodule content was read from `/home/brandon/dotfiles/agent-toolkit`, whose HEAD equals the pinned commit `9f08104267f749155fc0e6e82100911391dc4b50`. Paths below prefixed `agent-toolkit/` refer to it.
- Paths prefixed `agent-evals:` are under `/home/brandon/agent-evals`.
- GitHub settings were read with `gh` on 2026-12-13.

## Findings

### 1. Directories, submodules and ignore rules

**Submodules**

- There is one submodule. `.gitmodules` declares `agent-toolkit` with `path = agent-toolkit` and `url = https://github.com/bcorey85/agent-toolkit.git`. No branch is set.
- It is pinned by a gitlink (mode 160000) at `9f08104267f749155fc0e6e82100911391dc4b50`. That commit carries tag `toolkit-2026-W50`.

**This repository**

- It has no top-level `claude/`, `pi/` or `gemini/` directory.
- `scripts/` holds `scripts/.local/bin/` (host scripts: herdr-*, vault-*, hunk-*, theme-mode and others), `scripts/.local/lib/`, `scripts/.local/share/no-agent-summary.js` and `scripts/mcp_auth`.
- Three tracked symlinks exist:
  - `AGENTS.md` → `CLAUDE.md`.
  - `.pi/APPEND_SYSTEM.md` → `../pi/.pi/APPEND_SYSTEM.md`. The target is not in this repository.
  - `opencode/.config/opencode/AGENTS.md` → `../../../claude/.claude/CLAUDE.md`. The target is not in this repository.

**The submodule's tracked content**

| Area | Content |
|---|---|
| `claude/.claude/` | `agents/`, `skills/`, `rules/`, `scripts/` (`code/`, `gates/`, `lib/`, `review/`, `telemetry/`, `tools/`, top-level `*.sh` gates), `hooks/herdr-agent-state.sh`, `CLAUDE.md`, `README.md`, `orchestration.md`, `settings.json`, `statusline-command.sh` |
| `claude/` | `.stow-local-ignore` |
| `pi/.pi/` | `APPEND_SYSTEM.md`, `agent/{settings.json,hooks.json,spark.json}`, `agent/extensions/` |
| `gemini/.gemini/` | `antigravity-cli/settings.json`, `config/{GEMINI.md,hooks.json,skills.json,hooks/claude-security-adapter.py}`, `statusline.sh` |
| `scripts/.local/` | `bin/{agent-cost,agy-settings-fold,lane-status}`, `lib/agent-script-cap.zsh` |
| Other | `opencode/.config/opencode/agents/` (3 files), `systemd/.config/systemd/user/tests.slice`, `zsh/.zshenv`, `install/tree-sitter-bash`, `tests/`, `docs/`, `.githooks/change-file-check`, `.github/workflows/` |

The submodule tracks no `.gitmodules` and no `.gitattributes`.

**Ignore rules in this repository (`.gitignore`)**

- General: `*.log`, `*.local.yml`, `__pycache__/`, `/docs/plans/`, `nvim/.config/nvim/lazy-lock.json` (lines 1-7).
- Generated configs: `herdr/.config/herdr/config.toml`, `starship/.config/starship.toml`, `hypr/.config/hypr/machine.lua` (lines 12-16).
- Claude rules (lines 22-56): `claude/.claude/*` is ignored with an allowlist.
- opencode: `node_modules`, `package.json`, `package-lock.json`, `bun.lock` (lines 60-63).
- `.pi-subagents/` (line 66).
- pi rules (lines 70-79).
- `docs/changes/*.md` built pages (lines 84-89).
- The `claude/` and `pi/` rules name directories this repository no longer has.

**Ignore rules in the submodule (`agent-toolkit/.gitignore`)**

- General: `__pycache__/`, `*.py[cod]`, `.ruff_cache/`, `.pytest_cache/`, `.venv/`, `.DS_Store`, `.env`, `.env.*`, `/docs/plans/` (lines 1-11).
- Claude (lines 17-46): `claude/.claude/*` is ignored except `agents/`, `skills/`, `hooks/`, `rules/`, `scripts/`, `output-styles/`, `CLAUDE.md`, `README.md`, `orchestration.md`, `settings.json`, `keybindings.json`, `themes/dredge{,-light}.json` and `statusline-command.sh`.
  - Re-ignored: `skills/synced/`, `skills/herdr/`, `skills/tuios/`, `skills/.trash/`, `policy-limits.json`, `.security-level`.
- `.pi-subagents/` (line 49).
- pi (lines 53-62): `pi/.pi/agent/{npm/,auth.json,sessions/,missions/,bin/,install/,models-store.json,pi-subagents/,extensions/pi-permission-system/logs/,powerline-footer/inbox.jsonl}`.
- `docs/changes/` built pages (lines 65-70).
- No rule names `gemini/`.

**Stow ignore files**

- `agent-toolkit/claude/.stow-local-ignore:1-12` ignores `.claude/{cache,debug,file-history,history.jsonl,ide,plugins,projects,session-env,shell-snapshots,todos,plans}`.
- `opencode/.stow-local-ignore:1-5` ignores the four opencode runtime entries.

**Observed on this machine.** The main checkout's `agent-toolkit/claude/.claude/` contains untracked runtime files inside the submodule work tree, for example `.credentials.json`, `history.jsonl`, `review-findings.jsonl`, `jobs/`, `daemon/`, `plugins/`, `code-stop-sessions/`, `backups/` and `security/agent-sdk-venv/`. Only file names were listed.

### 2. Runtime reads and writes under `~/.claude`, `~/.pi`, `~/.gemini`

#### Hook and statusline registration

**Claude (`agent-toolkit/claude/.claude/settings.json`)**

- Hooks are at lines 218-543. Every command is a path under `~/.claude/scripts/` or `~/.claude/hooks/herdr-agent-state.sh`.
- The statusline is `bash ~/.claude/statusline-command.sh` (lines 547-550).
- `cleanupPeriodDays` is at line 2 and `theme: custom:active` at line 608.

**pi**

- `agent-toolkit/pi/.pi/agent/hooks.json` calls `~/.claude/scripts/{bash-safety-gate.sh, gates/git_discipline_gate.py, block-credential-read.sh, write-edit-safety-gate.sh, gates/spec_budget_gate.py, gates/calibration_guard.py}`.
- `agent-toolkit/pi/.pi/agent/settings.json` reads `~/.claude/skills` (lines 2-6) and `~/.claude/agents` (lines 26-28). Lines 4-5 contain absolute `/home/brandon/.claude/skills/synced/...` excludes. It installs npm packages (lines 13-23).
- `pi/.pi/agent/extensions/protected-paths.ts:79-81` names `~/.pi/agent/auth.json`, `~/.claude/settings.json` and `~/.claude/settings.local.json`.
- `claude-rules.ts:55` reads the project's `.claude/rules`.
- `git-checkpoint.ts:22,44` uses `git stash create` and `apply` in the project.
- `extensions/pi-permission-system/config.json` sets `permissionReviewLog: true`. The matching `logs/` directory is gitignored.
- pi's own runtime entries under `pi/.pi/agent/` are those in the ignore list in section 1.
- `install/stow:123-126` states that pi writes a per-machine `deviceId` into `settings.json`.

**Gemini / agy**

- `gemini/.gemini/config/hooks.json` runs `python3 ./hooks/claude-security-adapter.py {bash|read|write}`.
- The adapter runs `~/.claude/scripts/*.sh` (`claude-security-adapter.py:24,101-109`), appends to `~/.claude/security-hook-block-log.jsonl` (lines 25, 46-58) and protects `~/.gemini/config/*` and the resolved `~/.claude/{scripts,hooks,settings.json}` (lines 214-236).
- `gemini/.gemini/config/skills.json` points at `../../.claude/skills`.
- `gemini/.gemini/antigravity-cli/settings.json:160-163` sets the statusline to `bash ~/.gemini/statusline.sh`.
- `gemini/.gemini/statusline.sh:16-17` sets `CLAUDE_CONFIG_DIR="${XDG_CACHE_HOME:-$HOME/.cache}/agy"` and pipes into `~/.claude/statusline-command.sh`.
- `install/stow:73-76` states that agy writes `config.json`, `mcp_config.json` and `projects/` into `~/.gemini/config`.
- `scripts/.local/bin/agy-settings-fold:2-3,16-17` states that agy replaces its `~/.gemini/antigravity-cli/settings.json` link with a real file on every save.
- `claude/.claude/scripts/lib/agy_transcripts.py:24-28` reads `$AGY_BRAIN_DIR`, else `~/.gemini/antigravity-cli/brain`.

**omp, opencode and editors (this repository)**

- `omp/.omp/agent/hooks/pre/claude-security-bridge.ts:43` uses `~/.claude/scripts`.
- `opencode/.config/opencode/opencode.jsonc:84-88` denies `~/.claude/{settings.json,settings.local.json,scripts,hooks}`.
- `opencode/.config/opencode/plugins/security-gate.js:5` lists `.claude/settings(.local)?.json` as a protected write path.

#### Paths under `~/.claude` and their definitions

Toolkit paths are relative to `agent-toolkit/claude/.claude/`.

| Path | Definition | Override |
|---|---|---|
| `review-findings.jsonl` | `scripts/telemetry/append-jsonl-row:83-84`; `scripts/lib/review_findings_file.py:12`; `scripts/review/deferred_push_check.py:31` | `REVIEW_FINDINGS_FILE` |
| `review-metrics.jsonl` | `append-jsonl-row:85` | `REVIEW_METRICS_FILE` |
| `review-escapes.jsonl`, `escape-text.jsonl` | `append-jsonl-row:86-87` | `REVIEW_ESCAPES_FILE`, `ESCAPE_TEXT_FILE` |
| `branch-recap-receipts.jsonl`, `spec-runs.jsonl`, `scan-runs.jsonl`, `skill-usage.jsonl` | `append-jsonl-row:88-91` | `BRANCH_RECAP_FILE`, `SPEC_RUNS_FILE`, `SCAN_RUNS_FILE`, `SKILL_USAGE_FILE` |
| `agent-usage.jsonl` | `scripts/telemetry/log_agent_usage.py:142` | `AGENT_USAGE_FILE` |
| `second-draft.jsonl` | `skills/review/log-review-metrics:57` | `SECOND_DRAFT_FILE` |
| `backend-perf-findings.md` | `skills/review/log-perf-finding:17` | `BACKEND_PERF_FILE` |
| `prod-escape-verdicts.jsonl` | `skills/escape/scripts/prod_escape.py:115` | `PROD_ESCAPE_VERDICTS` |
| `claude-comments.md` | `skills/cc/claude-comments-consume:24`; this repo `nvim/.config/nvim/lua/config/review.lua:85-88,148` | `CLAUDE_COMMENTS_FILE` (skill script) |
| `review-queue.jsonl` | this repo `nvim/.config/nvim/lua/config/review-queue.lua:38` (read line 56, write line 298) | none seen |
| `coder-gate.jsonl` | `scripts/code/coder_gate.py:130` | none seen |
| `coder-gate-sessions/` | `coder_gate.py:134,226` | none seen |
| `code-stop-sessions/` | `scripts/lib/code_stop_record.py:10,18` | none seen |
| `security-hook-block-log.jsonl` | `scripts/bash-safety-gate.sh:100`; `block-credential-read.sh:41`; `write-edit-safety-gate.sh:41` | none seen |
| `security-hook-shadow-log.jsonl`, `security-pilot-off` | `bash-safety-gate.sh:25,35`; `scripts/gates/inline_interpreter_hint.py:171-172` | none seen |
| `state/usage-limits.json` | `statusline-command.sh:52-53` | `CLAUDE_CONFIG_DIR` |
| `state/merge-gate/` | `scripts/lib/merge_gate_state.py:43-48` | a state-dir env var; `CLAUDE_CONFIG_DIR` |
| `state/review-gate/` | `scripts/lib/reviewed_tree.py:45` | |
| `state/handback/` | `scripts/review/handback_store.py:19` | yes (env) |
| `state/agent-reports/` | `scripts/code/code_wait.py:68` | |
| `state/quality-check/` | `scripts/gates/quality_check_cap.py:611` | |
| `state/settled-lessons/` | `scripts/gates/settled_lessons_hook.py:70` | |
| `state/format-changed/` | `scripts/gates/format_changed.py:122` | |
| `state/<name>` | `scripts/telemetry/branch_facts.py:70`; `scripts/lib/verifier_rows.py:565` | |
| `sessions/`, `projects/` | `scripts/lib/session_registry.py:28-43` | `CLAUDE_CONFIG_DIR` |
| `gate-env.json` (read) | `scripts/lib/gate_env.py:19,175` | `CLAUDE_GATE_ENV_FILE` |
| `calibration-lock.json` (read only, legacy) | `scripts/lib/calibration_lock.py:68-71` | |
| `orchestration.md` (read) | `scripts/gates/emit_orchestration.py:50` | |
| `agents/<name>.md` (read) | `scripts/agent-model-guard.sh:110` | |
| `CLAUDE.local.md` (read) | `scripts/lib/local_check.py:18` | |
| `themes/active.json`, `settings.json` `.theme` (written) | this repo `scripts/.local/bin/theme-mode:2062-2085` | |
| `skills/herdr/SKILL.md`, `skills/tuios/SKILL.md` (written) | `install/herdr:52-61`; `install/tuios` `install_skill` | |

The current calibration lock is outside `~/.claude`, at `<XDG state home>/claude-calibration/lock.json` (`calibration_lock.py:57-65`).

#### Other readers in this repository

- `scripts/.local/lib/toolkit-tools.bash:7-11`: `lanes.py`, `session_pane.py`, `push_branch.py` (overrides `HERDR_LANES_CLI`, `HERDR_SESSION_PANE`, `HERDR_PUSH_BRANCH_CLI`).
- `scripts/.local/lib/lane_core.py:46-52`, `herdr-lane-continue:45-51`, `herdr-wake-limited:83-89`: lib lookup order is `agent-toolkit/…`, then `claude/…`, then `~/.claude/scripts/lib`.
- `scripts/.local/lib/branch-review-base.bash:12`: `tools/branch-base`.
- `scripts/.local/bin/claude-bg:17`: `tools/notify`.
- `scripts/.local/bin/ccusage-breakdown:10` and `herdr-fleet:34`: `~/.claude/projects`.
- `zsh/.zshrc:302-373`: project-local `.claude/worktrees`.
- `git/.config/git/ignore:7`: `**/.claude/settings.local.json`.
- `install/memory-sample:25`: `~/.claude/scripts/tools/memory_sample.py`. Its log is `${XDG_STATE_HOME:-~/.local/state}/memory-sample/samples.jsonl` (`memory_sample.py:7,32-34`).

#### Path references to the pre-submodule location

`agent-toolkit/claude/.claude/scripts/lib/steering_files.py:124,145` builds `~/dotfiles/claude/.claude/...`.

### 3. How `install/stow` creates links

**Caller.** `setup:50` runs `"$DOTFILES_DIR/install/stow" "$PLATFORM"`, after `deps` (line 44), `tree-sitter-bash` (46) and `fonts` (48).

**Sequence (`install/stow`)**

1. `set -e`. `cd` to the repo root (lines 2, 19-20).
2. Sets local git config `submodule.recurse true`, `pull.rebase false`, `pull.ff only` (lines 24-26).
3. Moves pre-existing **real** (non-symlink) targets to `.backup.<timestamp>` (lines 30-66):
   - `~/.config/nvim` (directory)
   - `~/.zshrc` (file)
   - `~/.claude` (directory)
   - `~/.config/opencode` (directory)
   - zed `settings.json` and `keymap.json` (only if `~/.config/zed` is not itself a link)
   - `~/.config/hypr` (arch only)

   The `~/.claude` condition is `[ -d ~/.claude ] && [ ! -L ~/.claude ]` (line 40). It runs on every invocation.
4. Pre-creates real directories so stow links per file: `~/.config/tuios/config.d` (71), `~/.gemini/config` and `~/.gemini/antigravity-cli` (75-76), and `~/.config/systemd/user` on non-mac (100).
5. Builds the package list: `nvim scripts zsh opencode omp ghostty kanata starship git lazygit herdr tuios zed ripgrep` (81). It adds `hypr quickshell gtk qt` on arch (85), `aerospace` on mac (95) and `systemd` elsewhere (101).
6. Runs `stow -R "$pkg"` one package at a time. It gives no `-d` or `-t`, so the stow directory is the repo root and the target is its parent. Stderr goes to `/tmp/stow-$pkg.err`, and a failure is appended to `FAILED` (108-117).
7. If `agent-toolkit/.git` exists (line 122):
   - Sets `filter.pi-settings.clean/smudge` in the submodule (125-126).
   - Runs `agy-settings-fold` (130).
   - Removes old links (133-156).
   - Runs `stow -d "$TOOLKIT_DIR" -t "$HOME" -R` for `claude gemini pi scripts` (158-167).

   With no checkout, the whole block is skipped without a message.
8. If `FAILED` is non-empty: prints `Unstowed packages:` and a hint, then `exit 1` (170-174). The steps below are then skipped.
9. Runs `systemctl --user daemon-reload` on non-mac (178-184), then `check-script-links` (187).
10. Creates the mac-only Ghostty and lazygit links, backing up real files first (190-218). `exit 1` if links were missing (220).

**Old-link cleanup (lines 133-156)**

- Candidates:
  - `~/.claude`, `~/.pi`
  - `~/.local/bin/{agent-cost,agy-settings-fold,lane-status}`
  - `~/.local/lib/agent-script-cap.zsh`
  - `~/.gemini/antigravity-cli/settings.json`
  - `~/.gemini/config/*`
- Only symlinks are considered (`[ -L ]`).
- A candidate is removed when `readlink -f` resolves under `$DOTFILES_DIR/{claude,gemini,pi,scripts}/`, or the raw `readlink` text matches `*dotfiles/{claude,gemini,pi,scripts}/*`.
- The raw-text match does not depend on the target existing.
- The list has no entry for other links under `~/.local/bin` or `~/.local/lib`.

**Stow 2.4.1 behavior (`/usr/share/perl5/vendor_perl/Stow.pm`, installed on this machine)**

| Situation at the target | Behavior | Lines |
|---|---|---|
| Absent | One link is created. For a directory this is a directory-level (folded) link | 650-661 |
| Real directory | Recurses, producing per-file links | 615-629 |
| Real file | Conflict ("neither a link nor a directory"), unless `--adopt` (not used here) | 631-647 |
| Link not owned by the current stow directory | Conflict ("existing target is not owned by stow") | 537-550 |
| Stow-owned link to a directory, from another package | Unfolded into a real directory, then both packages are linked into it | 566-587 |
| Stow-owned link whose destination does not exist | Replaced ("replacing invalid link") | 597-602 |
| Package source is an absolute symlink | Conflict | 504-515 |

- `-R` unstows then stows. During unstow, dangling stow-owned links are removed in target directories the package has (`unstow_contents` 838-840, `cleanup_invalid_links` 1155-1220, `unstow_link_node` 920-958). Absolute links are ignored.
- A `.stow-local-ignore` in a package **replaces** the global and built-in ignore lists (`get_ignore_regexps` 1515-1542). The built-in list includes `\.git`, `\.gitignore`, `\.gitmodules` and `^/README.*`.
- The comment at `install/stow:104-107` states that a single conflict aborts the whole stow run.

**Related mechanisms**

- `install/check-script-links:21-42` compares each file in `scripts/.local/bin` (this repository only) with `~/.local/bin/<name>` using `-ef`. It reports the unlinked names and exits 1. A dangling link counts as unlinked.
- `.githooks/post-merge` runs `stow -R -t "$HOME" scripts` when `check-script-links` fails. It does so only in the main worktree and when `~/.local/bin` already links into this checkout (lines 20-64 and `main`). It always exits 0.
- `agy-settings-fold` (lines 19-64):
  - Exits 0 if the live file is a link or absent.
  - Exits 1 without `jq`, or if `$HOME` strings remain after merging.
  - Otherwise writes the merged repo file, moves the live file to `.backup.<ts>` and runs `stow -d … -R gemini`.

### 4. How install and toolkit scripts change existing files, re-runs, messages and errors

**Shared convention.** Most `install/` scripts use `set -e` and define `print_success` (green `✓`), `print_error` (red `✗`) and `print_info` (yellow `→`). `install/completions` defines only `print_success`.

| Script | Changes to existing state | On re-run | Skip or failure |
|---|---|---|---|
| `stow` | backups (`mv`), `rm -f` of old links, `stow -R` | re-links; backs up any real target again | per-package failures collected, then `exit 1` |
| `check-script-links` | none | read-only | `exit 1` naming each unlinked script |
| `tree-sitter-bash` | installs `~/.local/share/tree-sitter/lib/bash.so` (105-106) | skips when `bash.so.version` matches; `--update` forces (72-74) | `exit 1` on missing tools (51-69); temp dir `trap` (86) |
| `herdr` | `install -m 755` over `~/.local/bin/herdr` (105-106); overwrites skill (58-59) | "already installed", but plugins and skill still run (63-67); `--update` reinstalls | checksum mismatch or unsupported platform exits non-zero |
| `tuios` | same pattern (111-112); runs `theme-mode tuios` | same as herdr (75-80) | prints an error and returns when herdr is absent |
| `hunk` | `npm install -g hunkdiff` (34); removes repo links at `~/.config/hunk{,/extensions}`; rewrites `config.toml` | "already installed"; config unchanged if `cmp` matches | `exit 0` without mise or node (20-28); prints an error on an unsafe TOML shape |
| `gh-dash` | gh extension install | "already installed" | `exit 0` without gh or auth |
| `zsh-plugins` | `git clone` into `~/.zsh/plugins` | skips existing directories | `set -e` |
| `starship`, `nvm`, `mise` | curl installers; `mise use -g` | "already installed" or "already manages" | `mise` exits 0 when absent |
| `completions` | overwrites `~/.zsh/completions/_{just,herdr,tuios}` | rewrites | `set -e` |
| `claude-plugins` | `claude plugin marketplace add` and `install` | errors swallowed with `\|\| true` (22, 31) | `exit 0` without claude |
| `zsh` | `chsh` | "already the default" | prints an error if chsh fails |
| `hyprland` | `ln -sf` to `~/.config/hypr/machine.lua` (35) | skips if the file exists (`-f`, 22-25) | `exit 0` without hyprctl |
| `wifi-be200` | `sudo install` to `/etc/modprobe.d/iwlwifi.conf` (35) | `cmp` match skips (29-32) | `exit 0` off Linux or without the card |
| `daily-recap`, `weekly-recap`, `memory-sample`, `herdr-wake-limited` | overwrite the wrapper, plist or systemd units; `launchctl unload` then `load`, or `daemon-reload` and `enable --now` | rewrites and reloads | `exit 0` when prerequisites or a user service manager are missing |
| `fonts` | downloads and unzips; `rm` of the temp asset (36); brew and pacman installs | "already installed" | usage error `exit 1` |
| `deps` | package installs; `ln -sf` for `bat` and `fd` only if the command is absent (55-56) | package manager idempotence, `command -v` guards | a failing AUR build prints an error and continues |

- `setup` calls none of `nvm`, `daily-recap`, `weekly-recap` or `herdr-wake-limited`. It calls `memory-sample` only on arch (`setup:69-70`).
- Usage text in messages names `./setup-claude-plugins` (`claude-plugins:16`), `./setup-deps` (`deps`) and `./setup-fonts` (`fonts:17`). None of these files exists in the repository listing.

**Toolkit scripts that change or remove existing items**

- `agy-settings-fold` (see section 3).
- `land_lane.py`: merges, pushes, removes the remote lane branch (`lane_pr.py:150-168`, lease-protected) and pulls `<main>` with `--ff-only`.
- `merge_gate_revert.py`: reverts a landed merge and pauses the gate.
- `append-jsonl-row`: append only; creates the parent directory (line 182).
- `theme-mode`: writes through symlinks via `resolve_write_target` and `mktemp_beside` (`theme-mode:95-110`).

### 5. Tests for install, stow and symlinks

**Discovery and running (`tests/run.sh`)**

- It runs `tests/lint.sh` first (line 36). Exit 2 (no ruff) stops the run.
- It runs `tests/parallel_tests.py` (line 80), or `tests/suite_parts.py run I/N` for `--part` (line 78).
- `build_jobs()` globs `tests/scripts/test_*.py` (`parallel_tests.py:86`). Each file is its own process, `nproc` at a time. Each is loaded with `unittest.defaultTestLoader` (lines 67-79).
- Workers get a fixed global git config (`parallel_tests.py:103-127`).
- A markdown-only change narrows the set (`tests/changed_scope.py`).
- A suite receipt is written through `agent-toolkit/.../suite_receipt.py`, else `~/.claude/...` (lines 43-49, 95-98).

**Tests in this repository**

| File | Subject | Fake home and repository |
|---|---|---|
| `tests/scripts/test_check_script_links.py` | `install/check-script-links` | `TemporaryDirectory` as `HOME`; symlinks into the real `scripts/.local/bin`; env is only `PATH` and `HOME` (19-31). Cases: all linked, relative links, folded target dir, missing, elsewhere, dangling |
| `tests/scripts/test_install_hunk.py` | `install/hunk` extension step | temp `home/` plus a `bin/mise` stub exiting 0 (20-41); runs the real repo script. Cases include folded config-dir link, link into repo, real dir, foreign link, second run |
| `tests/scripts/test_post_merge_hook.py` | `.githooks/post-merge` and real `stow` | temp home holding `home/dotfiles`, a git repo with copied `check-script-links`, hook and lib; runs `stow -R -t <home> scripts` (27-63); `STOW` stub for call logging (73-); skipped without stow (25). Line 154 also asserts that CI installs stow |

- No test file in `tests/scripts` runs `install/stow`.
- Other symlink-related tests: `stubs.py:47-61` (`run_through_stow_symlink`), `test_theme_mode.py:56-67` (stowed Claude settings link), `test_zshrc.py:27`, `test_herdr_worktree_lane_start.py:451-461`.

**Submodule tests**

- `agent-toolkit/tests/scripts/test_agy_settings_fold.py:28-46`: temp `home/` and `dotfiles/` trees, a copy of the script, and a stub `stow` on `PATH` that logs its arguments. `AGY_SETTINGS_FOLD` overrides the script path.
- `agent-toolkit/tests/` has its own `run.sh`, `parallel_tests.py` and `suite_parts.py`. A search of its tests for `install/` and `stow` found no test of an install or stow script.

**How this repository's tests find the toolkit.** `tests/scripts/toolkit_paths.py:14-18` uses `claude/.claude` if present, else `agent-toolkit/claude/.claude`. `TOOLKIT_CLAUDE_DIR` overrides it.

### 6. GitHub workflows

#### This repository

**`.github/workflows/script-tests.yml`**

- Triggers: `workflow_dispatch`, and `push` with `branches-ignore: master` (lines 3-9).
- Permissions: `contents: read` (11-12).
- Concurrency: `script-tests-${{ github.ref }}`, cancel in progress (14-16).
- Job `part`: a 6-way matrix, `fail-fast: false`. Checkout uses `submodules: recursive`, with Python 3.12, ruff 0.17.6, ripgrep, zsh and stow. It links `~/.claude` to `agent-toolkit/claude/.claude` (47-48) and runs `tests/run.sh --part`.
- Job `script-tests`: `needs: [part]`, `if: always()`. It fails unless every part succeeded, then runs `suite_parts.py check` (57-82).
- No token or secret is passed. It creates no tag or release.

**`.github/workflows/ai-review.yml`**

- Trigger: `issue_comment` created.
- Condition: the comment is on a PR and the author association is OWNER, MEMBER or COLLABORATOR.
- Permissions: `contents: read`, `pull-requests: write`, `issues: write`.
- Step: `The-PR-Agent/pr-agent`, pinned to a SHA, with `secrets.GITHUB_TOKEN`, `secrets.OPENCODE_API_KEY` and `vars.OPENCODE_MODEL`.

#### Submodule

**`agent-toolkit/.github/workflows/script-tests.yml`**

- Same triggers, permissions and concurrency as this repository's.
- Job `part`: 6-way matrix with `persist-credentials: false`. It also installs tree-sitter packages and a pinned tree-sitter CLI, builds the grammar, and links `~/.claude` to `claude/.claude`.
- Job `macos`: builds the grammar and runs a named list of parser and gate tests.
- Job `script-tests`: `needs: [part, macos]`, `if: always()`.
- It creates no tag or release.

**`agent-toolkit/.github/workflows/toolkit-release.yml`**

- Trigger: `workflow_run` of `script-tests`, type `completed`, branches `master` (lines 3-7).
- Permissions: `contents: write` (10-11). Concurrency: `toolkit-release`.
- Job `tag`, condition (17-21): conclusion is success, the triggering event is `workflow_dispatch`, the head repository equals this repository, and the head branch is the default branch.
- Token: `GH_TOKEN: ${{ github.token }}`. There is no checkout.
- Steps (29-43):
  1. Exit if `master` has moved past the tested sha.
  2. Name the tag `date -u +toolkit-%G-W%V`.
  3. Exit if `refs/tags/<tag>` exists.
  4. Otherwise `POST git/refs` for the tag at the tested sha.
- It creates a lightweight tag ref only, with no GitHub Release.

**Tag history in this repository.** `toolkit-release.yml` was added here in `475f47164` and deleted in `551dd35f7` (#510).

**What dispatches `script-tests` on `master`.** After landing, `land_lane.py`'s `watch_after_landing` (lines 535-546) calls `merge_gate_revert.watch_merged_head`. That function dispatches the test workflow on the base branch (`merge_gate_revert.py:284-304`, `github_run.py:186-194`). Neither workflow has a `schedule` trigger, and pushes to `master` do not start `script-tests`.

**Recent submodule runs.** A `workflow_dispatch` `script-tests` run on `master` at `9f08104` succeeded on 2026-12-13T23:54Z, followed by a successful `toolkit-release` run.

#### agent-evals (context)

`agent-evals:.github/workflows/suite.yml` checks out `bcorey85/dotfiles` and `bcorey85/agent-toolkit` with no `ref`, and links `~/.claude` to the toolkit (lines 26-57).

### 7. Submodule pin, PR and merge automation, repository settings

**Pin readers and writers**

- `install/stow:24-26` sets `submodule.recurse=true` and ff-only pull. The toolkit README (lines 14-16) says plain `git pull` then updates both.
- `install/stow:122` reads only whether `agent-toolkit/.git` exists.
- Both CI checkouts in this repository use `submodules: recursive`.
- `agent-toolkit/README.md:5` documents the pin.
- Searching both repositories' scripts, workflows and hooks, plus `agent-evals:bin` and its workflows, for `submodule update|init|add|sync|foreach` found **no** script or job that changes the pin or opens a pin-bump PR.
- The only commit in this history that touches `agent-toolkit` or `.gitmodules` is `551dd35f7`.
- Generic gitlink handling (not pin management): `scripts/.local/lib/worktree_prune_eval.py:455-494` (prune keeps a tree holding a populated submodule), and `agent-toolkit` `lib/git_raw_diff.py:5`, `lib/uncommitted_change.py`, `lib/reviewed_tree.py`.

**PR and merge automation (all in the submodule)**

- `tools/lane_pr.py`: `open_pr` runs `gh pr create` (lines 95-106). `merge_tested_pr` calls `PUT pulls/<n>/merge` with `merge_method=merge` and the tested sha (234-249).
- `landing_policy` (222-231) requires `native_landing_rules`: a `pull_request` rule allowing merge, `non_fast_forward` and `required_status_checks` (207-219). The private queue repo is the exception.
- `tools/land_lane.py`: steps are documented at lines 4-33 of its docstring. It waits for a green test workflow on the exact lane head.
- `tools/merge_gate.py`: docstring steps at lines 1-55. Protected paths are listed in `lib/merge_gate_paths.py:14-30` (landing scripts, `settings.json`, registered PreToolUse hooks, `.githooks/`, `.github/workflows/`).
- `settings.json:150` denies `Bash(gh pr merge:*)`.
- None of these uses GitHub's auto-merge feature.

**GitHub settings**

| | `bcorey85/dotfiles` | `bcorey85/agent-toolkit` |
|---|---|---|
| Visibility / default branch | public / master | public / master |
| Classic branch protection | none (404) | none (404) |
| Ruleset `master` (targets `~DEFAULT_BRANCH`, active) | id 21839551 | id 29430585 (created 2026-12-13) |
| Rules | deletion, non_fast_forward, required_status_checks, pull_request | same four |
| Required check | `script-tests` (integration 15368) | `script-tests` (15368) |
| Strict (up to date) policy | false | false |
| Required approvals | 0 | 0 |
| Allowed PR merge methods | merge, squash, rebase | merge, squash, rebase |
| Bypass actors | RepositoryRole id 5, `always` | RepositoryRole id 5, `always` |
| `allow_auto_merge` | **true** | **false** |
| `allow_update_branch` | true | false |
| `delete_branch_on_merge` | true | true |
| Default workflow permissions | read; cannot approve PRs | read; cannot approve PRs |
| Secrets / variables | `CLAUDE_CODE_OAUTH_TOKEN`, `OPENCODE_API_KEY`; `OPENCODE_MODEL` | none listed |
| Active workflows | AI Review, script-tests | script-tests, toolkit-release |

- The comment in both `script-tests.yml` files says "Strict branch protection needs this check". The ruleset value is `strict_required_status_checks_policy: false`.
- PR #140 (this branch) is open in dotfiles with no auto-merge request.

### 8. Release tags and labels named `toolkit-YYYY-Www`

**Existing tags**

| Repository | Tag → commit |
|---|---|
| `bcorey85/agent-toolkit` | `toolkit-2026-W50` → `9f08104` (the pinned commit) |
| `bcorey85/dotfiles` | `toolkit-2026-W50` → `792bb0c5` (merge of PR #100, 2026-12-12, before extraction) |

- Both repositories have no GitHub Releases, and no GitHub issue label matching the name. dotfiles also has tag `rule-meter/CB05`.
- A label query of `bcorey85/agent-evals` showed no `toolkit-YYYY-Www` label.

**Writer of tags:** `toolkit-release.yml` only. It works against `$GITHUB_REPOSITORY`, which is `bcorey85/agent-toolkit`, through the REST API.

**Reader of tags:** `agent-toolkit/claude/.claude/scripts/telemetry/append-jsonl-row`

- `toolkit_revision()` (lines 104-113) reads the **local git checkout that contains the script**. It does `cd -P "$script_dir/../.."`, which follows the stowed `~/.claude` link physically.
- It unsets the `GIT_*` variables, requires `rev-parse --show-prefix` to equal `claude/.claude/`, requires the script to be tracked and no tracked changes under that directory, then runs `git describe --tags --first-parent --long --always --abbrev=40 --match 'toolkit-[0-9]{4}-W[0-9][0-9]'`.
- Given the current layout, that checkout is the `agent-toolkit` submodule.
- It does not fetch, so only locally present tags are seen.
- It runs for `branch_recap`, `review_run` and `--toolkit-version` (lines 115-126).
- The jq `weekly_release` validates the ISO week (lines 151-156). `installed` emits `toolkit_version`, `toolkit_release` and `toolkit_release_exact` (157-160).
- The script's header (line 34) and the change note call the revision the "installed dotfiles commit".

**Consumers of the recorded value** (rows, not git tags)

- `agent-toolkit/.../tools/toolkit_brief.py:19,43-53` calls `append-jsonl-row --toolkit-version`. `installed_text` then runs `git show <version>:<path>` with `cwd=ROOT`, where `ROOT` is the toolkit repo (lines 32-40), to read `docs/changes/weekly.json` and notes. Callers: `skills/code/SKILL.md:91`, `skills/refactor/SKILL.md:40`, `skills/close-branch/SKILL.md:21`, `skills/_shared/review-loop.md:50`.
- `agent-evals:bin/toolkit_repos.py:21-25`: `release_monday(tag)` accepts `toolkit-[0-9]{4}-W[0-9]{2}` and converts it to the Monday date. No repository lookup.
- `agent-evals:bin/scrub_stream.py:404-407`: drops an invalid `toolkit_release` or `toolkit_release_exact` from rows leaving the work machine.
- `agent-evals:bin/work_git_outcomes.py:162-191,203-218,422-433`: reads the fields from branch-recap and review rows, hashes `toolkit_version`, and groups by release.
- `agent-evals:bin/edit_watch_report.py:179-215`: compares adjacent ISO weeks.

**How `agent-evals` locates the toolkit checkout.** `default_toolkit_root()` (`toolkit_repos.py:12-18`) tries `~/agent-toolkit`, then `~/dotfiles/agent-toolkit` (the first with `claude/.claude`), else `~/dotfiles`. The release readers above do not call it.

### Dormant scaffolding on these surfaces

- `install/stow:125-126` configures `filter.pi-settings` in the submodule. The submodule has no `.gitattributes`, and `git check-attr` there reports `filter: unspecified` for `pi/.pi/agent/settings.json`.
- `.gitattributes:1` here assigns `filter=pi-settings` to `pi/.pi/agent/settings.json`, a path not in this repository.
- `.pi/APPEND_SYSTEM.md` and `opencode/.config/opencode/AGENTS.md` are symlinks to targets not in this repository.
- `.gitignore:18-56,68-79` holds rules for the absent `claude/` and `pi/` trees.
- `.githooks/pre-push:134-136` looks for `<repo>/claude/.claude/scripts/tools/suite_receipt.py`, which is absent here, so the receipt check returns False. Its `docs/changes` check returns True when there is no such tree (lines 92-94), and there is none here.
- `.githooks/pre-commit:13-15` runs `change-file-check` only if present in `.githooks/` (it is not). Lines 26-28 exit when `docs/changes` is absent.
- `tests/lint.sh` calls `tests/toolkit_lint.py` and `tests/duplicate_code.py`, and `tests/run.sh:54` calls `tests/review_gate_unchanged.py`. None of the three exists here; each call is guarded by a file test.
- `tests/changed_scope.py:18,24-37` matches `claude/.claude/` paths and lists test files that are not in this repository's `tests/scripts`.
- `tests/parallel_tests.py:40-56`: `SHARDS` and part of `HEAVY_FIRST` name test files that are not here.
- `agent-toolkit/.../lib/steering_files.py:124,145` refers to `~/dotfiles/claude/.claude`.

## Code References

- `.gitmodules:1-3` — submodule declaration
- `setup:44-79` — install call order
- `install/stow:30-66` — backups; `:71-76,100` — directory pre-creation; `:108-117` — host stow loop; `:122-168` — toolkit block; `:170-187` — failure exit and link check
- `install/check-script-links:21-42` — link verification
- `.githooks/post-merge` — restow after merge
- `scripts/.local/lib/hunk-extensions.bash:11-30,150-175` — repo-link removal and TOML rewrite
- `agent-toolkit/scripts/.local/bin/agy-settings-fold:15-64` — agy settings fold
- `agent-toolkit/claude/.claude/settings.json:218-550` — hooks and statusline
- `agent-toolkit/gemini/.gemini/config/hooks/claude-security-adapter.py:23-58,214-236` — agy adapter
- `agent-toolkit/.github/workflows/toolkit-release.yml:1-43` — weekly tagging
- `agent-toolkit/claude/.claude/scripts/telemetry/append-jsonl-row:104-160` — release stamping
- `agent-toolkit/claude/.claude/scripts/tools/lane_pr.py:95-265` — PR open, rules check, merge
- `agent-evals:bin/toolkit_repos.py:9-31` — toolkit names, root lookup, tag parsing
- `tests/parallel_tests.py:82-100` — test discovery

## Patterns Found

- Install scripts: `set -e`, the three `print_*` helpers, early `exit 0` with a "re-run after X" message for missing prerequisites, and `exit 1` for real failures.
- Idempotence by guard: `command -v`, directory existence, `cmp -s` or a version file, with `--update` to force (`herdr`, `tuios`, `tree-sitter-bash`).
- Pre-existing real files are moved to `<name>.backup.<YYYYmmdd_HHMMSS>` (`install/stow`, `agy-settings-fold`).
- Directories that tools write into are pre-created so stow links per file (tuios, gemini, systemd).
- Temporary downloads use `mktemp -d` with `trap ... EXIT`; releases are pinned by version and SHA256.
- Failures of independent packages are collected and reported at the end.
- Path overrides by environment variable for tests and relocation (`*_FILE`, `HERDR_*`, `POST_MERGE_HOOK`, `AGY_SETTINGS_FOLD`, `TOOLKIT_CLAUDE_DIR`).
- Submodule-first, legacy-second, `~/.claude`-last lookup for toolkit libraries (`lane_core.py:46-52`).
- Tests: `unittest`, a temp `HOME`, a minimal env dict, stub executables on `PATH`, and copies of the script under test.
- CI: a 6-part matrix with an aggregating `script-tests` job that is the required check.

## Reuse Inventory

**Shell (this repository)**

- `print_success(msg)`, `print_error(msg)`, `print_info(msg)` — `install/stow:10-12` (redefined per script) — colored status lines.
- `hunk_physical_dir(dir) → path` — `scripts/.local/lib/hunk-extensions.bash:7` — resolved directory or nothing.
- `hunk_remove_repo_link(link, repo_root)` — `hunk-extensions.bash:13` — removes a link only if it resolves into the repo.
- `hunk_toml_with_path(suffix, entry) <stdin → stdout` — `hunk-extensions.bash:35` — TOML rewrite; exit 3 if unsafe.
- `hunk_ensure_extensions_path(config, dir)` — `hunk-extensions.bash:152` — atomic config update.
- `git_folder`, `is_linked_worktree`, `is_worktree_top`, `is_bare_repo_root`, `worktree_repo_root_of`, `main_checkout_of` — `scripts/.local/lib/main-checkout.bash:6,13,20,27,34,52`.
- `lanes_cli`, `session_pane`, `push_branch_cli`, `lane_claude` — `scripts/.local/lib/toolkit-tools.bash:7-14` — toolkit tool paths.
- `mise_shims_dir` — `scripts/.local/lib/mise-shims.bash` — mise shim folder.
- `resolve_write_target(path) → path`, `mktemp_beside(path) → tmpfile` — `scripts/.local/bin/theme-mode:95,105` — symlink-preserving atomic write (defined inside the script).
- `install/check-script-links` — executable, exit 1 on gaps.

**Test fixtures (this repository)**

- `write_stub(path, body)` — `tests/scripts/stubs.py:42`.
- `run_through_stow_symlink(script, scratch, *args) → CompletedProcess` — `stubs.py:47`.
- `copy_sourced_libs(root)`, `copy_script_lib_modules(root, *names)` — `stubs.py:18,23`.
- `add_submodule(run_git, tree, source_folder)` — `stubs.py:31`.
- `toolkit_paths` constants `REPO_ROOT`, `CLAUDE_DIR`, `SCRIPTS_DIR` and others — `tests/scripts/toolkit_paths.py:14-37`.
- `first_python_that_starts(names)`, `script_in(root, name)`, `guard_real_review_files()`, `set_mise_offline()` — `toolkit_paths.py:137,167,191,228`.
- `build_jobs(file_names=())`, `run_jobs(jobs)`, `report_results(per_file, started)`, `count_problems(file, runs)`, `write_fixed_git_config(dir)`, `fixed_git_environment(path)` — `tests/parallel_tests.py:82,250,288,181,103,116`.

**Toolkit Python and tools**

- `append-jsonl-row [--strict|--local-path] <type>` / `--toolkit-version` — `scripts/telemetry/append-jsonl-row` — row writer and version stamp.
- `installed() → (version, label)` — `scripts/tools/toolkit_brief.py:43`.
- `github_repo(url) → str|None`, `prs_for_branch`, `open_pr`, `landing_policy`, `native_landing_rules`, `merge_tested_pr`, `github_api` — `scripts/tools/lane_pr.py:31,67,95,222,207,234,203`.
- `gh_call`, `remote_repo`, `workflow_for`, `dispatch_run`, `kept_runs`, `require_green_run`, `push_lane_branch` — `scripts/lib/github_run.py:98,114,149,186,174,220,103`.
- `config_dir()`, `sessions_dir()`, `projects_dir()` — `scripts/lib/session_registry.py:36,28,41`.
- `xdg_state_home()`, `state_file_path(dir, name, suffix)` — `scripts/lib/script_state_io.py:558,574`.
- `run_process(cmd, cwd, …)`, `git_output(cwd, *args)` — `scripts/lib/script_core.py:22,65`; `run_or_raise` — `script_utils.py:241`.

**agent-evals**

- `default_toolkit_root(home=None) → Path`, `release_monday(tag) → date|None`, `is_toolkit_repo(repo)`, `has_toolkit_origin(git)` — `bin/toolkit_repos.py:12,21,28,34`.
