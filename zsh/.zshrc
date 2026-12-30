# Local overrides (not in repo)
[ -f ~/.zshrc.local ] && source ~/.zshrc.local

# ~/.local/bin before ANYTHING below: the multiplexer autostart is next, and the
# mux server it spawns hands its inherited PATH to every pane and popup command.
# Exported here rather than with the other PATH lines further down so popups can
# call hand-installed binaries (herdr-*, dev scripts) by bare name — on
# Linux that prefix is where they live.
export PATH="$HOME/.local/bin:$HOME:$PATH"

# Compositor env: shells that don't descend from Hyprland don't inherit it — a
# TTY login, or a herdr server that outlived a Hyprland restart and hands every
# new pane the old (or no) value. Without HYPRLAND_INSTANCE_SIGNATURE hyprctl
# can't find the compositor; without WAYLAND_DISPLAY Qt/GTK apps launched from
# such a shell fall back to xcb and die. Re-derive both from the newest live
# socket. Runs before the herdr autostart below so the server and its panes
# inherit correct values.
if [[ -d "$XDG_RUNTIME_DIR/hypr" ]]; then
  if [[ ! -S "$XDG_RUNTIME_DIR/hypr/$HYPRLAND_INSTANCE_SIGNATURE/.socket.sock" ]]; then
    for _hypr_dir in "$XDG_RUNTIME_DIR"/hypr/*(Nom); do
      [[ -S "$_hypr_dir/.socket.sock" ]] &&
        export HYPRLAND_INSTANCE_SIGNATURE="${_hypr_dir:t}" && break
    done
    unset _hypr_dir
  fi
  if [[ ! -S "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY" ]]; then
    for _wl_sock in "$XDG_RUNTIME_DIR"/wayland-<->(Nom); do
      export WAYLAND_DISPLAY="${_wl_sock:t}" && break
    done
    unset _wl_sock
  fi
fi

# Auto-start the multiplexer (attach-or-create to its always-on persistent session).
#   NO_MUX=1                         escape hatch — bare terminal, no multiplexer
#   MUX=tuios                        per machine, in ~/.zshrc.local: tuios
#                                    instead of herdr
#   HERDR_* / TUIOS_SESSION          already inside a mux → skip, so a pane's
#                                    $SHELL never nests another mux. tuios
#                                    panes carry the HERDR_* set too.
#   no terminal on stdin/stdout      skip: a tool capturing this shell's setup would
#                                    attach as an 80x24 client and shrink every pane.
if [ -z "$NO_MUX" ] && [ -t 0 ] && [ -t 1 ] && [ "$MUX" = tuios ] &&
  [ -z "${HERDR_TAB_ID}${HERDR_PANE_ID}${HERDR_SOCKET_PATH}${TUIOS_SESSION}" ]; then
  if [ -x "$HOME/.local/bin/tuios" ]; then
    "$HOME/.local/bin/tuios" attach
  elif command -v tuios &>/dev/null; then
    tuios attach
  fi
elif [ -z "$NO_MUX" ] && [ -t 0 ] && [ -t 1 ] &&
  [ -z "${HERDR_TAB_ID}${HERDR_PANE_ID}${HERDR_SOCKET_PATH}${TUIOS_SESSION}" ]; then
  # herdr reads config.toml at server start, so the template must be rendered
  # BEFORE the launch below — not in the herdr block further down, which the
  # foreground `herdr` here doesn't reach until the session exits.
  if [ ! -f "$HOME/.config/herdr/config.toml" ] &&
    [ -f "$HOME/.config/herdr/config.toml.template" ]; then
    "$HOME/.local/bin/theme-mode" "$(cat "$HOME/.cache/theme-mode" 2>/dev/null || echo dark)" >/dev/null 2>&1 || true
  fi
  if [ -x "$HOME/.local/bin/herdr" ]; then
    "$HOME/.local/bin/herdr"
  elif command -v herdr &>/dev/null; then
    herdr
  fi
fi

# Undercurl in herdr panes. herdr hardcodes TERM=xterm-256color for its panes
# (no config knob), and that terminfo has no Smulx/Setulc, so nvim can't emit a
# coloured undercurl — LSP error squiggles render as flat underlines or nothing.
# Under ghostty the real terminfo (xterm-ghostty) HAS those caps and is already
# installed, and both markers survive into the pane, so upgrade TERM back to it.
# Guarded on the terminfo existing so a machine without it just keeps 256color.
if [ "$HERDR_ENV" = 1 ] && [ "$TERM" = xterm-256color ] &&
  [ "$TERM_PROGRAM" = ghostty ] && infocmp xterm-ghostty >/dev/null 2>&1; then
  export TERM=xterm-ghostty
fi

# Zsh plugins
fpath=(~/.zsh/completions $fpath)
autoload -Uz compinit && compinit
command -v zoxide &>/dev/null && eval "$(zoxide init zsh)"
command -v direnv &>/dev/null && eval "$(direnv hook zsh)"
command -v mise &>/dev/null && eval "$(mise activate zsh)"
source ~/.zsh/plugins/fzf-tab/fzf-tab.plugin.zsh
source ~/.zsh/plugins/zsh-autosuggestions/zsh-autosuggestions.zsh
autoload -Uz bracketed-paste-magic
zle -N bracketed-paste bracketed-paste-magic
source ~/.zsh/plugins/zsh-syntax-highlighting/zsh-syntax-highlighting.zsh


function kill_port() {
    if [[ -n "$1" && "$1" =~ ^[0-9]+$ ]]; then
        lsof -t -i:$1 | xargs kill -9
        echo "Killing process running on port $1"
    else
        echo "Usage: kill_port <port_number>"
        echo "Error: Invalid or missing port number."
    fi
}

alias dj="python manage.py"
alias djlu="python manage.py load_users"
alias djrs="python manage.py runserver"
alias djic="python manage.py init_client"
alias djsc="python manage.py switch_client"
alias djlcd="python manage.py load_client_data"
alias djldb="python manage.py load_database"
alias djtqc="python manage.py task_queue_celery"

alias yrw="yarn run watch"

alias gcm='git checkout master'
alias gcb='git checkout -b'
alias gf="git fetch"
alias gp="git pull"
alias gmom="git merge origin/master"
alias grom="git rebase -i origin/master"
alias gpou='git push origin -u'
alias gpffetch='git push --force-with-lease'
alias ga='git add --all'
alias gcom='git commit -m'
alias gs='git switch'
alias gstat='git status'

# Git worktree helper: gwa <branch> [base-branch]
gwa() { git worktree add -b "$1" "../$1" "${2:-master}"; }

alias rsd='./run_stencil_dev'
alias rwe='./run_watch_editor'
alias rds='./run_dev_server'
alias rfs='./run_frontend_server'
alias rtqa='./run_task_queue_all'

alias brew86="arch -x86_64 /usr/local/homebrew/bin/brew"
alias brewARM="/opt/homebrew/bin/brew"

export EDITOR='nvim'
export VISUAL='nvim'
bindkey -e  # use emacs keybindings (ctrl+a/e/u) despite EDITOR=nvim

# psql's compiled-in default pager is `more`, which cannot scroll backward on a
# pipe -- and psql always pipes. -S truncates wide result rows instead of
# wrapping them, -F skips the pager when output fits one screen, -X leaves the
# output on screen on exit. Scoped to psql so $PAGER stays unset elsewhere.
export PSQL_PAGER='less -SFX'
# pyenv installs and manages versions and venvs, but its shims stay off PATH:
# every shim call re-runs pyenv (~1 s). Before each prompt, this puts the
# selected version's own bin dir first on PATH instead, with no forks.
if command -v pyenv &>/dev/null; then
  export PYENV_ROOT="$HOME/.pyenv"
  eval "$(pyenv init - zsh)"
  path=(${path:#$PYENV_ROOT/shims})

  # Same precedence as pyenv: PYENV_VERSION, nearest .python-version, global.
  _pyenv_selected_version() {
    REPLY=${PYENV_VERSION%%:*}
    [[ -n $REPLY ]] && return

    local dir=$PWD version_file=
    while true; do
      if [[ -f $dir/.python-version ]]; then
        version_file=$dir/.python-version
        break
      fi
      [[ $dir == / ]] && break
      dir=${dir:h}
    done
    [[ -z $version_file && -f $PYENV_ROOT/version ]] && version_file=$PYENV_ROOT/version
    [[ -z $version_file ]] && return

    local -a version_lines=(${(f)"$(<$version_file)"})
    REPLY=${version_lines[1]// /}
  }

  # An exact name (3.10.14, a venv) wins; a prefix (3.10) takes the newest 3.10.x.
  _pyenv_version_prefix() {
    REPLY=
    local version_name=$1
    [[ -z $version_name || $version_name == system ]] && return

    if [[ -d $PYENV_ROOT/versions/$version_name/bin ]]; then
      REPLY=$PYENV_ROOT/versions/$version_name
      return
    fi

    local -a prefix_matches=($PYENV_ROOT/versions/$version_name.<->(N/n))
    (( $#prefix_matches )) && REPLY=$prefix_matches[-1]
  }

  _pyenv_path_hook() {
    _pyenv_selected_version
    _pyenv_version_prefix $REPLY
    local version_prefix=$REPLY
    [[ $version_prefix == $_PYENV_ACTIVE_PREFIX ]] && return

    [[ -n $_PYENV_ACTIVE_PREFIX ]] && path=(${path:#$_PYENV_ACTIVE_PREFIX/bin})
    [[ -n $version_prefix ]] && path=($version_prefix/bin $path)
    typeset -g _PYENV_ACTIVE_PREFIX=$version_prefix

    # pipenv and editors read VIRTUAL_ENV, as pyenv-virtualenv's auto-activate set it.
    if [[ -f $version_prefix/pyvenv.cfg ]]; then
      export VIRTUAL_ENV=$version_prefix
    else
      unset VIRTUAL_ENV
    fi
  }

  autoload -Uz add-zsh-hook
  add-zsh-hook precmd _pyenv_path_hook
  _pyenv_path_hook
fi

export PIPENV_VERBOSITY=-1
# node@18 pin (mac) — pre-mise fallback; with mise, per-project .nvmrc wins
command -v mise &>/dev/null || export PATH="/opt/homebrew/opt/node@18/bin:$PATH"

export GRPC_PYTHON_BUILD_SYSTEM_OPENSSL=1
export GRPC_PYTHON_BUILD_SYSTEM_ZLIB=1
if command -v brew &>/dev/null; then
  export LDFLAGS="-L$(brew --prefix zlib)/lib -L$(brew --prefix openssl)/lib\
 -L$(brew --prefix xz)/lib -L$(brew --prefix bzip2)/lib"
  export CPPFLAGS="-I$(brew --prefix zlib)/include -I$(brew --prefix openssl)/include\
 -I$(brew --prefix xz)/include -I$(brew --prefix bzip2)/include"
fi

# nvm fallback for machines without mise — mise owns node once installed
# (~300-700ms saved per shell; run install/mise before removing ~/.nvm)
if ! command -v mise &>/dev/null; then
  export NVM_DIR="$HOME/.nvm"
  [ -s "$NVM_DIR/nvm.sh" ] && \. "$NVM_DIR/nvm.sh"
  [ -s "$NVM_DIR/bash_completion" ] && \. "$NVM_DIR/bash_completion"
fi
export PATH="/opt/homebrew/opt/openssl@3/bin:$PATH"

# Starship: theme-mode regenerates the REAL ~/.config/starship.toml (starship's
# default path) with the active light/dark palette, so every running shell flips
# live on its next prompt — no STARSHIP_CONFIG, no reload. On a fresh machine
# (before theme-mode has ever run) that file doesn't exist yet, so bootstrap it
# from the stowed template, whose committed palette line is already the default.
if command -v starship &>/dev/null; then
  if [ ! -f "$HOME/.config/starship.toml" ] && [ -f "$HOME/.config/starship.toml.template" ]; then
    "$HOME/.local/bin/theme-mode" starship >/dev/null 2>&1 ||
      cp "$HOME/.config/starship.toml.template" "$HOME/.config/starship.toml"
  fi
  eval "$(starship init zsh)"
fi

# herdr: the config.toml bootstrap lives in the multiplexer autostart at the top
# of this file — it has to run before the server starts, not here.
if command -v herdr &>/dev/null; then
  # herdr-automatic-rename shell hook: renames the tab the instant a command
  # starts. Without it naming waits for the next focus/tab event. No-op outside
  # a herdr pane; glob is (N) so a machine without the plugin skips silently.
  # The glob runs under emulate -L zsh: a plugin loaded before an `rl` re-source
  # can leave bare_glob_qual off, and then (N) is a literal and errors.
  () {
    emulate -L zsh
    typeset -ga _herdr_hook=("$HOME"/.config/herdr/plugins/github/herdr-automatic-rename-*/shell/hook.zsh(N))
  }
  (( $#_herdr_hook )) && source "$_herdr_hook[1]"
  unset _herdr_hook
fi

# A restored herdr lane pane loses the inline CLAUDE_CODE_DISABLE_CRON=1; restore it in the shell.
[[ -f $HOME/.local/lib/lane-env.zsh ]] && source "$HOME/.local/lib/lane-env.zsh"


alias rl="source ~/.zshrc && clear && echo 'Reloaded .zshrc'"
alias vc='nvim +"cd ~/dotfiles" ~/dotfiles/zsh/.zshrc'
alias vv='nvim .'
alias vd='nvim +"cd ~/dotfiles" ~/dotfiles'
alias vn='nvim +"cd ~/vault" ~/vault'
alias hw='hunk-review-pane'
alias cc="claude"
alias ccskip="CLAUDE_SKIP_HOOKS=1 claude"
alias oc="opencode"
alias aa="agy"

# Agy's native footer hides "? for shortcuts" while drafting. hcom uses
# that cue to wake an idle agent without submitting a multiline draft.
if command -v hcom &>/dev/null; then
  hcom() {
    local tool=1
    [[ $1 == <-> ]] && tool=2
    if [[ ${argv[tool]} == (agy|antigravity) && ${argv[(I)--settings(|=*)]} == 0 ]]; then
      argv[tool]=("${argv[tool]}" --settings '{"statusLine":null}')
    fi
    command hcom "$@"
  }
fi

# hunk persists view toggles back into its own config, so the flags below are
# forced per run. Review subcommands only — other subcommands reject them.
_hunk_keybindings="${${(%):-%x}:A:h:h}/scripts/.local/lib/hunk_keybindings.py"
hunk() {
  [[ -x $_hunk_keybindings ]] && "$_hunk_keybindings"
  case "$1" in
    diff|show|patch|pager|difftool)
      command hunk "$1" --no-hunk-headers "${@:2}" ;;
    stash)
      command hunk stash "$2" --no-hunk-headers "${@:3}" ;;
    *)
      command hunk "$@" ;;
  esac
}

