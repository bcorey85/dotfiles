# Sourced by the herdr scripts and .githooks/post-merge: finds the main checkout of a worktree and names a checkout.
# Only require_main_checkout_of calls fail(); its caller defines fail(), which prints its arguments and exits non-zero.

# Print the absolute folder of git's `rev-parse <flag>` answer (for example --git-dir) in folder $1.
# Resolves the path by hand: --path-format=absolute needs git 2.31.
git_folder() {
    local answer
    answer=$(git -C "$1" rev-parse "$2" 2>/dev/null) || return 1
    (cd -P "$1" && cd -P "$answer" && pwd)
}

# Returns 0 when folder $1 is inside a linked worktree, not the main checkout.
is_linked_worktree() {
    local git_dir common_dir
    git_dir=$(git_folder "$1" --git-dir) || return 1
    common_dir=$(git_folder "$1" --git-common-dir) || return 1
    [ "$git_dir" != "$common_dir" ]
}

is_worktree_top() {
    local top_level
    top_level=$(git -C "$1" rev-parse --show-toplevel 2>/dev/null) || return 1
    [ -n "$top_level" ] || return 1
    [ "$(cd -P "$top_level" && pwd)" = "$(cd -P "$1" && pwd)" ]
}

is_bare_repo_root() {
    [ "$(git -C "$1" rev-parse --is-bare-repository 2>/dev/null)" = "true" ]
}

# Print the workspace and session name of checkout $1: its folder name, or <repo>-<folder> in a
# bare layout, where folders such as `main` repeat across repos. herdr-worktree labels the same way.
checkout_label() {
    local folder common
    folder=$(basename "$1")
    common=$(git_folder "$1" --git-common-dir) || common=""
    if [ -z "$common" ] || ! is_bare_repo_root "$common"; then
        printf '%s\n' "$folder"
        return 0
    fi
    [ "$(basename "$common")" != ".bare" ] || common=$(dirname "$common")
    printf '%s-%s\n' "$(basename "$common")" "$folder"
}

# A submodule lists its git dir as the first `worktree` entry. Print the work tree that dir's
# core.worktree names; print entry $1 unchanged when it is not a git dir with core.worktree.
work_tree_of_entry() {
    local entry="$1" configured
    [ -d "$entry" ] || { printf '%s\n' "$entry"; return 0; }
    configured=$(git --git-dir="$entry" config core.worktree 2>/dev/null) || configured=""
    if [ -z "$configured" ]; then
        printf '%s\n' "$entry"
        return 0
    fi
    (cd -P "$entry" && cd -P "$configured" && pwd)
}

# Print the main checkout (or bare repository directory) of worktree $1.
# Refuses a missing entry or a separate-git-dir non-worktree.
require_main_checkout_of() {
    local wt="$1" listing first_entry next_line
    listing=$(git -C "$wt" worktree list --porcelain) || fail "could not list the worktrees of $wt; nothing changed"
    first_entry=$(sed -n '1s/^worktree //p' <<<"$listing")
    next_line=$(sed -n 2p <<<"$listing")
    if [ -n "$first_entry" ] && [ "$next_line" = "bare" ] && [ -d "$first_entry" ]; then
        printf '%s\n' "$first_entry"
        return 0
    fi
    local checkout
    checkout=$(work_tree_of_entry "$first_entry")
    if [ -z "$checkout" ] || ! is_worktree_top "$checkout"; then
        fail "the main checkout of $wt is bare, missing or not a work tree; nothing changed"
    fi
    printf '%s\n' "$checkout"
}

