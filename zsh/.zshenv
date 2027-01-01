# Read by every zsh, including the non-interactive shells that Claude Code's Bash tool and hooks start.
# .zshrc is read only by interactive shells.

# A herdr server that `herdr --remote` starts over ssh never reads .zshrc, and hands its PATH to
# every pane, popup and plugin.
if [[ ":$PATH:" != *":$HOME/.local/bin:"* ]]; then
    export PATH="$HOME/.local/bin:$PATH"
fi

export RIPGREP_CONFIG_PATH="$HOME/.config/ripgrep/config"
if [[ -r $HOME/.local/lib/agent-script-cap.zsh ]]; then
    source "$HOME/.local/lib/agent-script-cap.zsh"
fi

export PI_CLIPBOARD_OSC52=1
