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
from collapse_queue import DEFAULT_QUEUE_REPO

PR_FIELDS = "url,state,body,isDraft,isCrossRepository,headRefName,baseRefName,headRefOid,mergeCommit"


class LanePRError(RuntimeError):
    """The issue PR could not be opened or landed safely."""



class RemoteLookupError(LanePRError):
    """Git could not resolve the lane's configured remote."""

def lane_git(lane, *args, check=True):
    return script_utils.run_or_raise(["git", *args], LanePRError, cwd=lane, check=check)


def github_repo(remote_url):
    matched = re.fullmatch(r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)"
                           r"([\w.-]+/[\w.-]+?)(?:\.git)?/?", remote_url, re.IGNORECASE)
    if matched:
        return f"github.com/{matched[1]}"
    aliased = re.fullmatch(r"(?:git@|ssh://git@)([\w.-]+)[:/]([\w.-]+/[\w.-]+?)(?:\.git)?/?", remote_url)
    if not aliased or ssh_hostname(aliased[1]) != "github.com":
        return None
    return f"github.com/{aliased[2]}"


def ssh_hostname(alias):
    """The real host an SSH config alias such as github.com-personal points to."""
    result = script_utils.run_or_raise(["ssh", "-G", alias], LanePRError, timeout=10)
    for line in result.stdout.splitlines():
        key, _, value = line.partition(" ")
        if key == "hostname":
            return value.strip().lower()
    return None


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


def check_claim_branch(lane, base, branch):
    current = lane_git(lane, "branch", "--show-current").stdout.strip()
    if not current or current == base or current != branch:
        raise LanePRError(f"check out the lane branch {branch!r}, not the base or detached HEAD, in {lane}")


def open_pr(lane, remote, repo, base, branch, issue, title, expected):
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
        raise LanePRError(f"cannot verify the PR host for {remote}; use a canonical GitHub URL or a local file remote")
    if not branch or branch == base:
        raise LanePRError(f"check out the PR branch, not {base} or detached HEAD")
    prs = prs_for_branch(lane, repo, branch)
    pr = next((item for item in prs if item["state"] == "OPEN"), None)
    if not prs:
        return repo, None
    if len(prs) > 1:
        raise LanePRError(f"multiple PRs in {repo} for {branch} into {base}; refusing to choose one")
    if not pr:
        pr = next((item for item in prs if item["state"] == "MERGED" and item["headRefOid"] == head), None)
    if not pr or pr["isDraft"] or pr["baseRefName"] != base:
        raise LanePRError(f"no regular PR in {repo} for {branch} into {base}; open or reclaim the issue PR")
    return repo, pr


def verified_remote_url(lane, remote):
    result = script_utils.run_or_raise(["git", "remote", "get-url", remote], RemoteLookupError,
                                       cwd=lane, check=True)
    url = str(result.stdout).strip()
    targets = lane_git(lane, "remote", "get-url", "--push", "--all", remote).stdout.splitlines()
    repo = github_repo(url)
    if len(targets) != 1 or (targets[0] != url and (not repo or github_repo(targets[0]) != repo)):
        raise LanePRError(f"{remote} does not have a single push destination matching its fetch repository")
    return url


def cleanup_branch(lane, remote, branch, head):
    try:
        delete_remote_branch(lane, remote, branch, head)
    except LanePRError as error:
        return f"remote branch cleanup failed: {error}"
    return "remote branch removed or already absent"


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


def github_default_branch(lane, repo):
    return github_run.gh_call(lane, "repo", "view", repo, "--json", "defaultBranchRef",
                              "--jq", ".defaultBranchRef.name").stdout.strip()


def active_pr_claim(lane, pr):
    for line in pr["body"].splitlines():
        match = re.fullmatch(r"Tracks ([\w.-]+/[\w.-]+)#(\d+)\.", line)
        if not match:
            continue
        repo, number = match.groups()
        issue = parse_pr_json(github(lane, f"github.com/{repo}", "issue", "view", number,
                                    "--json", "state,labels,comments"))
        labels = {label["name"] for label in issue["labels"]}
        claim_id = active_claim_id(issue, pr["url"])
        if issue["state"] == "OPEN" and "in-progress" in labels and claim_id:
            return f"{repo}#{number}", "hotfix" in labels, claim_id
    return None


