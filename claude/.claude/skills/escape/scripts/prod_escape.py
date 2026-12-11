#!/usr/bin/env python3
"""Prod escapes found through a ticket: find the earlier work a bug ticket points at, and rule whose defect it was.

  prod_escape.py candidate <ticket file or -> --kind <kind> [--self <own ticket key>] [--repo <dir>]
      `-` reads the ticket text from stdin. A kind other than `bug` prints nothing. Else prints one `prior work:` line
      per earlier ticket key found in git history, a task dir or a recent review row (the --self key never counts),
      or `no prior work found`. A key matches whole: #5 is not #53, ABC-1 is not ABC-12. Writes nothing.
  prod_escape.py attribute --merge <sha> --test "<cmd>" [--branch <name>] [--key <ticket key>] [--until <sha>]
                           [--repo <dir>]
      Runs <cmd> (exit 0 = defect absent, 125 = cannot say) in temporary detached worktrees and rules one verdict:
      ours, later-change, pre-existing, outside-cause or undetermined. The command runs with PROD_ESCAPE_ORIGIN set to
      the repo, so it can reach a test file that older commits lack. A bisect after the merge runs merge..--until
      (default: the fork point of HEAD from trunk, so a fix branch's own fix is left out; HEAD when HEAD is trunk).
      Exit 125 during the bisect names the commit that cannot be tested.
      A pre-existing verdict needs the test to pass at HEAD in a clean worktree, else the verdict is undetermined.
      Appends one row to PROD_ESCAPE_VERDICTS (default ~/.claude/prod-escape-verdicts.jsonl).
      Only `ours` writes <cwd>/prod-escape-<merge12>.json (stage prod, branch, line_commit, the file) and prints its
      path. The branch is --branch, else read from the merge subject. Never calls log_escape.py.

Review rows of the repo come from REVIEW_FINDINGS_FILE (default ~/.claude/review-findings.jsonl).
"""
import argparse
import contextlib
import datetime
import fnmatch
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from typing import NamedTuple

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parents[3] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR / "lib"))
from branch_ci import BranchReadError, default_branch  # noqa: E402
from iso_time import IsoTimestampError, parse_zoned_iso_timestamp  # noqa: E402
from plan_sections import TICKET_KEY as KEY_PATTERN  # noqa: E402
from script_state_io import append_jsonl  # noqa: E402
from script_utils import git_output, read_jsonl, repo_name, write_json_atomically  # noqa: E402

RESOLVE_TASK_DIR = SCRIPTS_DIR / "tools" / "resolve-task-dir.sh"
TICKET_KEY = re.compile(rf"(?<![A-Za-z0-9])(?:{KEY_PATTERN}|#[0-9]+)(?![A-Za-z0-9])")
PATH_WORD = re.compile(r"[\w./-]+\.\w+|[\w.-]+/[\w./-]+")
REVIEW_WINDOW = datetime.timedelta(days=30)
PATH_HISTORY_LIMIT = 5
CANNOT_SAY = 125
NO_HOOKS = ("-c", "core.hooksPath=/dev/null")
MANIFEST_PATTERNS = (
    "package.json", "*lock*", "requirements*.txt", "pyproject.toml", "go.mod", "go.sum", "Cargo.toml", "Gemfile*",
    "*.toml", "*.yaml", "*.yml", "*.ini", ".env*",
)
FIRST_BAD = re.compile(r"^([0-9a-f]{40}) is the first '?bad'? commit", re.MULTILINE)
SKIPPED_CANDIDATES = re.compile(r"could be any of:\n((?:[0-9a-f]{40}\n)+)")
STDIN_NAME = "-"
COMMIT_MARK = "\x01"
MERGE_SUBJECTS = (
    re.compile(r"^Merge pull request #\d+ from [^/\s]+/(\S+)$"),
    re.compile(r"^Merge branch '([^']+)'"),
)
PROD_STAGE = "prod"

OURS = "ours"
UNDETERMINED = "undetermined"
PRE_EXISTING = "pre-existing"
LATER_CHANGE = "later-change"
OUTSIDE_CAUSE = "outside-cause"


