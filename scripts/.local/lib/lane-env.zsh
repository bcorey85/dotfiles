# Sourced by zsh/.zshrc. In a herdr pane whose cwd is a registered lane worktree, turns Claude's
# cron off. A restored pane starts a fresh shell and types herdr's own `claude --resume`, so the
# inline CLAUDE_CODE_DISABLE_CRON=1 that herdr-dev types is gone; the shell has to supply it.
# No subprocess: this runs on every herdr shell start.

_lane_env_apply() {
    emulate -L zsh
    [[ $HERDR_ENV == 1 ]] || return 0
    # ${PWD:A} is the symlink-resolved folder, which is what the lane file records.
    # A relative XDG_STATE_HOME is ignored, as lane_entries.py does.
    local state_home=$XDG_STATE_HOME
    [[ $state_home == /* ]] || state_home=$HOME/.local/state
    local folder=${PWD:A}
    # The lane file is pretty-printed, so the worktree sits on a line of its own.
    # This must match what lane_entries.py `_write` writes (indent 2, ensure_ascii off).
    # JSON writes a backslash and a double quote escaped, so escape $PWD the same way before the match.
    local json_pwd=$folder
    json_pwd=${json_pwd//\\/\\\\}
    json_pwd=${json_pwd//\"/\\\"}
    local lane_file lane_json
    for lane_file in $state_home/herdr-lanes/*.json(N); do
        [[ -r $lane_file ]] || continue
        lane_json=$(<$lane_file) || continue
        if [[ $lane_json == *$'\n  "worktree": "'"$json_pwd"'"'* ]]; then
            export CLAUDE_CODE_DISABLE_CRON=1
            return 0
        fi
    done
}
_lane_env_apply
unfunction _lane_env_apply
