# Read by every zsh, including the non-interactive shells that Claude Code's Bash tool and hooks start.
# .zshrc is read only by interactive shells.
export RIPGREP_CONFIG_PATH="$HOME/.config/ripgrep/config"
if [[ -r $HOME/.local/lib/agent-script-cap.zsh ]]; then
    source "$HOME/.local/lib/agent-script-cap.zsh"
fi

export PI_CLIPBOARD_OSC52=1