# Machine-local overrides (secrets, paths, etc.)
[[ -f ~/.zshrc.local ]] && source ~/.zshrc.local

# cw [name] — worktree + agent cockpit. Creates .claude/worktrees/<name> off
# the current branch, copies untracked env files (.env*, .envrc — copied, never
# symlinked, so an agent editing one can't poison the other trees), then opens
# a dedicated herdr tab running the nvim|claude dev split in the worktree.
# Outside herdr, falls back to cd + claude in place. Clean up with cwc.
function cw() {
    emulate -L zsh
    setopt null_glob
    local name="${1:-$(openssl rand -hex 4)}"
    local branch repo_root
    branch=$(git rev-parse --abbrev-ref HEAD 2>/dev/null)
    if [[ -z "$branch" ]]; then
        echo "Not in a git repo"
        return 1
    fi
    repo_root=$(git rev-parse --show-toplevel)
    local wt_dir="$repo_root/.claude/worktrees/$name"
    local wt_branch="worktree-$name"
    git -C "$repo_root" worktree add "$wt_dir" -b "$wt_branch" "$branch" || return 1

    # Env bootstrap — agents stall on a missing env; tracked files are already
    # in the worktree, so only copy what git didn't bring over.
    local f
    for f in "$repo_root"/.env "$repo_root"/.env.* "$repo_root"/.envrc; do
        [[ -f "$f" && ! -e "$wt_dir/${f:t}" ]] && cp "$f" "$wt_dir/${f:t}"
    done
    [[ -f "$wt_dir/.envrc" ]] && command -v direnv &>/dev/null && direnv allow "$wt_dir"

    if [[ -n "${HERDR_PANE_ID:-}" ]]; then
        # One cockpit tab per worktree: nvim (60%) | claude (40%), named after
        # the worktree so the tab bar shows which agent lives where.
        local ws
        ws=$(herdr-api pane current 2>/dev/null | jq -r '.result.pane.workspace_id // empty')
        if [[ -n "$ws" ]]; then
            local tab editor agent
            tab=$(herdr-api tab create --workspace "$ws" --label "$name" --cwd "$wt_dir" --focus)
            editor=$(jq -r '.result.root_pane.pane_id' <<<"$tab")
            herdr-api pane rename "$editor" editor >/dev/null
            herdr-api pane send-text "$editor" "nvim ." >/dev/null
            herdr-api pane send-keys "$editor" enter >/dev/null
            agent=$(herdr-api pane split "$editor" --direction right --ratio 0.6 --cwd "$wt_dir" --no-focus | jq -r '.result.pane.pane_id')
            herdr-api pane rename "$agent" claude >/dev/null
            herdr-api pane send-text "$agent" "claude" >/dev/null
            herdr-api pane send-keys "$agent" enter >/dev/null
            herdr-api pane focus --direction left --pane "$agent" >/dev/null
        else
            cd "$wt_dir" && claude
        fi
    else
        cd "$wt_dir" && claude
    fi
}

