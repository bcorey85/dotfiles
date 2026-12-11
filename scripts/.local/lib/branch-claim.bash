# Sourced by herdr-worktree. One claim file per repo and branch under $XDG_STATE_HOME/branch-claims.
# A claim blocks another session while its branch exists and for this many minutes after its last claim.
BRANCH_CLAIM_GRACE_MINUTES=2

# write_claim_json <session name> <branch> <main checkout>
write_claim_json() {
    jq -n --arg owner "$1" --arg branch "$2" --arg repo "$3" '{owner: $owner, branch: $branch, repo: $repo}'
}

# write_claim_atomically <claim dir> <claim file> <session name> <branch> <main checkout>
write_claim_atomically() {
    local claim_dir="$1" target="$2" owner="$3" branch="$4" repo="$5" tmp
    tmp=$(mktemp "$claim_dir/.claim.XXXXXX") || return 1
    if ! write_claim_json "$owner" "$branch" "$repo" >"$tmp"; then
        rm -f "$tmp"
        return 1
    fi
    if ! mv -f "$tmp" "$target"; then
        rm -f "$tmp"
        return 1
    fi
}

# claim_branch <main checkout> <branch> <session name>
# Returns 0 when the session holds the claim (new, its own or taken over from a stale one).
# Returns 1 and prints the owner's name on stdout when another live claim holds the branch.
claim_branch() {
    local main_checkout="$1" branch="$2" session_name="$3"
    local state_home="$HOME/.local/state"
    if [[ "${XDG_STATE_HOME:-}" == /* ]]; then
        state_home="$XDG_STATE_HOME"
    fi
    local claim_dir="$state_home/branch-claims"
    if ! mkdir -p "$claim_dir" 2>/dev/null; then
        return 0
    fi
    local key
    key=$(printf '%s\n%s' "$main_checkout" "$branch" | cksum | cut -d' ' -f1)
    local lock_dir="$claim_dir/$key.lock"

    # Run inside a subshell so the EXIT trap stays local and always releases the lockdir.
    (
        # The trap reads only this subshell-global: function locals can be gone when the EXIT trap runs.
        lock_held=""
        cleanup_claim_lock() {
            [ -z "$lock_held" ] || rmdir "$lock_held" 2>/dev/null || true
        }
        trap cleanup_claim_lock EXIT

        attempts=0
        while ! mkdir "$lock_dir" 2>/dev/null; do
            if [ -n "$(find "$lock_dir" -maxdepth 0 -mmin +1 2>/dev/null)" ]; then
                rmdir "$lock_dir" 2>/dev/null || true
                continue
            fi
            attempts=$((attempts + 1))
            if [ "$attempts" -ge 200 ]; then
                echo "unknown"
                exit 1
            fi
            sleep 0.05
        done
        lock_held="$lock_dir"

        slot=0
        while :; do
            if [ "$slot" -eq 0 ]; then
                claim_file="$claim_dir/$key.json"
            else
                claim_file="$claim_dir/$key-$slot.json"
            fi

            if [ ! -e "$claim_file" ]; then
                write_claim_atomically "$claim_dir" "$claim_file" "$session_name" "$branch" "$main_checkout"
                exit 0
            fi

            file_repo=$(jq -r '.repo // empty' "$claim_file" 2>/dev/null) || file_repo=""
            file_branch=$(jq -r '.branch // empty' "$claim_file" 2>/dev/null) || file_branch=""
            if { [ -n "$file_repo" ] || [ -n "$file_branch" ]; } \
                && { [ "$file_repo" != "$main_checkout" ] || [ "$file_branch" != "$branch" ]; }; then
                slot=$((slot + 1))
                continue
            fi

            owner=$(jq -r '.owner // empty' "$claim_file" 2>/dev/null) || owner=""
            if [ "$owner" = "$session_name" ]; then
                touch "$claim_file"
                exit 0
            fi

            branch_exists=""
            git -C "$main_checkout" show-ref --verify --quiet "refs/heads/$branch" && branch_exists=1
            recent=""
            [ -z "$(find "$claim_file" -mmin "-$BRANCH_CLAIM_GRACE_MINUTES" 2>/dev/null)" ] || recent=1
            if [ -n "$branch_exists" ] || [ -n "$recent" ]; then
                echo "${owner:-unknown}"
                exit 1
            fi

            write_claim_atomically "$claim_dir" "$claim_file" "$session_name" "$branch" "$main_checkout"
            exit 0
        done
    )
}
