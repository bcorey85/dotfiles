#!/usr/bin/env python3
"""Open or reuse a regular PR for a checked-out issue lane."""

import argparse
import json
import pathlib
import re
import sys
from urllib.parse import quote

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "lib"))
import github_run
import script_utils

PR_FIELDS = "url,state,body,isDraft,isCrossRepository,headRefName,baseRefName,headRefOid,mergeCommit"


class LanePRError(RuntimeError):
    """The issue PR could not be opened or landed safely."""


def lane_git(lane, *args, check=True):
    return script_utils.run_or_raise(["git", *args], LanePRError, cwd=lane, check=check)


def github_repo(remote_url):
    matched = re.fullmatch(r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)"
                           r"([\w.-]+/[\w.-]+?)(?:\.git)?/?", remote_url)
    return matched[1] if matched else None


def github(lane, repo, *args):
    return github_run.gh_call(lane, *args, "--repo", repo).stdout.strip()


def parse_pr_json(raw):
    try:
        return json.loads(raw)
    except ValueError as error:
        raise LanePRError("GitHub returned invalid PR JSON") from error


def prs_for_branch(lane, repo, branch):
    raw = github(lane, repo, "pr", "list", "--head", branch, "--state", "all", "--json", PR_FIELDS)
    return [pr for pr in parse_pr_json(raw) if not pr["isCrossRepository"]]


def publish_start(lane, remote, base, branch, issue):
    lane_git(lane, "fetch", remote, base)
    if lane_git(lane, "status", "--porcelain").stdout.strip():
        raise LanePRError("start the PR from a clean lane")
    if lane_git(lane, "rev-list", "--count", "FETCH_HEAD..HEAD").stdout.strip() == "0":
        # GitHub requires a head commit that the base does not already have.
        lane_git(lane, "commit", "--allow-empty", "-m", f"Start {issue}")
    elif lane_git(lane, "diff", "--quiet", "FETCH_HEAD...HEAD", check=False).returncode:
        raise LanePRError("open the PR before committing implementation work")
    head = lane_git(lane, "rev-parse", "HEAD").stdout.strip()
    github_run.push_lane_branch(lane, remote, branch, head)


def open_pr(lane, remote, repo, base, branch, issue, title, expected):
    current = lane_git(lane, "branch", "--show-current").stdout.strip()
    if not current or current == base or current != branch:
        raise LanePRError(f"check out the lane branch {branch!r}, not the base or detached HEAD, in {lane}")
    matches = prs_for_branch(lane, repo, branch)
    if len(matches) > 1 or (matches and (matches[0]["state"] != "OPEN" or matches[0]["baseRefName"] != base)):
        raise LanePRError("use a fresh lane branch; this branch belongs to a closed, retargeted or ambiguous PR")
    existing = matches[0] if matches else None
    if expected and (not existing or existing["url"] != expected):
        raise LanePRError(f"the issue is already bound to {expected}; use its branch, repository and base")
    link = f"Tracks {issue}."
    if existing:
        return reuse_pr(lane, repo, existing, link)
    publish_start(lane, remote, base, branch, issue)
    return github(lane, repo, "pr", "create", "--head", branch, "--base", base, "--title", title, "--body", link)


def reuse_pr(lane, repo, pr, link):
    url = pr["url"]
    if pr["isDraft"]:
        github(lane, repo, "pr", "ready", url)
    if link not in pr["body"].splitlines():
        github(lane, repo, "pr", "edit", url, "--body", f"{pr['body'].rstrip()}\n\n{link}")
    return url


def landing_pr(lane, remote, base, branch, head):
    remote_url = verified_remote_url(lane, remote)
    repo = github_repo(remote_url)
    if not repo:
        if remote_url.startswith(("/", "./", "../", "file://")):
            return None, None
        raise LanePRError(f"cannot verify a landing PR for remote {remote}; expected a GitHub repository")
    if not branch or branch == base:
        raise LanePRError(f"check out the PR branch, not {base} or detached HEAD")
    prs = prs_for_branch(lane, repo, branch)
    pr = next((item for item in prs if item["state"] == "OPEN"), None)
    if len(prs) > 1:
        raise LanePRError(f"multiple PRs in {repo} for {branch} into {base}; refusing to choose one")
    if not pr:
        pr = next((item for item in prs if item["state"] == "MERGED" and item["headRefOid"] == head), None)
    if not pr or pr["isDraft"] or pr["baseRefName"] != base:
        raise LanePRError(f"no regular PR in {repo} for {branch} into {base}; open or reclaim the issue PR")
    return repo, pr