class ProdEscapeError(Exception):
    """A step of the ruling could not run."""


class Evidence(NamedTuple):
    phrases: list
    newest_sha: str | None
    confirmed: bool


@dataclass
class Verdict:
    name: str
    reason: str


def git_text(repo, *args):
    """Output of a git call, or "" when it fails."""
    return git_output(repo, *args) or ""


class ReviewRow(NamedTuple):
    moment: datetime.datetime
    data: dict


def verdicts_path():
    override = os.environ.get("PROD_ESCAPE_VERDICTS")
    if override:
        return pathlib.Path(override)
    return pathlib.Path.home() / ".claude" / "prod-escape-verdicts.jsonl"


def review_findings_path():
    override = os.environ.get("REVIEW_FINDINGS_FILE")
    if override:
        return pathlib.Path(override)
    return pathlib.Path.home() / ".claude" / "review-findings.jsonl"


def row_moment(row):
    try:
        return parse_zoned_iso_timestamp(str(row.get("date", "")))
    except IsoTimestampError:
        return None


def review_rows(repo):
    """Dated review rows of the repo that name a branch, newest first."""
    name = repo_name(repo)
    rows = []
    for data in read_jsonl(review_findings_path()):
        if data.get("repo") != name or not data.get("branch"):
            continue
        moment = row_moment(data)
        if moment is not None:
            rows.append(ReviewRow(moment, data))
    return sorted(rows, key=lambda row: row.moment, reverse=True)


def task_dir_exists(repo, key):
    if key.startswith("#"):
        return False
    found = subprocess.run(["bash", str(RESOLVE_TASK_DIR), key], cwd=repo, capture_output=True, text=True, check=False)
    return found.returncode == 0


def ticket_keys(text):
    return list(dict.fromkeys(TICKET_KEY.findall(text)))


def names_key(text, key):
    return key in ticket_keys(text)


def repo_paths(text, repo):
    words = dict.fromkeys(PATH_WORD.findall(text))
    return [word for word in words if (repo / word).is_file()]


def keys_from_path_history(repo, path):
    log = git_text(repo, "log", f"-n{PATH_HISTORY_LIMIT}", "--format=%s", "--", path)
    keys = []
    for subject in log.splitlines():
        keys.extend(ticket_keys(subject))
    return keys


def trunk_name(repo):
    """The default branch name, or None when there is none or git cannot read it."""
    try:
        return default_branch(repo)
    except BranchReadError as error:
        print(f"prod_escape.py: default branch not read: {error}", file=sys.stderr)
        return None


def trunk_history_ref(repo):
    name = trunk_name(repo)
    if not name:
        return "HEAD"
    return f"origin/{name}"


def commits_naming(repo, key):
    """Shas of the first-parent trunk commits whose message names the key as a whole key, newest first."""
    ref = trunk_history_ref(repo)
    log = git_text(repo, "log", "--first-parent", ref, "-F", f"--grep={key}", f"--format={COMMIT_MARK}%H%n%B")
    shas = []
    for entry in log.split(COMMIT_MARK)[1:]:
        sha, _, message = entry.partition("\n")
        if names_key(message, key):
            shas.append(sha.strip())
    return shas


def recent_review_branches(repo, key):
    cutoff = datetime.datetime.now(datetime.timezone.utc) - REVIEW_WINDOW
    branches = []
    for row in review_rows(repo):
        branch = row.data["branch"]
        if row.moment >= cutoff and names_key(str(branch), key) and branch not in branches:
            branches.append(branch)
    return branches


def evidence_for_key(repo, key):
    """Evidence phrases, the newest trunk commit naming the key, and whether a task dir or review row confirms it."""
    phrases = []
    shas = commits_naming(repo, key)
    if shas:
        phrases.append(f"{len(shas)} commits name it, newest {shas[0][:9]}")
    has_task_dir = task_dir_exists(repo, key)
    if has_task_dir:
        phrases.append("task dir")
    branches = recent_review_branches(repo, key)
    if branches:
        phrases.append(f"review rows on {', '.join(branches)}")
    newest = shas[0] if shas else None
    return Evidence(phrases, newest, has_task_dir or bool(branches))