function cwc() {
    local repo_root
    repo_root=$(git worktree list --porcelain 2>/dev/null | head -1 | sed 's/^worktree //')
    if [[ -z "$repo_root" ]]; then
        echo "Not in a git repo"
        return 1
    fi
    local cwd="$PWD"
    local wt_dir="${cwd#$repo_root/}"
    if [[ "$wt_dir" == "$cwd" || ! "$wt_dir" == .claude/worktrees/* ]]; then
        echo "Not inside a .claude/worktrees/ worktree"
        echo "Current dir: $cwd"
        return 1
    fi
    local name="${wt_dir#.claude/worktrees/}"
    name="${name%%/*}"
    local wt_branch="worktree-$name"
    cd "$repo_root" || return 1
    git worktree remove ".claude/worktrees/$name" && echo "Removed worktree: $name"
    if git rev-parse --verify "$wt_branch" &>/dev/null; then
        read -q "reply?Delete branch $wt_branch? (y/n) "
        echo
        if [[ "$reply" == "y" ]]; then
            if ! git branch -d "$wt_branch"; then
                read -q "reply?Force-delete $wt_branch and lose its unmerged commits? (y/n) "
                echo
                [[ "$reply" == "y" ]] && git branch -D "$wt_branch"
            fi
        fi
    fi
}
alias headroom-stats="grep 'Pipeline complete' /tmp/headroom.err | sed 's/.*: \([0-9,]*\) -> \([0-9,]*\) tokens.*/\1 \2/' | tr -d ',' | awk 'function fmt(v) {if(v>=1000000) return sprintf(\"%.1fM\",v/1000000); if(v>=1000) return sprintf(\"%.1fk\",v/1000); return v+0} {o+=\$1; c+=\$2; n++} END {s=o-c; pct=(o>0?s/o*100:0); printf \"requests:    %d\noriginal:    %s tokens\ncompressed:  %s tokens\nsaved:       %s tokens (%d%%)\n\n* Totals are cumulative per-request — the same\n  context is re-compressed each turn, so saved\n  tokens reflect total API billing reduction,\n  not unique content compressed.\n\", n, fmt(o), fmt(c), fmt(s), pct}'"
# Claude Code's Bash tool loads these aliases too; there GNU flags (ls -t, ls -d) must reach the real ls and cat.
if [[ -z "$CLAUDECODE" ]]; then
    alias cat="bat --plain"
    alias ls="eza --icons=auto"
fi
alias ll="eza --icons -lha"
alias lt="eza --icons --tree --level=2"
command -v fd &>/dev/null || { command -v fdfind &>/dev/null && alias fd="fdfind"; }
export FZF_DEFAULT_COMMAND='fd'

[[ "$TERM_PROGRAM" == "kiro" ]] && . "$(kiro --locate-shell-integration-path zsh)"
[[ -f /home/linuxbrew/.linuxbrew/bin/brew ]] && eval "$(/home/linuxbrew/.linuxbrew/bin/brew shellenv)"
# linuxbrew's shellenv prepends its own bin, so re-assert ~/.local/bin's priority
# (first set at the top of this file, ahead of the multiplexer autostart).
export PATH="$HOME/.local/bin:$HOME:$PATH"

# Flatpak desktop integration
command -v flatpak &>/dev/null && export XDG_DATA_DIRS="/var/lib/flatpak/exports/share:$HOME/.local/share/flatpak/exports/share:${XDG_DATA_DIRS:-/usr/local/share:/usr/share}"

# SSH agent
if [[ "$(uname)" == "Linux" ]] && command -v keychain &>/dev/null; then
    eval "$(keychain --eval --quiet id_ed25519)"
fi

# bun completions
[ -s "$HOME/.bun/_bun" ] && source "$HOME/.bun/_bun"

# bun
export BUN_INSTALL="$HOME/.bun"
export PATH="$BUN_INSTALL/bin:$PATH"
# cargo — rustup.rs writes ~/.cargo/env; distro rustup packages do not, so
# fall back to putting the bin dir on PATH directly.
if [[ -f "$HOME/.cargo/env" ]]; then
  source "$HOME/.cargo/env"
elif [[ -d "$HOME/.cargo/bin" ]]; then
  export PATH="$HOME/.cargo/bin:$PATH"
fi

# Atuin — must be last to avoid hook conflicts
command -v atuin &>/dev/null && eval "$(atuin init zsh)"

# Added by sonarqube-cli installer
export PATH="$HOME/.local/share/sonarqube-cli/bin:$PATH"

# opencode
export PATH=/home/brandon/.opencode/bin:$PATH

# theme-mode wrapper: runs the real script (passing its output through), then
# sends OSC 12 to update the cursor color in the current terminal (ghostty
# reads this sequence; herdr passes it through).
# Output's last word is the mode ("<family> <mode>" from apply/status).
function theme-mode() {
  local out
  out=$("$HOME/.local/bin/theme-mode" "$@") || return 1
  [[ -n "$out" ]] && print -r -- "$out"
  local cursor="#ffffff"
  [[ "${out##* }" == "light" ]] && cursor="#000000"
  printf "\033]12;%s\007" "$cursor"
}

# no-agent-summary: stop Claude Code's agent_summary side-query (gist flamerix-ai/c3905705)
[[ -f $HOME/.local/share/no-agent-summary.js ]] &&
  export BUN_OPTIONS="${BUN_OPTIONS:+$BUN_OPTIONS }--preload=$HOME/.local/share/no-agent-summary.js"


# Added by Antigravity CLI installer
export PATH="/home/brandon/.local/bin:$PATH"

# Pi
export PATH="$HOME/.local/bin:$PATH"
