# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Repository Overview

Personal dotfiles managed with **GNU Stow** across WSL, Ubuntu, macOS, and Arch Linux. Each top-level directory is a stow package that mirrors the home directory structure (e.g., `nvim/.config/nvim/` symlinks to `~/.config/nvim/`).

## Setup & Install

```bash
./setup wsl    # or: ./setup ubuntu | ./setup mac | ./setup arch
```

Individual scripts in `install/` can be run standalone:

- `install/deps <platform>` - system packages (apt/brew/pacman)
- `install/fonts <platform>` - JuliaMono and FiraCode Nerd Font
- `install/stow` - create all symlinks
- `install/toolkit-migrate` - one-time move of untracked Claude, pi and agy runtime files from the old dotfiles/{claude,gemini,pi} folders into agent-toolkit/, and removal of links into them; install/stow runs it before stowing the toolkit
- `install/wifi-be200` - Intel BE200 Wi-Fi 7 stability fix (writes `/etc/modprobe.d/iwlwifi.conf` to disable 802.11be; auto-skips if no BE200 detected)
- `install/zsh-plugins` - clone fzf-tab, zsh-autosuggestions, zsh-syntax-highlighting to `~/.zsh/plugins/`
- `install/mise` - global node LTS via mise (mise itself comes from `install/deps`; replaces `install/nvm` in `./setup` — `.zshrc` falls back to nvm on machines without mise)
- `install/hunk` - hunk diff viewer (`npm i -g hunkdiff` through mise's node, then `mise reshim`; skips if mise or mise-managed node is missing). npm-global because hunk ships on npm only — no apt/brew/pacman package. Also writes the real path of `hunk/.config/hunk/extensions` into `[extensions] paths` in the machine-local `~/.config/hunk/config.toml` and removes a repo symlink left at `~/.config/hunk/extensions`
- `install/gh-dash` - gh-dash PR/issue dashboard extension (skips if gh missing or unauthenticated; re-run after `gh auth login`)
- `install/herdr` - herdr (agent-aware terminal multiplexer; **the multiplexer** — the previous multiplexer package was removed 2026-08 once the migration finished): checksum-verified GitHub release binary to `~/.local/bin` (no apt/pacman/brew package; upstream ships no checksum asset, so the script pins VERSION + SHA256 — bump both to upgrade, `--update` forces reinstall). Config is the stowed `herdr` package. Workflow plugins listed in the script's `PLUGINS` var are installed idempotently on every run, including the already-installed early-exit path — currently `lmilojevicc/herdr-splits.nvim` for C/M-hjkl nav (nvim side is `lua/plugins/herdr-splits.lua`, gated on `HERDR_ENV`, installed by lazy). Every run also rewrites herdr's agent skill from `herdr --skill` into `~/.claude/skills/herdr/` (gitignored; skipped until stow links `~/.claude/skills`)
- `install/tuios` - tuios (terminal window manager; the herdr alternative, picked per machine with `MUX=tuios` in `~/.zshrc.local`): checksum-verified release tarball pinned like `install/herdr`. tuios has no plugin installer, so its `PLUGINS` (herdr-splits, herdr-automatic-rename) go in through `herdr plugin install` — run after `install/herdr`. Rewrites `~/.claude/skills/tuios/` from `tuios --skill` (gitignored)
- `install/herdr-wake-limited` - run `scripts/.local/bin/herdr-wake-limited` every 2 minutes: presses Enter in Claude panes stuck at `Your usage limit has reset` / `Press enter to continue` (shown when the laptop slept past the limit reset; herdr reports such a pane as idle or done); also posts a herdr notification, once per stuck spell, when a Claude pane stops on '… · Please run /login'; also sends one continue prompt to an idle or done Claude pane whose transcript ends on a usage-limit (a minute after reset) or server (five minutes after) API error, at most a day late, once per error uuid and at most three in a row per session id (`~/.local/state/herdr-wake-limited.resumed`; a `gave up` line names a session left alone); the same run also starts `herdr-lane-sweep`, which closes finished lanes, at most once per 10 minutes (not under tuios). macOS LaunchAgent / Linux systemd user timer; skips if herdr or herdr-api absent. The timer targets the herdr server only, never tuios panes
- `install/starship` - Starship prompt
- `install/claude-plugins` - Claude Code plugins (skips if Claude not installed)
- `install/zsh` - set zsh as default shell

To add/remove a stow package, edit the `PACKAGES` lists in `install/stow`.

## Stow Packages

- `nvim` → `~/.config/nvim/` — lazy.nvim config (bootstrap in `lua/config/lazy.lua`), one spec file per plugin in `lua/plugins/` (mini.* modules consolidated in `mini.lua`)
- `zsh` → `~/.zshrc` — Plugins, aliases, mise/pyenv/starship init (nvm fallback when mise absent)
- `zsh` also stows `~/.zshenv`, which exports `RIPGREP_CONFIG_PATH` for every zsh (interactive or not)
- `ripgrep` → `~/.config/ripgrep/config` — `--hidden` and `--glob=!.git`, so a plain `rg` sweeps `agent-toolkit/claude/.claude`
- `claude` → `~/.claude/` — Agents, skills, settings, hooks. Lives in the `agent-toolkit` submodule, whose `claude`, `gemini`, `pi`, `scripts` and `systemd` (Linux only) packages `install/stow` also stows
- `opencode` → `~/.config/opencode/` — Global config (`opencode.jsonc`), `AGENTS.md` global rules, `agents/` ported from claude. Auto-loads `~/.claude/skills/`
- `omp` → `~/.omp/agent/hooks/` — Oh My Pi harness. `claude-security-bridge.ts` delegates tool-call gating, through `scripts/.local/lib/claude-gates.mjs`, to the claude package's hook scripts (single source of truth — do NOT re-port the gates). omp ignores `~/.pi` and `~/.claude/agents`
- `aerospace` → `~/.config/aerospace/` — macOS tiling WM. Workspaces 1-9 pinned to external monitor, built-in screen dedicated to Teams (mac only)
- `starship` → `~/.config/starship.toml.template` — github prompt template; theme-mode generates the real `~/.config/starship.toml` (machine-local) with the active dark/light palette — see Theme below
- `kanata` → `~/kanata-config.kbd`, `~/kanata-setup`, `~/kanata-setup-mac`, `~/sturdy.0.keylayout` — Keyboard remapping. Three layouts, switched by hold-grave + number: `qwerty` (1), `transcend` (2), `sturdy` (3; angle-modded, bottom-left row `k j g w q` with `z` top-right, /↔;) — the retired semimak/gallium layers (and the old transcend) are in git at `0538ddb^`. Linux: kanata systemd service (`kanata-setup`). macOS: launchd + Karabiner driver (`kanata-setup-mac`); `sturdy.0.keylayout` is the same layout as a native macOS input source (copy to `~/Library/Keyboard Layouts/`, then log out) for use without kanata — keep it in sync with the `sturdy` deflayer by hand
- `scripts` → `~/.local/bin/` — herdr-sessionizer, herdr-worktree (`prefix ctrl+w`: a sibling worktree as its own herdr-dev workspace; `--fork` carries the calling Claude conversation over), herdr-worktree-prune (lists finished lane worktrees; `--apply` removes merged, clean ones; `--branches` for merged branches with no worktree), herdr-lane-resume (reopens a dead lane from its lane file; `--close <name>` closes a finished lane and prunes its worktree), dev utilities. `lane-status` (memory, scratch quota and open lanes) comes from agent-toolkit's `scripts` package
- `git` → `~/.gitconfig` — Delta pager, side-by-side diffs. Per-machine identity in `~/.gitconfig.local`
- `quickshell` → `~/.config/quickshell/` — QML desktop shell: bar, notification daemon, OSD, launcher (apps/clipboard/power), session lock. Replaced waybar, dunst, walker, rofi, hyprlock. Details: `.claude/rules/quickshell.md`
- `herdr` → `~/.config/herdr/` — `config.toml.template` — prefix C-Space, popup fleet, `herdr-sessionizer` on `prefix o`). Session persistence + agent resume are built in (no resurrect/continuum analogue needed). Stowed file is the TEMPLATE: `theme-mode` regenerates the real machine-local `config.toml` from it and runs `herdr server reload-config` (`prefix r` = `theme-mode herdr` does only that step) — edit the template, never the generated file
- `tuios` → `~/.config/tuios/config.d/dotfiles.toml` — the herdr keys ported (herdr workspace = tuios session, tab = workspace, pane = window). `~/.config/tuios/config.toml` stays tuios-owned and machine-local; `install/stow` pre-creates `config.d` so stow links the one file. Command keys use `type = "shell"` (0.10.1 has no `plugin_action`); a numeric `height` silently drops the whole file, so sizes are strings. Scripts reach the herdr API through `herdr-api`, which picks the tuios shim when `TUIOS_SOCKET` is set. Check with `tuios keybinds doctor`
- `hunk` → not stowed: a stowed symlink breaks the extensions' `react` import. `install/hunk` points hunk's config at `hunk/.config/hunk/extensions/`: `claude-review.ts` (viewed marks), `grouped-files.ts` (feed and sidebar in Contracts/Code/Styles/Tests/Docs/Config/Index/Migrations/Generated order, a directory row above its files, rules in `lib/file-groups.ts`), `jump-list.ts`, `walk.ts` (`h` / `H` step through a review walk); `prefix d` popup via `scripts/.local/bin/hunk-review-popup`. Details: `.claude/rules/hunk.md`
- `gh-dash` → `~/.config/gh-dash/config.yml` — PR/issue dashboard (`prefix P`). `d` on a PR runs `scripts/.local/bin/gh-dash-diff`: hunk on the PR's diff, in the worktree on its branch or a throwaway one, so `e` opens the PR's code (`pager.diff` still serves `d` in the notifications view). gh-dash writes a default config on first launch, so `install/stow` backs up a real file there first
- `zed` → `~/.config/zed/` — vim-mode GUI editor mirroring the nvim/herdr layout; off the `theme-mode` axis. Zed writes this path itself, so a fresh install makes `install/stow` name `zed` as a conflict. Details: `.claude/rules/zed.md`

