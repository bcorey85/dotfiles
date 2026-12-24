# Sourced by the install scripts that run a command on a timer. Needs print.sh.

xml_escape() {
  local text="${1//&/&amp;}"
  text="${text//</"&lt;"}"
  printf '%s' "${text//>/"&gt;"}"
}

# schedule_every <name> <minutes> <description> <command>...
# macOS: LaunchAgent com.dotfiles.<name>. Linux: systemd user timer <name>.timer.
schedule_every() {
  local name="$1" minutes="$2" description="$3"
  shift 3
  local period="every $minutes minutes"
  if [ "$minutes" -eq 1 ]; then
    period="every minute"
  fi

  if [[ "$(uname)" == "Darwin" ]]; then
    local plist="$HOME/Library/LaunchAgents/com.dotfiles.$name.plist"
    local arguments="" word
    for word in "$@"; do
      arguments+="    <string>$(xml_escape "$word")</string>"$'\n'
    done
    mkdir -p "$HOME/Library/LaunchAgents" "$HOME/Library/Logs"

    cat >"$plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>com.dotfiles.$name</string>
  <key>ProgramArguments</key>
  <array>
$arguments  </array>
  <key>StartInterval</key><integer>$((minutes * 60))</integer>
  <key>StandardOutPath</key><string>$HOME/Library/Logs/$name.log</string>
  <key>StandardErrorPath</key><string>$HOME/Library/Logs/$name.log</string>
</dict>
</plist>
PLIST

    launchctl unload "$plist" 2>/dev/null || true
    launchctl load "$plist"
    print_success "LaunchAgent loaded — $period, logs at ~/Library/Logs/$name.log"
    print_info "test now with: launchctl start com.dotfiles.$name"
  elif command -v systemctl &>/dev/null && systemctl --user show-environment &>/dev/null; then
    local unit_dir="$HOME/.config/systemd/user"
    local exec_start
    exec_start=$(printf '"%s" ' "$@")
    mkdir -p "$unit_dir"

    cat >"$unit_dir/$name.service" <<UNIT
[Unit]
Description=$description

[Service]
Type=oneshot
ExecStart=${exec_start% }
UNIT

    cat >"$unit_dir/$name.timer" <<UNIT
[Unit]
Description=Run $name $period

[Timer]
OnBootSec=${minutes}min
OnUnitActiveSec=${minutes}min

[Install]
WantedBy=timers.target
UNIT

    systemctl --user daemon-reload
    systemctl --user enable --now "$name.timer"
    print_success "systemd user timer enabled — $period"
    print_info "test now with: systemctl --user start $name.service"
  else
    print_info "no launchd or systemd user session (WSL?) — run this from cron: $*"
  fi
}
