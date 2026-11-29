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
      def scalar: if type == "array" then error("array") else . end;
      @sh "cwd=\(.workspace.current_dir | scalar)",
      @sh "model_name=\(.model.display_name // "unknown" | scalar)",
      @sh "context_size=\(.context_window.context_window_size // 0 | scalar)",
      @sh "used_pct=\(.context_window.used_percentage // 0 | scalar)",
      @sh "total_in=\(.context_window.total_input_tokens // 0 | scalar)",
      @sh "total_out=\(.context_window.total_output_tokens // 0 | scalar)",
      @sh "over_200k=\(.exceeds_200k_tokens // false | scalar)",
      @sh "five_hour_pct=\(.rate_limits.five_hour.used_percentage // empty | scalar)",
      @sh "five_hour_resets_at=\(.rate_limits.five_hour.resets_at // empty | scalar)",
      @sh "seven_day_pct=\(.rate_limits.seven_day.used_percentage // empty | scalar)",
      @sh "seven_day_resets_at=\(.rate_limits.seven_day.resets_at // empty | scalar)",
      @sh "transcript_path=\(.transcript_path // empty | scalar)",
      @sh "reading_at=\(.reading_at // empty | scalar)"
    ')
    jq_status=$?
    eval "$parsed"
    return "$jq_status"
}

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

# True when the parsed weekly percent is a decimal number with no leading zero
# and at most 3 integer digits, and both times are whole numbers of 1 to 12
# digits with no leading zero.
weekly_reading_is_valid() {
    [[ $seven_day_pct =~ ^(0|[1-9][0-9]{0,2})(\.[0-9]+)?$ ]] || return 1
    [[ $seven_day_resets_at =~ ^[1-9][0-9]{0,11}$ ]] || return 1
    [[ $reading_at =~ ^[1-9][0-9]{0,11}$ ]]
}

# True when the saved reading (percent, reset, reading time in $1-$3) wins over the new one ($4-$6).
saved_reading_wins() {
    awk -v saved_pct="$1" -v saved_reset="$2" -v saved_at="$3" \
        -v new_pct="$4" -v new_reset="$5" -v new_at="$6" '
        BEGIN {
            if (saved_reset+0 != new_reset+0) exit !(saved_reset+0 > new_reset+0)
            if (saved_pct+0 != new_pct+0) exit !(saved_pct+0 > new_pct+0)
            exit !(saved_at+0 >= new_at+0)
        }'
}

# The transcript's mtime in epoch seconds, or nothing when the file is gone.
transcript_mtime() {
    [ -f "$1" ] || return 1
    stat -c %Y "$1" 2>/dev/null || stat -f %m "$1" 2>/dev/null
}

# Save the weekly reading of the parsed status unless the saved one wins. Run it
# in a subshell: it parses the saved file into the same variables.
save_weekly_reading() {
    local new_pct new_resets new_at state_file state_dir temp_file
    reading_at=$(transcript_mtime "$transcript_path") || return
    weekly_reading_is_valid || return
    new_pct=$seven_day_pct new_resets=$seven_day_resets_at new_at=$reading_at

    state_file=$(weekly_state_file)
    if [ -f "$state_file" ] && parse_status "$(cat "$state_file")" && weekly_reading_is_valid \
        && saved_reading_wins "$seven_day_pct" "$seven_day_resets_at" "$reading_at" "$new_pct" "$new_resets" "$new_at"; then
        return
    fi

    state_dir=${state_file%/*}
    mkdir -p "$state_dir"
    temp_file=$(mktemp "$state_dir/usage-limits.XXXXXX") || return
    printf '{"rate_limits":{"seven_day":{"used_percentage":%s,"resets_at":%s}},"reading_at":%s}' \
        "$new_pct" "$new_resets" "$new_at" > "$temp_file" && mv -f "$temp_file" "$state_file" || rm -f "$temp_file"
}

# --weekly: print the saved weekly reading. Exit 1, with no percent, when it is
# missing, bad or past its reset.
print_weekly_reading() {
    local state_file now age age_secs left_secs left_text percent_text
    state_file=$(weekly_state_file)
    if [ ! -e "$state_file" ]; then
        echo "weekly: no saved reading at $state_file"
        return 1
    fi
    if ! parse_status "$(cat "$state_file" 2>/dev/null)" 2>/dev/null || ! weekly_reading_is_valid; then
        echo "weekly: saved reading is bad: $state_file"
        return 1
    fi
    now=$(date +%s)
    age_secs=$(( now - reading_at ))
    age=$(duration_text "$age_secs")
    if [ "$seven_day_resets_at" -le "$now" ]; then
        echo "weekly: reset has passed, reading $age old"
        return 1
    fi
    left_secs=$(( seven_day_resets_at - now ))
    left_text=$(duration_text "$left_secs")
    percent_text=$(round_pct "$seven_day_pct")
    echo "weekly: ${percent_text}% used, resets in $left_text, reading $age old"
}

if [ "$1" = "--weekly" ]; then
    print_weekly_reading
    exit $?
fi

# Read JSON input
input=$(cat)

# Save the weekly reading, only from input jq read whole; it never changes this
# script's output or exit code.
if parse_status "$input"; then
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
    local secs_left=$(( resets_at - $(date +%s) )) reset_display
    reset_display=$(duration_text "$secs_left")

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
