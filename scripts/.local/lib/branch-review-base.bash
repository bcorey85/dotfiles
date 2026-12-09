# Sourced by hunk-review-popup and hunk-review-pane: the base a whole-branch review diffs against.

# Prints the merge base of HEAD and branch-base's ref; on master that ref is origin/master.
branch_review_merge_base() {
    local base_line base_ref merge_base
    base_line=$("$HOME/.claude/scripts/tools/branch-base") || return 1
    base_ref=${base_line%% *}
    if ! merge_base=$(git merge-base HEAD "$base_ref"); then
        echo "$(basename "$0"): no merge base with $base_ref" >&2
        return 1
    fi
    echo "$(basename "$0"): branch review against $base_line" >&2
    echo "$merge_base"
}