def key_prefix(key):
    if key.startswith("#"):
        return ""
    return key.partition("-")[0]


def read_ticket(ticket_file):
    if ticket_file == STDIN_NAME:
        return sys.stdin.read()
    return pathlib.Path(ticket_file).read_text(encoding="utf-8")


def candidate(ticket_file, kind, repo, own_key=""):
    if kind.lower() != "bug":
        return []
    text = read_ticket(ticket_file)
    sources = dict.fromkeys(ticket_keys(text), "ticket text")
    sources.pop(own_key, None)
    for path in repo_paths(text, repo):
        for key in keys_from_path_history(repo, path):
            if key != own_key:
                sources.setdefault(key, f"history of {path}")
    lines = []
    for key, source in sources.items():
        evidence = evidence_for_key(repo, key)
        if not evidence.phrases:
            continue
        same_project = key_prefix(key) == key_prefix(own_key)
        if own_key and not same_project and not evidence.confirmed:
            continue
        lines.append(f"prior work: {key} {evidence.newest_sha or '-'} ({source}; {'; '.join(evidence.phrases)})")
    return lines or ["no prior work found"]


@contextlib.contextmanager
def detached_worktree(repo, rev):
    """A temporary detached worktree of rev, always removed."""
    scratch = pathlib.Path(tempfile.mkdtemp(prefix="prod-escape-"))
    folder = scratch / "tree"
    add_cmd = ["git", *NO_HOOKS, "worktree", "add", "--detach", str(folder), rev]
    added = subprocess.run(add_cmd, cwd=repo, capture_output=True, text=True, check=False)
    try:
        if added.returncode != 0:
            raise ProdEscapeError(f"git worktree add {rev} failed")
        yield folder
    finally:
        if added.returncode == 0:
            subprocess.run(["git", "worktree", "remove", "--force", str(folder)], cwd=repo, capture_output=True,
                           check=False)
        shutil.rmtree(scratch, ignore_errors=True)


def test_env(repo):
    return {**os.environ, "PROD_ESCAPE_ORIGIN": str(repo)}


def run_test(folder, repo, test_cmd):
    """Exit status of the test command run in folder, the same way at every revision."""
    finished = subprocess.run(test_cmd, shell=True, cwd=folder, env=test_env(repo), capture_output=True, check=False)
    return finished.returncode


def test_status_at(repo, rev, test_cmd):
    """Exit status of the test command run in a temporary worktree of rev."""
    with detached_worktree(repo, rev) as folder:
        return run_test(folder, repo, test_cmd)


def default_until_rev(repo):
    """The fork point of HEAD from trunk, which leaves out a fix branch's own commits; HEAD when no trunk is found."""
    head = git_text(repo, "rev-parse", "HEAD")
    name = trunk_name(repo)
    if not name:
        return head
    base = git_text(repo, "merge-base", "HEAD", f"origin/{name}")
    return base or head


def all_manifest_files(files):
    names = [pathlib.PurePosixPath(f).name for f in files]
    return bool(names) and all(any(fnmatch.fnmatch(n, p) for p in MANIFEST_PATTERNS) for n in names)


