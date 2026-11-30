# Sourced by herdr-worktree. Facts about how far a base is from another ref; no policy.

# resolves_to_commit <dir> <ref>: succeeds when <ref> names a commit in the repository at <dir>.
resolves_to_commit() {
    git -C "$1" rev-parse --verify --quiet "$2^{commit}" >/dev/null
}

# missing_commit_count <dir> <base> <ref>: commits <ref> has that <base> lacks; returns 1 when either is no commit.
missing_commit_count() {
    local dir="$1" base="$2" ref="$3"
    resolves_to_commit "$dir" "$base" || return 1
    resolves_to_commit "$dir" "$ref" || return 1
    git -C "$dir" rev-list --count "$base..$ref"
}

# upstream_of <dir> <branch>: `upstream ref|remote name|remote ref|track`; remote `.` is local, track `[gone]`: no local tracking ref.
upstream_of() {
    git -C "$1" for-each-ref \
        --format='%(upstream)|%(upstream:remotename)|%(upstream:remoteref)|%(upstream:track)' "refs/heads/$2"
}

# default_ref_of <dir>: origin's default branch as `origin/<name>`; prints nothing and returns 1 when origin/HEAD is unset.
default_ref_of() {
    local full_ref
    full_ref=$(git -C "$1" symbolic-ref --quiet refs/remotes/origin/HEAD) || return 1
    echo "${full_ref#refs/remotes/}"
}

# fetch_quietly <dir> <remote> <full ref>: the ref is a full ref (refs/heads/<name>), since a short name that a tag shares fetches the tag.
fetch_quietly() {
    GIT_TERMINAL_PROMPT=0 git -C "$1" fetch --quiet "$2" "$3"
}
