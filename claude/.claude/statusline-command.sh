#!/bin/bash

# Parse the status JSON text in $1 with one jq call into shell variables. The
# variables are cleared first so a value in the environment never stands in for
# a field. The lines jq printed before a failure are still set; the return
# status is jq's, so a caller that needs a whole reading checks it.
parse_status() {
    local parsed jq_status
    unset cwd model_name context_size used_pct total_in total_out over_200k \
        five_hour_pct five_hour_resets_at seven_day_pct seven_day_resets_at \
        transcript_path reading_at
    parsed=$(echo "$1" | jq -r '
      @sh "cwd=\(.workspace.current_dir)",
      @sh "model_name=\(.model.display_name // "unknown")",
      @sh "context_size=\(.context_window.context_window_size // 0)",
      @sh "used_pct=\(.context_window.used_percentage // 0)",
      @sh "total_in=\(.context_window.total_input_tokens // 0)",
      @sh "total_out=\(.context_window.total_output_tokens // 0)",
      @sh "over_200k=\(.exceeds_200k_tokens // false)",
      @sh "five_hour_pct=\(.rate_limits.five_hour.used_percentage // empty)",
      @sh "five_hour_resets_at=\(.rate_limits.five_hour.resets_at // empty)",
      @sh "seven_day_pct=\(.rate_limits.seven_day.used_percentage // empty)",
      @sh "seven_day_resets_at=\(.rate_limits.seven_day.resets_at // empty)",
      @sh "transcript_path=\(.transcript_path // empty)",
      @sh "reading_at=\(.reading_at // empty)"
    ')
    jq_status=$?
    eval "$parsed"
    return "$jq_status"
}

# Used percent rounded to an integer.
round_pct() {
    printf '%.0f' "$1"
}

# Seconds as the duration text shown on the status line (2d4h, 3h5m, 7m, 12s).
duration_text() {
    local secs=$1
    if [ "$secs" -lt 0 ]; then secs=0; fi
    if [ "$secs" -ge 86400 ]; then
        echo "$(( secs / 86400 ))d$(( (secs % 86400) / 3600 ))h"
    elif [ "$secs" -ge 3600 ]; then
        echo "$(( secs / 3600 ))h$(( (secs % 3600) / 60 ))m"
    elif [ "$secs" -ge 60 ]; then
        echo "$(( secs / 60 ))m"
    else
        echo "${secs}s"
    fi
}

weekly_state_file() {
    printf '%s/state/usage-limits.json' "${CLAUDE_CONFIG_DIR:-$HOME/.claude}"
}

# True when the parsed weekly percent, reset time and reading time are numbers.
weekly_reading_is_valid() {
    [[ $seven_day_pct =~ ^[0-9]+(\.[0-9]+)?$ ]] || return 1
    [[ $seven_day_resets_at =~ ^[0-9]+$ ]] || return 1
    [[ $reading_at =~ ^[0-9]+$ ]]
}

# True when decimal $1 is greater than decimal $2.
decimal_greater() {
    awk -v a="$1" -v b="$2" 'BEGIN { exit !(a + 0 > b + 0) }'
}

# The transcript's mtime in epoch seconds, or nothing when the file is gone.
transcript_mtime() {
    [ -f "$1" ] || return 1
    stat -c %Y "$1" 2>/dev/null || stat -f %m "$1" 2>/dev/null
}

# Save the weekly reading of the parsed status unless the saved one wins. Run it
# in a subshell: it parses the saved file into the same variables.
save_weekly_reading() {
    local new_pct=$seven_day_pct new_resets=$seven_day_resets_at new_at state_file state_dir temp_file
    [ -n "$new_pct" ] && [ -n "$new_resets" ] || return 0
    new_at=$(transcript_mtime "$transcript_path") || return 0
    seven_day_pct=$new_pct seven_day_resets_at=$new_resets reading_at=$new_at
    weekly_reading_is_valid || return 0

    state_file=$(weekly_state_file)
    if [ -f "$state_file" ] && parse_status "$(cat "$state_file")" && weekly_reading_is_valid; then
        [ "$seven_day_resets_at" -gt "$new_resets" ] && return 0
        if [ "$seven_day_resets_at" -eq "$new_resets" ]; then
            decimal_greater "$seven_day_pct" "$new_pct" && return 0
            if ! decimal_greater "$new_pct" "$seven_day_pct" && [ "$reading_at" -ge "$new_at" ]; then
                return 0
            fi
        fi
    fi

    state_dir=$(dirname "$state_file")
    mkdir -p "$state_dir" || return 0
    temp_file=$(mktemp "$state_dir/usage-limits.XXXXXX") || return 0
    printf '{"rate_limits":{"seven_day":{"used_percentage":%s,"resets_at":%s}},"reading_at":%s}' \
        "$new_pct" "$new_resets" "$new_at" > "$temp_file" && mv -f "$temp_file" "$state_file" && return 0
    rm -f "$temp_file"
}

# --weekly: print the saved weekly reading. Exit 1, with no percent, when it is
# missing, bad or past its reset.
print_weekly_reading() {
    local state_file now age
    state_file=$(weekly_state_file)
    if [ ! -e "$state_file" ]; then
        echo "weekly: no saved reading at $state_file"
        return 1
    fi
    if ! parse_status "$(cat "$state_file" 2>/dev/null)" || ! weekly_reading_is_valid; then
        echo "weekly: saved reading is bad: $state_file"
        return 1
    fi
    now=$(date +%s)
    age=$(duration_text $(( now - reading_at )))
    if [ "$seven_day_resets_at" -le "$now" ]; then
        echo "weekly: reset has passed, reading $age old"
        return 1
    fi
    echo "weekly: $(round_pct "$seven_day_pct")% used, resets in $(duration_text $(( seven_day_resets_at - now ))), reading $age old"
}

if [ "$1" = "--weekly" ]; then
    print_weekly_reading
    exit $?
fi

# Read JSON input
input=$(cat)

# Extract all values in a single jq call
parse_status "$input"
parse_ok=$?

# Save the weekly reading, only from input jq read whole; it never changes this
# script's output or exit code.
if [ "$parse_ok" -eq 0 ]; then
    ( save_weekly_reading ) > /dev/null 2>&1 < /dev/null
fi

# Change to the working directory
cd "$cwd" 2>/dev/null || cd ~
dir_name=$(basename "$cwd")

# Colors
GREEN='\033[32m'
RED='\033[31m'
CYAN='\033[36m'
BLUE='\033[34m'
YELLOW='\033[33m'
DIM='\033[2m'
RESET='\033[0m'

# Git info (skip the branch name when it duplicates the directory name, e.g. worktrees)
if git rev-parse --git-dir > /dev/null 2>&1; then
    branch=$(git branch --show-current 2>/dev/null)
    if [ "$branch" = "$dir_name" ]; then
        git_info=""
    else
        git_info=" git:($branch)"
    fi
else
    git_info=""
fi

# Build token info
# Prefer the real token count from the API response over the pct-derived
# estimate — used_percentage clamps at 100 when compaction lags the reported
# window (the 200k/200k pegged-display failure), so the real count is the
# only number that stays honest past the window size.
if [ "$context_size" -gt 0 ]; then
    tokens_used=$(( total_in + total_out ))
    if [ "$tokens_used" -gt 0 ]; then
        used_pct=$(( tokens_used * 100 / context_size ))
        [ "$used_pct" -gt 100 ] && used_pct=100
    else
        # Early in a session the API counts are absent; fall back to pct-derived.
        tokens_used=$(( context_size * used_pct / 100 ))
    fi
    remaining_pct=$(( 100 - used_pct ))

    # Human-readable token counts (e.g., 108k/200k)
    if [ "$tokens_used" -ge 1000 ]; then
        used_display="$((tokens_used / 1000))k"
    else
        used_display="$tokens_used"
    fi
    if [ "$context_size" -ge 1000 ]; then
        size_display="$((context_size / 1000))k"
    else
        size_display="$context_size"
    fi

    # Color code remaining percentage
    if [ "$remaining_pct" -gt 50 ]; then
        pct_color=$GREEN
    elif [ "$remaining_pct" -gt 25 ]; then
        pct_color=$YELLOW
    else
        pct_color=$RED
    fi

    # Build visual bar (10 chars wide)
    bar_width=10
    filled=$(( used_pct * bar_width / 100 ))
    empty=$(( bar_width - filled ))
    bar=""
    for ((i=0; i<filled; i++)); do bar+="█"; done
    for ((i=0; i<empty; i++)); do bar+="░"; done

    over_warn=""
    if [ "$over_200k" = "true" ]; then
        over_warn=" ${RED}>200k${RESET}"
    fi

    token_info=$(printf " ${DIM}[${RESET}${pct_color}%s${RESET} %s${over_warn}${DIM}]${RESET}" "$bar" "$used_display")
else
    token_info=""
fi

# Rate-limit window segment: rate_limit_info <label> <used_pct> <resets_at_epoch>
rate_limit_info() {
    local label=$1 pct=$2 resets_at=$3
    [ -n "$pct" ] && [ -n "$resets_at" ] || return

    # Round used % to integer
    local pct_int
    pct_int=$(round_pct "$pct")

    # Time until reset
    local reset_display
    reset_display=$(duration_text $(( resets_at - $(date +%s) )))

    # Color-code by usage
    local color
    if [ "$pct_int" -ge 90 ]; then
        color=$RED
    elif [ "$pct_int" -ge 70 ]; then
        color=$YELLOW
    else
        color=$GREEN
    fi

    printf " ${DIM}[%s${RESET} ${color}%s%%${RESET} ${DIM}resets in${RESET} %s${DIM}]${RESET}" "$label" "$pct_int" "$reset_display"
}

five_hour_info=$(rate_limit_info "5h" "$five_hour_pct" "$five_hour_resets_at")
seven_day_info=$(rate_limit_info "wk" "$seven_day_pct" "$seven_day_resets_at")

# Two lines: model + branch/dir on top; context + rate limits below.
printf "${GREEN}➜${RESET} ${DIM}[${RESET}%s${DIM}]${RESET} ${CYAN}%s${RESET}%s\n%s%s%s" "$model_name" "$dir_name" "$git_info" "$token_info" "$five_hour_info" "$seven_day_info"