def first_bad_commit(repo, merge, until, test_cmd):
    """(sha, why not): the first bad commit on the first-parent range merge..until, or why none is named."""
    until_name = until[:9]
    with detached_worktree(repo, until) as folder:
        bad_status = run_test(folder, repo, test_cmd)
        if bad_status == CANNOT_SAY:
            return None, f"the test cannot run at {until_name} (exit 125)"
        if bad_status == 0:
            return None, f"the test passes at {until_name}"
        started = subprocess.run(["git", *NO_HOOKS, "bisect", "start", "--first-parent", until, merge], cwd=folder,
                                 capture_output=True, text=True, check=False)
        try:
            run_cmd = ["git", *NO_HOOKS, "bisect", "run", "sh", "-c", test_cmd]
            ran = subprocess.run(run_cmd, cwd=folder, env=test_env(repo), capture_output=True, text=True, check=False)
        finally:
            subprocess.run(["git", *NO_HOOKS, "bisect", "reset"], cwd=folder, capture_output=True, check=False)
    output = started.stdout + ran.stdout
    found = FIRST_BAD.search(output)
    if found:
        return found.group(1), ""
    skipped = SKIPPED_CANDIDATES.search(output)
    if skipped:
        names = ", ".join(sha[:9] for sha in skipped.group(1).split())
        return None, f"the test cannot run (exit 125) at a commit that hides the first bad one, one of {names}"
    return None, "bisect named no first bad commit"


def later_break_verdict(repo, merge, until, test_cmd):
    bad, why_not = first_bad_commit(repo, merge, until, test_cmd)
    if bad is None:
        return Verdict(UNDETERMINED, f"the test passes at {merge[:9]} but {why_not}")
    files = git_text(repo, "diff", "--name-only", f"{bad}^", bad).splitlines()
    if all_manifest_files(files):
        return Verdict(OUTSIDE_CAUSE, f"{bad[:9]} changed only dependency or config files: {', '.join(files)}")
    return Verdict(LATER_CHANGE, f"{bad[:9]} broke the test after the merge")


def branch_commits(repo, merge):
    """Commits the merge brought in: merge^1..merge^2, or the commit itself for a squash."""
    parents = git_text(repo, "rev-list", "--parents", "-n1", merge).split()[1:]
    if len(parents) < 2:
        return [git_text(repo, "rev-parse", merge)]
    return git_text(repo, "rev-list", f"{parents[0]}..{parents[1]}").splitlines()


def has_build_evidence(repo, branch, key, commits):
    rows = review_rows(repo)
    if branch and any(row.data["branch"] == branch for row in rows):
        return True
    if any(row.data.get("head") in commits for row in rows):
        return True
    return bool(key) and task_dir_exists(repo, key)


def last_reviewed_head(repo, commits):
    """Rev of the tree the newest review row of a branch commit saw: its snapshot when the tree was dirty, else its
    head. None when there is no such row or a dirty row kept no snapshot."""
    for row in review_rows(repo):
        data = row.data
        if data.get("head") not in commits:
            continue
        if str(data.get("dirty")) == "1":
            return data.get("snapshot") or None
        return data["head"]
    return None


def verdict_after_merge_fails(repo, merge, test_cmd, commits):
    parent = git_text(repo, "rev-parse", f"{merge}^1")
    if not parent:
        return Verdict(UNDETERMINED, f"{merge[:9]} has no first parent to test")
    parent_status = test_status_at(repo, parent, test_cmd)
    if parent_status == CANNOT_SAY:
        return Verdict(UNDETERMINED, f"the test cannot run at {parent[:9]} (exit 125)")
    if parent_status != 0:
        fixed_head = git_text(repo, "rev-parse", "HEAD")
        if test_status_at(repo, fixed_head, test_cmd) != 0:
            return Verdict(UNDETERMINED,
                           f"the test does not pass at the fixed HEAD {fixed_head[:9]} in a clean worktree")
        return Verdict(PRE_EXISTING, f"the test already fails at {parent[:9]}, before the merge")
    head = last_reviewed_head(repo, commits)
    if head is None:
        return Verdict(OURS, "the test fails at the merge and passed before it; no reviewed head to compare")
    head_status = test_status_at(repo, head, test_cmd)
    if head_status == CANNOT_SAY:
        return Verdict(UNDETERMINED, f"the test cannot run at {head[:9]} (exit 125)")
    if head_status == 0:
        return Verdict(UNDETERMINED, f"the test passes at the last reviewed head {head[:9]}: edited after review")
    return Verdict(OURS, f"the test fails at the last reviewed head {head[:9]} and at the merge")


