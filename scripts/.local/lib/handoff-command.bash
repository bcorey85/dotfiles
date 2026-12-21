# Sourced by hunk-review-popup and hunk-review-pane. The list of handoff targets that run a
# tool (lazygit, nvim); `claude`, written by the extension's `S` in the popup, is checked by
# is_notes_sent_target below.

is_handoff_target() {
    case "$1" in
        lazygit | nvim) return 0 ;;
        *) return 1 ;;
    esac
}

# `claude`: the extension's `S` already sent /cc to the Claude pane, so no tool runs.
is_notes_sent_target() {
    [ "$1" = claude ]
}

# Replaces the calling shell with the tool for target $1 (callers run it in a subshell when
# they must survive). Returns 1 with a message, and no exec, for an unknown target.
exec_handoff_tool() {
    if ! is_handoff_target "$1"; then
        echo "$(basename "$0"): unknown handoff target '$1' — enter to close"
        read -r _
        return 1
    fi
    exec env -u HUNK_REVIEW_HANDOFF -u HUNK_REVIEW_PIDFILE -u HUNK_REVIEW_PANE "$1"
}
