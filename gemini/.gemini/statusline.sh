#!/bin/bash
# CLAUDE_CONFIG_DIR keeps the script's saved weekly reading apart from Claude's.

to_claude_shape='
  def window($bucket):
    if $bucket and $bucket.reset_in_seconds > 0 then
      {used_percentage: ((1 - $bucket.remaining_fraction) * 100),
       resets_at: ($bucket.reset_time | fromdateiso8601)}
    else empty end;
  (if (.model.id // "" | startswith("Gemini")) then "gemini" else "3p" end) as $family
  | .rate_limits = ({}
      + ({five_hour: window(.quota[$family + "-5h"])} // {})
      + ({seven_day: window(.quota[$family + "-weekly"])} // {}))
'

export CLAUDE_CONFIG_DIR="${XDG_CACHE_HOME:-$HOME/.cache}/agy"
jq -c "$to_claude_shape" | bash "$HOME/.claude/statusline-command.sh"
