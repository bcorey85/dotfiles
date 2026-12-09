# Sourced by hunk-review-popup and hunk-review-pane: the base a whole-branch review diffs against.

# Prints the merge base of HEAD and branch-base's ref; on master that ref is origin/master.
branch_review_merge_base() {
    local base_line
    base_line=$(branch_review_base_line) || return 1
    branch_review_merge_base_from "$base_line"
}

# Prints branch-base's line: the ref, then its reason. May call the network.
branch_review_base_line() {
    "$HOME/.claude/scripts/tools/branch-base"
}

# Prints the merge base of HEAD and the ref in a branch-base line; local git only.
branch_review_merge_base_from() {
    local base_line=$1 base_ref merge_base
    base_ref=${base_line%% *}
    if ! merge_base=$(git merge-base HEAD "$base_ref"); then
        echo "$(basename "$0"): no merge base with $base_ref" >&2
        return 1
    fi
    echo "$(basename "$0"): branch review against $base_line" >&2
    echo "$merge_base"
}