def verified_remote_url(lane, remote):
    url = str(github_run.remote_repo(lane, remote))
    targets = lane_git(lane, "remote", "get-url", "--push", "--all", remote).stdout.splitlines()
    repo = github_repo(url)
    if len(targets) != 1 or (targets[0] != url and (not repo or github_repo(targets[0]) != repo)):
        raise LanePRError(f"{remote} does not have a single push destination matching its fetch repository")
    return url

def require_strict_base(lane, repo, base):
    endpoint = f"repos/{repo}/branches/{quote(base, safe='')}/protection"
    requirement = (f"{repo}:{base} needs required status checks with 'Require branches to be up to date before "
                   "merging' and 'Do not allow bypassing the above settings'; no merge attempted")
    try:
        raw = github_run.gh_call(lane, "api", endpoint).stdout
    except github_run.GithubRunError as error:
        raise LanePRError(f"{requirement}: {error}") from error
    protection = parse_pr_json(raw)
    checks = protection.get("required_status_checks") or {}
    admins = protection.get("enforce_admins") or {}
    if not (checks.get("strict") and (checks.get("checks") or checks.get("contexts")) and admins.get("enabled")):
        raise LanePRError(requirement)


def merge_pr(lane, remote, repo, url, branch, head, base):
    require_strict_base(lane, repo, base)
    number = url.rsplit("/", 1)[-1]
    current = parse_pr_json(github(lane, repo, "pr", "view", number, "--json", PR_FIELDS))
    details = (current["url"], current["baseRefName"], current["headRefName"], current["headRefOid"], current["state"])
    if details != (url, base, branch, head, "OPEN") or current["isDraft"] or current["isCrossRepository"]:
        raise LanePRError(f"{url} changed since checks started; no merge attempted")
    raw = github_run.gh_call(lane, "api", "--method", "PUT", f"repos/{repo}/pulls/{number}/merge",
                             "-f", f"sha={head}", "-f", "merge_method=merge").stdout
    result = parse_pr_json(raw)
    if not result.get("merged"):
        raise LanePRError(f"{url} has not merged: {result.get('message', 'no confirmation from GitHub')}")
    cleanup_branch(lane, remote, url, branch, head)
    return result["sha"]


def cleanup_branch(lane, remote, url, branch, head):
    try:
        delete_remote_branch(lane, remote, branch, head)
    except LanePRError as error:
        print(f"{url} merged; remote branch cleanup failed: {error}", file=sys.stderr)


def delete_remote_branch(lane, remote, branch, head):
    ref = f"refs/heads/{branch}"
    actual = lane_git(lane, "ls-remote", "--heads", remote, ref).stdout.strip()
    if not actual:
        return
    if actual.split()[0] != head:
        raise LanePRError(f"{remote}/{branch} no longer points to the merged head; left it in place")
    # The lease keeps concurrent pushes between ls-remote and deletion safe.
    result = lane_git(lane, "push", f"--force-with-lease={ref}:{head}", remote, f":{ref}", check=False)
    if result.returncode and lane_git(lane, "ls-remote", "--heads", remote, ref).stdout.strip():
        raise LanePRError(result.stderr.strip())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lane")
    parser.add_argument("branch")
    parser.add_argument("issue")
    parser.add_argument("title")
    parser.add_argument("--remote", default="origin")
    parser.add_argument("--base")
    parser.add_argument("--expect", help="PR URL already recorded on the issue")
    args = parser.parse_args()
    try:
        repo = github_repo(verified_remote_url(args.lane, args.remote))
        if not repo:
            raise LanePRError(f"{args.remote} is not a supported GitHub remote")
        base = args.base or github_run.gh_call(args.lane, "repo", "view", repo, "--json", "defaultBranchRef",
                                               "--jq", ".defaultBranchRef.name").stdout.strip()
        print(open_pr(args.lane, args.remote, repo, base, args.branch, args.issue, args.title, args.expect))
    except (LanePRError, github_run.GithubRunError) as error:
        parser.exit(1, f"lane_pr: {error}\n")


if __name__ == "__main__":
    main()
