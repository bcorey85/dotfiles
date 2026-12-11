"""branch_identity.py: the branch a repo's checkout belongs to, also on a detached HEAD.

`branch_of(repo)` tries, in order: the checked-out branch; the branch a rebase in progress will return to; the
branch tip that contains HEAD with the fewest commits ahead of it. It raises BranchUnresolvedError when no branch
qualifies or two tips tie.

usage: branch_identity.py <repo>   prints the branch; exits 4 with the reason on stderr when it is unresolved.
"""
import pathlib
import subprocess
import sys

UNRESOLVED_EXIT = 4
USAGE_EXIT = 2
HEADS_PREFIX = "refs/heads/"
REBASE_DIRS = ("rebase-merge", "rebase-apply")
DETACHED_REBASE_NAME = "detached HEAD"


class BranchUnresolvedError(Exception):
    """No branch could be named for the checkout."""


def git_text(repo, *args):
    """The stripped stdout of a git call in `repo`; None when git fails."""
    done = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True)
    if done.returncode != 0:
        return None

    return done.stdout.strip()


def rebasing_branch(repo):
    """The branch a rebase in progress started from; None when no rebase runs or it started on a detached HEAD."""
    for rebase_dir in REBASE_DIRS:
        head_name_path = git_text(repo, "rev-parse", "--git-path", f"{rebase_dir}/head-name")
        if not head_name_path:
            continue

        head_name_file = pathlib.Path(repo) / head_name_path
        if not head_name_file.is_file():
            continue

        head_name = head_name_file.read_text().strip()
        if head_name and head_name != DETACHED_REBASE_NAME:
            return head_name.removeprefix(HEADS_PREFIX)
    return None


def commits_ahead(repo, tip):
    """How many commits `tip` holds that HEAD does not."""
    count = git_text(repo, "rev-list", "--count", f"HEAD..{tip}")
    if count is None:
        raise BranchUnresolvedError(f"git rev-list could not count HEAD..{tip}")

    return int(count)


def nearest_containing_branch(repo):
    """The branch tip containing HEAD with the fewest commits ahead of it.

    Raises BranchUnresolvedError for none or a tie.
    """
    listing = git_text(repo, "for-each-ref", "--contains", "HEAD", "refs/heads", "--format=%(refname:short)")
    if not listing:
        raise BranchUnresolvedError("no local branch contains HEAD")

    ahead_by_tip = {tip: commits_ahead(repo, tip) for tip in listing.splitlines()}
    fewest = min(ahead_by_tip.values())
    nearest = sorted(tip for tip, ahead in ahead_by_tip.items() if ahead == fewest)
    if len(nearest) > 1:
        raise BranchUnresolvedError(f"branches {', '.join(nearest)} tie as the nearest to HEAD")

    return nearest[0]


def branch_of(repo):
    """The branch of the checkout in `repo`. Raises BranchUnresolvedError."""
    current = git_text(repo, "branch", "--show-current")
    if current:
        return current

    rebasing = rebasing_branch(repo)
    if rebasing:
        return rebasing

    return nearest_containing_branch(repo)


def main(argv):
    if len(argv) != 2:
        print("usage: branch_identity.py <repo>", file=sys.stderr)
        return USAGE_EXIT

    try:
        branch = branch_of(argv[1])
    except BranchUnresolvedError as error:
        print(f"branch_identity: {error}", file=sys.stderr)
        return UNRESOLVED_EXIT

    print(branch)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