def rule(repo, merge, until, test_cmd, branch, key):
    commits = branch_commits(repo, merge)
    if not has_build_evidence(repo, branch, key, commits):
        return Verdict(UNDETERMINED, "no review row names the branch or a head in it, and no task dir for the key")
    merge_status = test_status_at(repo, merge, test_cmd)
    if merge_status == CANNOT_SAY:
        return Verdict(UNDETERMINED, f"the test cannot run at {merge[:9]} (exit 125)")
    if merge_status == 0:
        return later_break_verdict(repo, merge, until, test_cmd)
    return verdict_after_merge_fails(repo, merge, test_cmd, commits)


def escape_file(repo, merge, test_cmd):
    changed = git_text(repo, "diff", "--name-only", f"{merge}^1", merge).splitlines()
    touched = [name for name in changed if name in test_cmd]
    if touched:
        return touched[0]
    return changed[0] if changed else "unknown"


def merge_branch_name(repo, merge, named):
    """The branch --branch names, else the one the merge subject names, else ""."""
    if named:
        return named

    subject = git_text(repo, "log", "-1", "--format=%s", merge).strip()
    for pattern in MERGE_SUBJECTS:
        match = pattern.match(subject)
        if match:
            return match.group(1)
    return ""


def write_escape_findings(repo, merge, test_cmd, named_branch):
    """Writes the prod escape findings JSON in the current folder and returns its path."""
    payload = {"stage": PROD_STAGE, "line_commit": merge,
               "findings": [{"file": escape_file(repo, merge, test_cmd), "user_reported": True}]}
    branch = merge_branch_name(repo, merge, named_branch)
    if branch:
        payload["branch"] = branch

    target = pathlib.Path.cwd() / f"prod-escape-{merge[:12]}.json"
    write_json_atomically(target, payload)
    return target


def append_verdict(repo, branch, merge, verdict):
    row = {"date": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "repo": str(repo),
           "branch": branch or "", "merge": merge, "verdict": verdict.name, "reason": verdict.reason}
    append_jsonl(verdicts_path(), row)


def attribute(args, repo):
    merge = git_text(repo, "rev-parse", "--verify", f"{args.merge}^{{commit}}")
    if not merge:
        sys.exit(f"prod_escape.py: {args.merge} is not a commit in {repo}")
    until = default_until_rev(repo)
    if args.until:
        until = git_text(repo, "rev-parse", "--verify", f"{args.until}^{{commit}}")
        if not until:
            sys.exit(f"prod_escape.py: {args.until} is not a commit in {repo}")
    try:
        verdict = rule(repo, merge, until, args.test, args.branch, args.key)
    except ProdEscapeError as error:
        verdict = Verdict(UNDETERMINED, str(error))
    append_verdict(repo, args.branch, merge, verdict)
    print(f"verdict: {verdict.name} — {verdict.reason}")
    if verdict.name == OURS:
        findings_path = write_escape_findings(repo, merge, args.test, args.branch)
        print(f"escape findings: {findings_path}")


def read_command_line(argv):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo", default=".")
    verbs = parser.add_subparsers(dest="verb", required=True)
    found = verbs.add_parser("candidate", help="list earlier work a bug ticket points at")
    found.add_argument("ticket_file")
    found.add_argument("--kind", required=True)
    found.add_argument("--self", dest="own_key", default="")
    ruled = verbs.add_parser("attribute", help="rule whose defect a prod bug is")
    ruled.add_argument("--merge", required=True)
    ruled.add_argument("--test", required=True)
    ruled.add_argument("--branch", default="")
    ruled.add_argument("--key", default="")
    ruled.add_argument("--until", default="")
    for sub in (found, ruled):
        sub.add_argument("--repo", default=argparse.SUPPRESS)
    return parser.parse_args(argv)


def main(argv):
    args = read_command_line(argv)
    repo = pathlib.Path(args.repo).resolve()
    if args.verb == "candidate":
        for line in candidate(args.ticket_file, args.kind, repo, args.own_key):
            print(line)
        return 0
    attribute(args, repo)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
