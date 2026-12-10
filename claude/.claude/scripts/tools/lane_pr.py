#!/usr/bin/env python3
"""Open a regular PR for an issue's checked-out lane, and land that exact PR."""

import argparse
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "lib"))
import github_run
import script_utils


class LanePRError(RuntimeError):
    """The issue PR could not be opened or landed safely."""


def git(lane, *args, check=True):
    return script_utils.run_or_raise(["git", *args], LanePRError, cwd=lane, check=check)


def pr_key(branch):
    return f"branch.{branch}.lane-pr"


def recorded_pr(lane, branch):
    if not branch:
        return ""
    result = git(lane, "config", "--get", pr_key(branch), check=False)
    if result.returncode not in (0, 1):
        raise LanePRError(result.stderr.strip())
    return result.stdout.strip()


def github(lane, repo, *args):
    return github_run.gh_call(lane, *args, "--repo", repo).stdout.strip()


def github_json(lane, repo, *args):
    try:
        return json.loads(github(lane, repo, *args))
    except ValueError as error:
        raise LanePRError("GitHub returned invalid PR JSON") from error


def publish_start(lane, remote, base, branch, issue):
    git(lane, "fetch", remote, base)
    if git(lane, "status", "--porcelain").stdout.strip():
        raise LanePRError("start the PR from a clean lane")
    if git(lane, "rev-list", "--count", "FETCH_HEAD..HEAD").stdout.strip() == "0":
        # GitHub requires a head commit that the base does not already have.
        git(lane, "commit", "--allow-empty", "-m", f"Start {issue}")
    elif git(lane, "diff", "--quiet", "FETCH_HEAD...HEAD", check=False).returncode:
        raise LanePRError("open the PR before committing implementation work")
    head = git(lane, "rev-parse", "HEAD").stdout.strip()
    github_run.push_lane_branch(lane, remote, branch, head)


def open_pr(lane, remote, repo, base, branch, issue, title):
    current = git(lane, "branch", "--show-current").stdout.strip()
    if not current or current == base or current != branch:
        raise LanePRError(f"check out the lane branch {branch!r}, not the base or detached HEAD, in {lane}")
    matches = github_json(lane, repo, "pr", "list", "--head", branch, "--base", base,
                          "--json", "url,body,isDraft,isCrossRepository")
    existing = next((pr for pr in matches if not pr["isCrossRepository"]), None)
    link = f"Tracks {issue}."
    if existing:
        url = reuse_pr(lane, repo, existing, link)
    elif recorded_pr(lane, branch):
        raise LanePRError("the recorded PR is no longer open on this branch and base")
    else:
        publish_start(lane, remote, base, branch, issue)
        url = github(lane, repo, "pr", "create", "--head", branch, "--base", base, "--title", title, "--body", link)
    git(lane, "config", pr_key(branch), url)
    return url


def reuse_pr(lane, repo, pr, link):
    url = pr["url"]
    if pr["isDraft"]:
        github(lane, repo, "pr", "ready", url)
    if link not in pr["body"].splitlines():
        github(lane, repo, "pr", "edit", url, "--body", f"{pr['body'].rstrip()}\n\n{link}")
    return url


def pr_status(lane, repo, url, base, branch):
    fields = "url,state,isDraft,isCrossRepository,headRefName,baseRefName,headRefOid,mergeCommit"
    pr = github_json(lane, repo, "pr", "view", url, "--json", fields)
    if (pr["url"] != url or pr["headRefName"] != branch or pr["baseRefName"] != base or branch == base
            or pr["isCrossRepository"] or pr["isDraft"]):
        raise LanePRError(f"{url} is not the regular PR for {branch} into {base}")
    return pr


def merge_pr(lane, remote, repo, url, branch, head, base):
    pr = pr_status(lane, repo, url, base, branch)
    if pr["headRefOid"] != head or pr["state"] not in ("OPEN", "MERGED"):
        raise LanePRError(f"{url} is closed or its head is not the checked commit {head}")
    if pr["state"] == "OPEN":
        github(lane, repo, "pr", "merge", url, "--merge", "--match-head-commit", head)
        pr = pr_status(lane, repo, url, base, branch)
    if pr["state"] != "MERGED" or not pr["mergeCommit"]:
        raise LanePRError(f"{url} has not merged; GitHub may be waiting for checks or a merge queue")
    try:
        delete_remote_branch(lane, remote, branch, head)
    except LanePRError as error:
        print(f"{url} merged; remote branch cleanup failed: {error}", file=sys.stderr)
    return pr["mergeCommit"]["oid"]


def delete_remote_branch(lane, remote, branch, head):
    ref = f"refs/heads/{branch}"
    actual = git(lane, "ls-remote", "--heads", remote, ref).stdout.strip()
    if not actual:
        return
    if actual.split()[0] != head:
        raise LanePRError(f"{remote}/{branch} no longer points to the merged head; left it in place")
    # The lease keeps concurrent pushes between ls-remote and deletion safe.
    git(lane, "push", f"--force-with-lease={ref}:{head}", remote, f":{ref}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lane")
    parser.add_argument("branch")
    parser.add_argument("issue")
    parser.add_argument("title")
    parser.add_argument("--remote", default="origin")
    parser.add_argument("--base")
    args = parser.parse_args()
    try:
        repo = github_run.remote_repo(args.lane, args.remote)
        base = args.base or github_run.gh_call(args.lane, "repo", "view", repo, "--json", "defaultBranchRef",
                                               "--jq", ".defaultBranchRef.name").stdout.strip()
        print(open_pr(args.lane, args.remote, repo, base, args.branch, args.issue, args.title))
    except (LanePRError, github_run.GithubRunError) as error:
        parser.exit(1, f"lane_pr: {error}\n")


if __name__ == "__main__":
    main()
