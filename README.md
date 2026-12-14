# Dotfiles

Personal configuration files across WSL, Ubuntu, macOS, and Arch Linux.

## What's Included

- **nvim** - Neovim configuration (lazy.nvim, specs in `lua/plugins/`)
- **herdr** - agent-aware terminal multiplexer (config template; `theme-mode` generates the real config)
- **tuios** - terminal window manager, the herdr alternative (`config.d/dotfiles.toml` ports the herdr keys; set `MUX=tuios` in `~/.zshrc.local` to autostart it)
- **zsh** - zsh configuration (manually cloned plugins, starship prompt)
- **kanata** - Keyboard remapping
- **claude** - Claude Code configuration ([ticket lifecycle](agent-toolkit/claude/.claude/README.md), [why the agents are shaped this way](agent-toolkit/docs/agent-evals.md), [how the toolkit improves](agent-toolkit/docs/improvement-loop.md))
- **scripts** - Utility scripts

## Quick Start

```bash
git clone --recurse-submodules git@github.com:bcorey85/dotfiles.git ~/dotfiles
cd ~/dotfiles
./setup ubuntu  # or: ./setup wsl | ./setup mac | ./setup arch
```

The setup script handles everything: dependencies, fonts, symlinks, zsh plugins, starship prompt, and shell configuration.

## Individual Installers

Each step can also be run independently from the `install/` directory:

| Script                     | Args                     | Description                                   |
| -------------------------- | ------------------------ | --------------------------------------------- |
| `./install/deps`           | `wsl\|ubuntu\|mac\|arch` | System dependencies (apt/brew/pacman)         |
| `./install/fonts`          | `wsl\|ubuntu\|mac\|arch` | Nerd fonts                                    |
| `./install/stow`           |                          | Symlink configs via stow                      |
| `./install/update`         | `wsl\|ubuntu\|mac\|arch` | Pull, check out the toolkit pin, then stow    |
| `./install/zsh-plugins`    |                          | zsh-syntax-highlighting & zsh-autosuggestions |
| `./install/starship`       |                          | Starship prompt                               |
| `./install/claude-plugins` |                          | Claude Code plugins                           |
| `./install/zsh`            |                          | Set zsh as default shell                      |

## Daily Workflow

```bash
# Edit configs normally - they're symlinked
nvim ~/.config/nvim/lua/plugins/theme.lua
nvim ~/.config/herdr/config.toml.template
nvim ~/.zshrc

# Commit and push changes
cd ~/dotfiles
git add .
git commit -m "Update theme settings"
git push
```

## Updating on Another Machine

For the first update from before the toolkit split, close the agents and use a normal terminal.
Check `git status --short` first. If there are local edits, preserve them before pulling; don't reset or clean the checkout.

```bash
cd ~/dotfiles && git pull --ff-only && git submodule update --init && ./install/stow
```

Look for `Git discipline gate active`. If the Bash grammar is missing, install `tree-sitter-bash` with pacman on Arch.
On macOS, Ubuntu or WSL, run `./install/tree-sitter-bash` with the Tree-sitter CLI and a C compiler installed.
Rerun `./install/stow` after fixing dependencies. If migration reports kept conflicts, inspect the named old files locally before restarting agents. They can contain credentials.

Stow recovers missing Pi keybindings and model overrides from the pre-split revision on previously linked homes. It never imports workspace trust. Reconfirm trusted workspaces locally if asked.

After that, `./install/update` pulls, checks out the pinned toolkit and reruns `./install/stow`.

To cut an agent-toolkit release and bring it here in one command, run `toolkit-release [--bump patch|minor|major]` from any directory: it runs the toolkit-release workflow, waits for the pin PR to merge, then runs `./install/update`. It is for you to run by hand; never wire it into a hook, skill or agent, since the bash-safety-gate blocks Claude from starting workflow runs.

## Uninstall

```bash
cd ~/dotfiles
stow -d agent-toolkit -t "$HOME" -D claude gemini pi scripts
stow -D nvim herdr zsh kanata scripts
```

## Troubleshooting

**Icons not showing:**

- Install a Nerd Font (`./install/fonts ubuntu`)
- Configure your terminal to use it
- Restart terminal

**Colors look wrong:**

- Check `echo $TERM` (should be `xterm-256color` under herdr)
- Verify true color support: `:checkhealth` in Neovim

**Neovim plugins not loading:**

- Open Neovim — lazy.nvim bootstraps and installs plugins on first launch (or run `:Lazy`)
- Check `:checkhealth` for issues

**Symlinks not working:**

- Ensure original configs are backed up/removed before running stow
- Check `ls -la ~` to verify symlinks point to `~/dotfiles/`
