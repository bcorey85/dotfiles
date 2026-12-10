# Sourced by herdr-dev, herdr-lane-resume, herdr-worktree, herdr-phase-change and herdr-worktree-watch, and by
# scripts/.local/lib/lane_list.py (for herdr-lane-sweep and herdr-worktree-prune).
# Sets the toolkit scripts' paths, each overridable by an environment variable,
# and lane_claude, the command a lane's Claude session starts with.

# shellcheck disable=SC2034
lanes_cli=${HERDR_LANES_CLI:-$HOME/.claude/scripts/tools/lanes.py}
# shellcheck disable=SC2034
session_pane=${HERDR_SESSION_PANE:-$HOME/.claude/scripts/tools/session_pane.py}
# shellcheck disable=SC2034
push_branch_cli=${HERDR_PUSH_BRANCH_CLI:-$HOME/.claude/scripts/tools/push_branch.py}
# The command a lane's Claude session starts with: the cron scheduler is off.
# shellcheck disable=SC2034
lane_claude="CLAUDE_CODE_DISABLE_CRON=1 claude"
