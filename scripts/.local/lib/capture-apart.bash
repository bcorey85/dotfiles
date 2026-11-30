# Sourced by herdr-lane-resume and herdr-worktree-watch.
# capture_apart <command> [args...]: stdout to captured_out, stderr to captured_err, returns the command's status.

capture_apart() {
    local err_file status=0
    captured_out=""
    captured_err=""
    if ! err_file=$(mktemp); then
        captured_err="capture_apart: mktemp failed"
        return 1
    fi
    captured_out=$("$@" 2>"$err_file") || status=$?
    captured_err=$(cat "$err_file")
    rm -f "$err_file"
    return "$status"
}