def active_claim_id(issue, url):
    for comment in reversed(issue["comments"]):
        body = comment["body"]
        if body.startswith("Unclaimed on `"):
            return None
        if body.startswith("**Claimed ("):
            return comment.get("id") if f"Pull request: {url}" in body.splitlines() else None
    return None


def github_api(lane, *args):
    return parse_pr_json(github_run.gh_call(lane, "api", "--hostname", "github.com", *args).stdout)


def native_landing_rules(lane, repo, base):
    slug = repo.removeprefix("github.com/")
    rules = github_api(lane, f"repos/{slug}/rules/branches/{quote(base, safe='')}")
    kinds = {}
    for rule in rules:
        params = rule.get("parameters") or {}
        if rule["type"] == "pull_request" and "merge" in params.get("allowed_merge_methods", []):
            kinds["pull_request"] = rule["ruleset_id"]
        if rule["type"] == "non_fast_forward":
            kinds["no_force"] = rule["ruleset_id"]
        if (rule["type"] == "required_status_checks" and params.get("strict_required_status_checks_policy")
                and params.get("required_status_checks")):
            kinds["strict_ci"] = rule["ruleset_id"]
    return len(kinds) == 3 and all(
        github_api(lane, f"repos/{slug}/rulesets/{rule_id}").get("bypass_actors") == []
        for rule_id in set(kinds.values())
    )


def landing_policy(lane, repo, base):
    if (repo.casefold() == f"github.com/{DEFAULT_QUEUE_REPO.casefold()}"
            and github_run.gh_call(lane, "repo", "view", repo, "--json", "visibility",
                                   "--jq", ".visibility").stdout.strip() == "PRIVATE"):
        return "indirect"
    if not native_landing_rules(lane, repo, base):
        raise LanePRError(f"{repo}:{base} needs no-bypass rules requiring PRs, strict CI and no force updates")
    return "native"


def merge_tested_pr(lane, repo, url, head, base):
    slug = repo.removeprefix("github.com/")
    number = url.rsplit("/", 1)[-1]
    endpoint = f"repos/{slug}/pulls/{number}"
    try:
        result = github_api(lane, "--method", "PUT", f"{endpoint}/merge",
                            "-f", f"sha={head}", "-f", "merge_method=merge")
    except (github_run.GithubRunError, LanePRError):
        confirmed = read_merged_sha(lane, endpoint, url, head, base)
        if confirmed:
            return confirmed
        raise
    if not result.get("merged") or not result.get("sha"):
        raise LanePRError(f"GitHub did not confirm {url} merged: {result.get('message', 'no merge SHA')}")
    return result["sha"]

def read_merged_sha(lane, endpoint, url, head, base):
    try:
        pr = github_api(lane, endpoint)
    except (github_run.GithubRunError, LanePRError):
        return None
    if (pr.get("merged") is True and pr.get("html_url") == url and not pr.get("draft")
            and pr["head"]["sha"] == head and pr["base"]["ref"] == base):
        return pr.get("merge_commit_sha")
    return None




def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lane")
    parser.add_argument("branch")
    parser.add_argument("issue")
    parser.add_argument("title")
    parser.add_argument("--remote", default="origin")
    parser.add_argument("--base")
    parser.add_argument("--identify", action="store_true", help="show the lane identity without opening a PR")
    parser.add_argument("--expect-lane", help="reserved lane identity already recorded on the issue")
    parser.add_argument("--expect", help="PR URL already recorded on the issue")
    args = parser.parse_args()
    try:
        repo = github_repo(verified_remote_url(args.lane, args.remote))
        if not repo:
            raise LanePRError(f"{args.remote} is not a supported GitHub remote")
        base = args.base or github_default_branch(args.lane, repo)
        check_claim_branch(args.lane, base, args.branch)
        identity = json.dumps([repo, base, args.branch])
        if args.identify:
            print(identity)
            return
        if args.expect_lane and args.expect_lane != identity:
            raise LanePRError(f"issue is already reserved for {args.expect_lane}; use that lane checkout")
        print(open_pr(args.lane, args.remote, repo, base, args.branch, args.issue, args.title, args.expect))
    except (LanePRError, github_run.GithubRunError) as error:
        parser.exit(1, f"lane_pr: {error}\n")


if __name__ == "__main__":
    main()
