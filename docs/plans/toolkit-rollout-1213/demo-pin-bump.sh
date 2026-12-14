#!/bin/bash
# Runs this worktree's toolkit-pin-bump against a local bare toolkit with a newer tag and a stub gh,
# then reruns it with an open PR. Nothing reaches GitHub.
set -euo pipefail

WORKTREE="$(git -C "$(dirname "${BASH_SOURCE[0]}")" rev-parse --show-toplevel)"
SCRIPT="$WORKTREE/.github/scripts/toolkit-pin-bump"
BRANCH_TAG="toolkit-2026-W51"
BOT_BRANCH="bot/toolkit-pin-$BRANCH_TAG"

T="$(mktemp -d)"
trap 'rm -rf "$T"' EXIT

step() { echo "== $*"; }
fail() { echo "FAIL: $*" >&2; exit 1; }

GIT_DEMO=(git -c user.name=demo -c user.email=demo@example.invalid -c commit.gpgsign=false -c tag.gpgsign=false)

run_bump() {
    (
        cd "$T/dot"
        env -u TAG -u DRY_RUN GH_LOG="$T/gh.log" GH_PR_LIST="$T/pr-list.json" PATH="$T/stub:$PATH" \
            "$SCRIPT" --remote "${BUMP_REMOTE:-$T/toolkit.git}" "$@"
    )
}

step "1. clone this repo through a bare origin"
SHA="$(git -C "$WORKTREE" rev-parse HEAD)"
OLD_PIN="$(git -C "$WORKTREE" rev-parse HEAD:agent-toolkit)"
git clone -q --bare "$WORKTREE" "$T/dotfiles.git"
git clone -q "$T/dotfiles.git" "$T/dot"
git -C "$T/dot" checkout -q --detach "$SHA"

step "2. bare toolkit with a newer tag"
git clone -q --bare "$WORKTREE/agent-toolkit" "$T/toolkit.git"
git clone -q "$T/toolkit.git" "$T/tk"
git -C "$T/tk" checkout -q --detach "$OLD_PIN"
"${GIT_DEMO[@]}" -C "$T/tk" commit -q --allow-empty -m "demo: newer toolkit commit"
git -C "$T/tk" tag "$BRANCH_TAG"
NEW_PIN="$(git -C "$T/tk" rev-parse HEAD)"
git -C "$T/tk" push -q origin HEAD:refs/heads/master "refs/tags/$BRANCH_TAG"

step "3. stub gh"
mkdir -p "$T/stub"
cat > "$T/stub/gh" <<'STUB'
#!/bin/bash
printf '%s ' "$@" >> "$GH_LOG"
echo >> "$GH_LOG"
case "$1 $2" in
    "pr list")
        # Same answers as the server-side queries: --head filters to one branch as "number state",
        # otherwise the open bot PRs as "number state head".
        head_filter=""
        prev=""
        for arg in "$@"; do
            if [ "$prev" = "--head" ]; then head_filter="$arg"; fi
            prev="$arg"
        done
        if [ -n "$head_filter" ]; then
            jq -r --arg head "$head_filter" '.[] | select(.headRefName == $head) | "\(.number) \(.state)"' "$GH_PR_LIST"
        else
            jq -r '.[] | select(.state == "OPEN") | "\(.number) \(.state) \(.headRefName)"' "$GH_PR_LIST"
        fi
        ;;
    "run list") echo '[]' ;;
    "pr create") echo "https://github.com/x/y/pull/1" ;;
esac
exit 0
STUB
chmod 755 "$T/stub/gh"
echo '[]' > "$T/pr-list.json"
: > "$T/gh.log"

step "4. first run bumps"
HEAD_BEFORE="$(git -C "$T/dot" rev-parse HEAD)"
STATUS_BEFORE="$(git -C "$T/dot" status --porcelain)"
run_bump > "$T/out-1"
cat "$T/out-1"
first_line="$(head -n 1 "$T/out-1")"
case "$first_line" in
    bump:*) ;;
    *) fail "first line does not start with 'bump:': $first_line" ;;
esac

step "5. bot branch holds the new gitlink"
git -C "$T/dotfiles.git" rev-parse --verify -q "refs/heads/$BOT_BRANCH" > /dev/null || fail "no $BOT_BRANCH on the origin"
gitlink="$(git -C "$T/dotfiles.git" ls-tree "refs/heads/$BOT_BRANCH" agent-toolkit | awk '{print $3}')"
[ "$gitlink" = "$NEW_PIN" ] || fail "gitlink is $gitlink, expected $NEW_PIN"