**Everything in this repo MUST work on all four platforms: WSL, Ubuntu, macOS, and Arch Linux.** Before installing any tool, adding any dependency, or making any change:

1. **Only use `apt` (WSL/Ubuntu), `brew` (macOS), and `pacman` (Arch)** for package installs — never `cargo`, `pip install --global`, `snap`, or other package managers
2. **Add new dependencies to `install/deps`** in ALL platform cases (`wsl|ubuntu`, `mac`, and `arch`)
3. **Never hardcode platform-specific paths** — use `$HOME`, `~`, or detect the platform
4. **Per-machine config** (user identity, credentials, machine-specific paths) belongs in local files (e.g., `~/.gitconfig.local`), NOT in stow-managed files

## Key Conventions

- **Theme**: two axes, family × mode, driven by `scripts/.local/bin/theme-mode` (logic in `scripts/.local/lib/theme_mode.py`) — its header owns how to add a family. Each family's palette is one JSON file in `scripts/.local/share/theme-mode/palettes/`, rendered through `scripts/.local/share/theme-mode/templates/`; ghostty's custom theme files are in `ghostty/themes/`. Don't restate any of it here. State files: `~/.cache/theme-family` and `~/.cache/theme-mode` (`theme-mode list`, `theme-mode use <family> [mode]`, bare `theme-mode` toggles the mode; nvim `<leader>ut`). herdr and starship are TEMPLATE-generated by the script, ghostty gets a machine-local `theme-switch.conf` include, delta gets a machine-local `~/.config/delta/theme.gitconfig` include, and nvim and quickshell follow the rendered `~/.cache/theme-nvim.json` and `~/.cache/theme-quickshell.json`. hyprland, hyprlock and GTK/Qt are dark-only and off the axis by design.
- **Font**: JuliaMono (pacman `ttf-juliamono`, apt `fonts-juliamono`, brew cask `font-juliamono`, all in `install/fonts`), Light with SemiBold bold, 11pt, 27% cell height (ghostty; machine-local `~/.config/ghostty/local.conf` overrides the size — last include wins). ghostty draws Nerd icons from its built-in symbols. FiraCode Nerd Font Mono is the face named by quickshell, hyprlock and zed, so `install/fonts` installs both
- **Platform guards**: Use `command -v <tool> &>/dev/null &&` before tool-specific init (see .zshrc)
- **Install scripts**: All use the same color output pattern (`print_success`, `print_error`, `print_info` from `install/lib/print.sh`) with `set -e`
- **Stow structure**: `<package>/<home-relative-path>` (e.g., `nvim/.config/nvim/init.lua` becomes `~/.config/nvim/init.lua`)
- **Shared script defaults**: a path or env-var default that two scripts under `scripts/.local/bin` share lives in a sourced file under `scripts/.local/lib`, never copied into each script

