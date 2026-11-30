# Dotfiles

Personal configuration files across WSL, Ubuntu, macOS, and Arch Linux.

## What's Included

- **nvim** - Neovim configuration (lazy.nvim, specs in `lua/plugins/`)
- **herdr** - agent-aware terminal multiplexer (config template; `theme-mode` generates the real config)
- **tuios** - terminal window manager, the herdr alternative (`config.d/dotfiles.toml` ports the herdr keys; set `MUX=tuios` in `~/.zshrc.local` to autostart it)
- **zsh** - zsh configuration (manually cloned plugins, starship prompt)
- **kanata** - Keyboard remapping
- **claude** - Claude Code configuration ([ticket lifecycle](claude/.claude/README.md), [why the agents are shaped this way](docs/agent-evals.md), [how the toolkit improves](docs/improvement-loop.md))
- **scripts** - Utility scripts

## Quick Start

```bash
git clone git@github.com:bcorey85/dotfiles.git ~/dotfiles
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
| `./install/zsh-plugins`    |                          | zsh-syntax-highlighting & zsh-autosuggestions |
| `./install/starship`       |                          | Starship prompt                               |
| `./install/claude-plugins` |                          | Claude Code plugins                           |
| `./install/zsh`            |                          | Set zsh as default shell                      |

One post-install step is not part of `./setup`: `./scripts/mcp_ledger` registers `ledger mcp` as the user-scope MCP server `ledger` (the name sessions call as `mcp__ledger__*`) and removes an old `agent-memory` entry for the same command. It does nothing when `ledger` is not installed, and is safe to rerun.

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

```bash
cd ~/dotfiles
git pull
# Changes are immediately available via symlinks
```

## Uninstall

```bash
cd ~/dotfiles
stow -D nvim herdr zsh claude kanata scripts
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