step "6. gh calls in order"
create_line="$(grep -n '^pr create ' "$T/gh.log" | head -n 1 | cut -d: -f1)" || fail "no pr create"
merge_line="$(grep -n "^pr merge .*--auto --merge" "$T/gh.log" | head -n 1 | cut -d: -f1)" || fail "no auto-merge"
dispatch_line="$(grep -n "^workflow run script-tests.yml .*$BOT_BRANCH" "$T/gh.log" | head -n 1 | cut -d: -f1)" || fail "no dispatch on $BOT_BRANCH"
[ "$create_line" -lt "$merge_line" ] || fail "pr create is not before auto-merge"
[ "$merge_line" -lt "$dispatch_line" ] || fail "auto-merge is not before the dispatch"

step "7. caller checkout untouched"
[ "$(git -C "$T/dot" rev-parse HEAD)" = "$HEAD_BEFORE" ] || fail "HEAD moved"
[ "$(git -C "$T/dot" status --porcelain)" = "$STATUS_BEFORE" ] || fail "git status changed"

step "8. rerun with the open PR is a no-op"
echo "[{\"number\":1,\"state\":\"OPEN\",\"headRefName\":\"$BOT_BRANCH\"}]" > "$T/pr-list.json"
refs_before="$(git -C "$T/dotfiles.git" for-each-ref)"
: > "$T/gh.log"
run_bump > "$T/out-2"
cat "$T/out-2"
head -n 1 "$T/out-2" | grep -q "^no change: open PR #1 already pins $BRANCH_TAG$" || fail "rerun first line is not the already-pins line"
[ "$(git -C "$T/dotfiles.git" for-each-ref)" = "$refs_before" ] || fail "rerun changed origin refs"
if grep -q '^pr create ' "$T/gh.log"; then fail "rerun opened a PR"; fi

step "9. DRY_RUN=false still runs for real"
: > "$T/gh.log"
(
    cd "$T/dot"
    env -u TAG DRY_RUN=false GH_LOG="$T/gh.log" GH_PR_LIST="$T/pr-list.json" PATH="$T/stub:$PATH" \
        "$SCRIPT" --remote "$T/toolkit.git"
) > "$T/out-3"
cat "$T/out-3"
head -n 1 "$T/out-3" | grep -q "^no change: open PR #1 already pins $BRANCH_TAG$" || fail "DRY_RUN=false first line is not the already-pins line"
if head -n 1 "$T/out-3" | grep -q '^would '; then fail "DRY_RUN=false ran as a dry run"; fi
grep -q '^pr merge ' "$T/gh.log" || fail "DRY_RUN=false made no gh call"

step "10. a PR closed without merging is skipped"
echo "[{\"number\":1,\"state\":\"CLOSED\",\"headRefName\":\"$BOT_BRANCH\"}]" > "$T/pr-list.json"
refs_before="$(git -C "$T/dotfiles.git" for-each-ref)"
: > "$T/gh.log"
closed_status=0
run_bump > "$T/out-4" || closed_status=$?
cat "$T/out-4"
[ "$closed_status" = 0 ] || fail "closed-PR run exited $closed_status"
[ "$(head -n 1 "$T/out-4")" = "no change: PR for $BRANCH_TAG was closed without merging; skipping" ] || fail "closed-PR first line is wrong"
[ "$(git -C "$T/dotfiles.git" for-each-ref)" = "$refs_before" ] || fail "closed-PR run changed origin refs"
if grep -q '^pr create \|^pr merge ' "$T/gh.log"; then fail "closed-PR run wrote through gh"; fi

step "11. a tag that does not descend from the pin fails"
git clone -q --bare "$T/toolkit.git" "$T/diverged.git"
git -C "$T/diverged.git" tag -d "$BRANCH_TAG" > /dev/null
ORPHAN_TREE="$(git -C "$T/diverged.git" hash-object -t tree -w /dev/null)"
ORPHAN="$("${GIT_DEMO[@]}" -C "$T/diverged.git" commit-tree "$ORPHAN_TREE" -m "demo: unrelated history")"
git -C "$T/diverged.git" tag "$BRANCH_TAG" "$ORPHAN"
echo '[]' > "$T/pr-list.json"
refs_before="$(git -C "$T/dotfiles.git" for-each-ref)"
: > "$T/gh.log"
diverged_status=0
BUMP_REMOTE="$T/diverged.git" run_bump > "$T/out-5" 2> "$T/err-5" || diverged_status=$?
cat "$T/err-5"
[ "$diverged_status" = 1 ] || fail "diverged run exited $diverged_status, expected 1"
grep -q 'have diverged' "$T/err-5" || fail "diverged run did not say so"
[ "$(git -C "$T/dotfiles.git" for-each-ref)" = "$refs_before" ] || fail "diverged run changed origin refs"
if grep -q '^pr ' "$T/gh.log"; then fail "diverged run called gh pr"; fi

echo "PASS"
