#!/bin/bash
# Runs the full install/stow on a pre-#139 layout in a synthetic HOME, then again, and checks the result.
# Run it after the Phase 1 commit: it clones this worktree's committed HEAD.
set -euo pipefail

WORKTREE="$(git -C "$(dirname "${BASH_SOURCE[0]}")" rev-parse --show-toplevel)"
if [ -n "$(git -C "$WORKTREE" status --porcelain install)" ]; then
    echo "refusing: install/ has uncommitted changes in $WORKTREE" >&2
    exit 1
fi

T="$(mktemp -d)"
export HOME="$T/home"
case "$HOME" in
    "$T"/*) ;;
    *) echo "refusing: HOME is not under $T" >&2; exit 1 ;;
esac
trap 'rm -rf "$T"' EXIT

step() { echo "== $*"; }
fail() { echo "FAIL: $*" >&2; exit 1; }

snapshot() {
    (
        cd "$HOME"
        find . -path ./dotfiles/.git -prune -o -path ./dotfiles/agent-toolkit/.git -prune -o -print \
            | LC_ALL=C sort \
            | while IFS= read -r entry; do
                if [ -L "$entry" ]; then
                    echo "L $entry $(readlink "$entry")"
                elif [ -d "$entry" ]; then
                    echo "D $entry"
                else
                    echo "F $entry $(cksum < "$entry")"
                fi
            done
    )
}

step "1. clone HEAD, check out the pre-#139 commit"
mkdir -p "$HOME"
NEW_SHA="$(git -C "$WORKTREE" rev-parse HEAD)"
git clone -q "$WORKTREE" "$HOME/dotfiles"
git -C "$HOME/dotfiles" checkout -q "551dd35f7^"

step "2. stub systemctl, real ~/.local/bin and ~/.local/lib"
mkdir -p "$T/stub" "$HOME/.local/bin" "$HOME/.local/lib"
printf '#!/bin/sh\nexit 0\n' > "$T/stub/systemctl"
chmod 755 "$T/stub/systemctl"
export PATH="$T/stub:$PATH"

step "3. old install/stow builds the pre-#139 links"
"$HOME/dotfiles/install/stow" ubuntu || echo "old install/stow exited $? (continuing)"

step "4. seed old-dir runtime state and ~/.local/bin/pi"
mkdir -p "$HOME/dotfiles/claude/.claude/projects/p" "$HOME/dotfiles/pi/.pi/agent/bin"
echo "local rules" > "$HOME/dotfiles/claude/.claude/CLAUDE.local.md"
echo "session" > "$HOME/dotfiles/claude/.claude/projects/p/s.jsonl"
echo "history" > "$HOME/dotfiles/claude/.claude/history.jsonl"
echo '{"token": "real"}' > "$HOME/dotfiles/pi/.pi/agent/auth.json"
printf '#!/bin/sh\necho pi 1.0\n' > "$HOME/dotfiles/pi/.pi/agent/bin/pi"
chmod 755 "$HOME/dotfiles/pi/.pi/agent/bin/pi"
rm -f "$HOME/.local/bin/pi"
ln -s "$HOME/.pi/agent/bin/pi" "$HOME/.local/bin/pi"

step "5. check out the new commit"
# The old install/stow set the pi-settings clean filter after checkout, so git sees settings.json as changed.
git -C "$HOME/dotfiles" checkout -q -f "$NEW_SHA"

step "6. initialise the submodule from this worktree's agent-toolkit"
git -C "$HOME/dotfiles" config submodule.agent-toolkit.url "$WORKTREE/agent-toolkit"
git -C "$HOME/dotfiles" -c protocol.file.allow=always submodule update --init

step "7. new install/stow"
"$HOME/dotfiles/install/stow" ubuntu

step "8. assertions"
"$HOME/.local/bin/pi" > /dev/null || fail "~/.local/bin/pi does not run"
[ -r "$HOME/.claude/CLAUDE.local.md" ] || fail "CLAUDE.local.md is not readable"
dangling="$(find -L "$HOME/.gemini" -type l)"
[ -z "$dangling" ] || fail "dangling links under ~/.gemini: $dangling"
left="$(find "$HOME/dotfiles/claude" "$HOME/dotfiles/gemini" "$HOME/dotfiles/pi" -type f 2>/dev/null || true)"
[ -z "$left" ] || fail "files left in the old dirs: $left"

step "9. second install/stow changes nothing"
snapshot > "$T/snapshot-1"
git -C "$HOME/dotfiles/agent-toolkit" status --porcelain > "$T/status-1"
"$HOME/dotfiles/install/stow" ubuntu
snapshot > "$T/snapshot-2"
git -C "$HOME/dotfiles/agent-toolkit" status --porcelain > "$T/status-2"
diff -u "$T/snapshot-1" "$T/snapshot-2" || fail "the HOME snapshot changed on the second run"
diff -u "$T/status-1" "$T/status-2" || fail "agent-toolkit status changed on the second run"

echo "PASS"