## Working with This Repo

- **Direct-edit repo**: the global delegation mandate does not apply here — edit files directly instead of dispatching coder subagents
- **No rationale in agent/skill bodies.** Every line under `agent-toolkit/claude/.claude/agents/` and `agent-toolkit/claude/.claude/skills/` is paid for on every dispatch. Write the RULE, not why it exists: no measurement results, no dispatch/finding counts, no dates, no "this was retired because", no "measured basis", no account of the incident that motivated it. Also banned: persuasion (arguing a rule's merits to its reader), restating what a capable model does unprompted, and a second phrasing of a rule already stated in the same file. If a line doesn't change what the agent does, it doesn't ship. If a rule needs defending, the defense goes in the git commit message or `~/agent-evals/`, never in the file. Existing rationale paragraphs are debt — delete them when you touch the surrounding text.
- **Toolkit-edit propagation sweep** (run before claiming done on any change to an agent/skill under `agent-toolkit/claude/.claude/`; a done-claim without it is a guess): (1) `grep -r` the changed tag/field/section name across the repo — update every consumer (routing in `review-loop.md`, the telemetry log call, `audit/review.md`); (2) patch the ported copy in `opencode/.config/opencode/agents/` or state that you're knowingly skipping it (adaptations preserved there: CLAUDE.md→AGENTS.md, opencode frontmatter); (3) check the agents that preload a changed skill (coders preload `coder-core`; the opencode coder reads it on its first action — usually no edit).
- Quality check: `bash tests/run.sh` (the full check). When a change touches one script, run that script's test file and `bash tests/lint.sh` on the changed files, and stop there. Run the full check (`bash tests/run.sh`) only when the user asks, or when a change edits existing behavior in a shared module under `scripts/.local/lib/` or spans several scripts.
- Land a lane branch with `~/.claude/scripts/tools/merge_gate.py`; it reads the green script-tests run of the exact sha. For a merge by hand, run `~/.claude/scripts/tools/suite_receipt.py check` first.
- **Toolkit scripts**: before you write or patch any script under `agent-toolkit/claude/.claude/scripts/` or `agent-toolkit/claude/.claude/skills/*/scripts/`, read `agent-toolkit/docs/toolkit-script-rules.md`. CI (`.github/workflows/script-tests.yml`) runs `bash tests/run.sh`, split into parts, on every push to a branch other than master and on manual dispatch.
- Configs are live-symlinked; edits in `~/dotfiles/` take effect immediately (herdr and starship are the exceptions — their stowed files are TEMPLATES, regenerated by `theme-mode`)
- Neovim plugins are managed by **lazy.nvim** (bootstrap in `lua/config/lazy.lua`); specs live in `lua/plugins/` (one file per plugin; all `mini.*` modules share a single consolidated `mini.lua` spec because lazy merges same-repo specs and only keeps one `config`). Revisions are pinned in `lazy-lock.json`; use `:Lazy` (status/install/update/clean) — `:PackUpdate`/`:PackStatus`/`:PackClean` remain as compat aliases. Load triggers (`event`/`ft`/`cmd`/`keys`) are set per spec; a spec with no trigger and no `lazy = true` loads eagerly at startup. LSP is wired from the `lspconfig` spec's `config` (loaded on `VeryLazy`) so `config.lsp` runs only after nvim-lspconfig is on the rtp.
- Kanata setup is post-install and per-OS: Linux `sudo ~/kanata-setup` (systemd service + udev rules); macOS `sudo ~/kanata-setup-mac` (Homebrew kanata + version-pinned Karabiner driver + launchd daemons, then manual Driver Extension / Input Monitoring / Accessibility approvals + reboot)
- Zsh plugins are git-cloned to `~/.zsh/plugins/` (not in this repo, installed by `install/zsh-plugins`)
- opencode global config is stowed at `opencode/.config/opencode/opencode.jsonc`; it auto-loads external skills from `~/.claude/skills/`, so existing stowed claude skills work as-is. opencode-specific agents/commands live under `~/.config/opencode/agent(s)/` and `command(s)/` (port from claude separately if desired)
- omp (Oh My Pi) reads `~/.omp/agent/`, NOT `~/.pi` (the legacy pi package's extensions are inert under omp) and NOT `~/.claude/agents` or `~/.claude/settings.json` hooks. Its hook discovery loads `hooks/pre|post/*.ts` factories. The security gates are NOT ported — `scripts/.local/lib/claude-gates.mjs`, imported by `omp/.omp/agent/hooks/pre/claude-security-bridge.ts` and opencode's `plugins/security-gate.js`, shells out to the real scripts in `~/.claude/scripts/`, so changes to those scripts' stdin/stdout contract (hook JSON in, `permissionDecision` JSON or exit-2 out) must keep `claude-gates.mjs` compatible. Regenerating the CB hooks needs no change there as long as the contract holds. omp hooks load at session start — restart omp after stowing

## Domain language

Domain terms live in `docs/glossary.md`. Use its canonical names, never an alias it lists. Before you use a term
you are unsure of, look it up there. Never coin a domain term, or add one to code, docs or the glossary, without
the user's approval.
