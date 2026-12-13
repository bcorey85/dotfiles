#!/usr/bin/env python3
"""The /review findings= commands that run around the review loop.

  seed    --findings FILE [--repo PATH] [--pr-comments FILE]
                               stamp the escape findings JSON (seeded_at, line_commit, each item's stage and, for a PR
                               comment or review, its own commit), and capture prior review credit before the loop;
                               rewrite FILE once, or write nothing on bad input
  escape  --state FILE [--lane LANE]
                               log the seeded findings through log_escape.py; exits with the writer's code
  reply   --state FILE --aikido "<path>:<line>=<comment id>"... [--pr N]
                               reply to each Aikido PR comment on the finished loop's outcome, once

escape and reply read the `loop-end-<stamp>.json` file /review writes:

  {"repo": "<absolute root>", "reason": "<loop end reason>", "blocker": "<text>" | null,
   "findings": [{"file": "<repo path>", "line": <n>, "title": "<title>",
                 "status": "fixed|skipped|rejected|open|advisory", "reason": "<skip or reject reason>"}]}

escape reads the seeded findings from `seeded-findings-<stamp>.json` beside the `loop-end-<stamp>.json` state (a state
not named `loop-end-*` pairs with `<state stem>-seeded-findings.json`).
"""

import argparse
import contextlib
import datetime
import io
import json
import os
import pathlib
import sys

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent / folder) for folder in (".", "../lib", "../telemetry")]
import branch_identity
import credited_review
import escape_findings
import iso_time
import log_escape
import script_utils
import worktree_snapshot

DEFAULT_ESCAPE_LANE = "code"
NO_BLOCKER = "none"
FIXED = "fixed"
SKIPPED = "skipped"
REJECTED = "rejected"
STATUSES = (FIXED, SKIPPED, REJECTED, "open", "advisory")
FINDING_KEYS = ("file", "line", "title", "status")
EXIT_BAD_INPUT = 2
SEED_REF_PREFIX = "refs/review-snapshots/seed-"
STAGE_CC = "cc"
STAGE_PR_BOT = "pr-bot"
STAGE_PR_HUMAN = "pr-human"
BOT_USER_TYPE = "Bot"
LOOP_END_PREFIX = "loop-end-"
SEEDED_PREFIX = "seeded-findings-"
SEEDED_STEM_SUFFIX = "-seeded-findings.json"


class LoopEndError(Exception):
    """The loop-end file is missing, unreadable or not in the documented shape."""


class SeedError(Exception):
    """The PR comments file does not hold what a finding names."""


def load_loop_end(path):
    """The loop-end file's object; raises LoopEndError naming the file and the first field out of shape."""
    try:
        with open(path, encoding="utf-8") as handle:
            loop_end = json.load(handle)
    except (OSError, ValueError) as error:
        raise LoopEndError(f"{path}: {error}") from error
    if not isinstance(loop_end, dict) or not isinstance(loop_end.get("repo"), str) or not loop_end.get("reason"):
        raise LoopEndError(f"{path}: expected an object with \"repo\" and \"reason\"")
    blocker = loop_end.get("blocker")
    if isinstance(blocker, str) and blocker.strip().lower() == NO_BLOCKER:
        loop_end["blocker"] = None
    findings = loop_end.get("findings")
    if not isinstance(findings, list):
        raise LoopEndError(f"{path}: \"findings\" must be a list")
    for index, item in enumerate(findings):
        missing = [key for key in FINDING_KEYS if not isinstance(item, dict) or key not in item]
        if missing:
            raise LoopEndError(f"{path}: findings[{index}] lacks {', '.join(missing)}")
        if item["status"] not in STATUSES:
            allowed = ", ".join(STATUSES)
            raise LoopEndError(f"{path}: findings[{index}] status {item['status']!r} is not one of {allowed}")
        if not isinstance(item["file"], str):
            raise LoopEndError(f"{path}: findings[{index}] file must be a string")
        if not isinstance(item["line"], int):
            raise LoopEndError(f"{path}: findings[{index}] line must be a number")
    return loop_end


def aikido_target(spec):
    """{path, line, comment_id} of one --aikido value `<path>:<line>=<numeric comment id>`."""
    target, separator, comment_id = spec.rpartition("=")
    path, _, line = target.rpartition(":")
    comment_id = comment_id.strip()
    if not separator or not path or not line.strip().isdigit() or not comment_id.isdigit():
        raise argparse.ArgumentTypeError(f"--aikido {spec!r} is not <path>:<line>=<numeric comment id>")
    return {"path": script_utils.normalize_path(path), "line": int(line), "comment_id": comment_id}


def read_pr_comments(path):
    """The fetch-pr-comments object at `path`, or an empty one when no file is named."""
    if not path:
        return {"inline": [], "reviews": []}

    try:
        with open(path, encoding="utf-8") as handle:
            comments = json.load(handle)
    except (OSError, ValueError) as error:
        raise SeedError(f"{path}: {error}") from error

    if not isinstance(comments, dict):
        raise SeedError(f"{path}: expected the fetch-pr-comments object")
    return comments


def entries_by_id(comments, key):
    """{id as text: entry} of the `key` list of the PR comments object."""
    entries = comments.get(key) or []
    return {str(entry["id"]): entry for entry in entries if isinstance(entry, dict) and "id" in entry}


def pr_entry(index, raw, inline, reviews):
    """The inline comment or review entry the item names, None for an item that names neither."""
    if "comment_id" in raw:
        field, table = "comment_id", inline
    elif "review_id" in raw:
        field, table = "review_id", reviews
    else:
        return None

    entry = table.get(str(raw[field]))
    if entry is None:
        raise SeedError(f"findings[{index}].{field} {raw[field]!r} is not in the PR comments file")
    return entry


def pr_stage(entry):
    if entry.get("user_type") == BOT_USER_TYPE:
        return STAGE_PR_BOT
    return STAGE_PR_HUMAN


def stamp_item(index, raw, inline, reviews):
    """Sets the item's stage, and its line_commit when it names a PR comment or review. An item that names neither
    keeps the stage it was given, such as `pr-human` for a defect a person found reading the PR, else gets `cc`."""
    entry = pr_entry(index, raw, inline, reviews)
    if entry is None:
        raw.pop("line_commit", None)
        raw["stage"] = raw.get("stage") or STAGE_CC
        return

    commit = entry.get("commit_id")
    if not commit:
        raise SeedError(f"findings[{index}]: its PR entry has no commit_id")

    raw["stage"] = pr_stage(entry)
    raw["line_commit"] = commit


def seed_payload(args):
    payload = escape_findings.read_payload(args.findings)
    escape_findings.check_top_level(payload)
    comments = read_pr_comments(args.pr_comments)
    inline = entries_by_id(comments, "inline")
    reviews = entries_by_id(comments, "reviews")
    for index, raw in enumerate(payload["findings"]):
        escape_findings.parse_item(index, raw)
        stamp_item(index, raw, inline, reviews)
    return payload


def stamp_snapshot(payload, root, now):
    ref = SEED_REF_PREFIX + now.strftime("%Y%m%dT%H%M%S%fZ")
    payload.pop("line_commit_failure", None)
    payload.pop("line_commit", None)
    try:
        payload["line_commit"] = worktree_snapshot.save_snapshot(root, ref)
    except (worktree_snapshot.WorkTreeTreeError, script_utils.GitCallError, OSError) as error:
        payload["line_commit_failure"] = str(error)
        print(f"fix_loop_end seed: line_commit: {error}", file=sys.stderr)


def stamp_credit(payload, root, edge):
    for raw in payload["findings"]:
        raw.pop("seed_credit", None)
    reported = [raw for raw in payload["findings"] if raw["user_reported"]]
    if not reported or not script_utils.telemetry_switch_on():
        return
    try:
        branch = payload.get("branch") or branch_identity.branch_of(root)
    except branch_identity.BranchUnresolvedError as error:
        for raw in reported:
            raw["seed_credit"] = {"failed": ["credit"], "problem": str(error)}
        return
    rows = credited_review.ReviewRows(root)
    lookup = credited_review.CreditLookup(root, rows)
    for raw in reported:
        line_commit = raw.get("line_commit") or payload.get("line_commit")
        credit = lookup.lookup(branch, edge, line_commit)
        raw["seed_credit"] = {**credit, "repo": rows.repo_name, "branch": branch}


def command_seed(args):
    """Stamps the findings file in place after validating the input."""
    try:
        payload = seed_payload(args)
    except (escape_findings.EscapeFindingsError, SeedError) as error:
        print(f"fix_loop_end seed: {args.findings}: {error}", file=sys.stderr)
        return EXIT_BAD_INPUT

    repo = pathlib.Path(args.repo) if args.repo else pathlib.Path.cwd()
    root = script_utils.repo_root(repo)
    if root is None:
        print(f"fix_loop_end seed: {repo}: not inside a git work tree", file=sys.stderr)
        return EXIT_BAD_INPUT

    now = datetime.datetime.now(datetime.timezone.utc)
    payload["seeded_at"] = now.isoformat(timespec="milliseconds")
    stamp_snapshot(payload, root, now)
    stamp_credit(payload, root, iso_time.parse_zoned_iso_timestamp(payload["seeded_at"]))
    script_utils.write_json_atomically(args.findings, payload)
    report = {"seeded": len(payload["findings"]), "line_commit": payload.get("line_commit")}
    if "line_commit_failure" in payload:
        report["failed"] = ["line_commit"]
    print(json.dumps(report))
    return 0


def seeded_findings_path(state_path):
    """The seeded findings file that sits beside a loop-end state file."""
    state = pathlib.Path(state_path)
    if state.name.startswith(LOOP_END_PREFIX):
        return state.with_name(SEEDED_PREFIX + state.name[len(LOOP_END_PREFIX):])

    return state.with_name(state.stem + SEEDED_STEM_SUFFIX)


def writer_summary(text):
    """The writer's JSON summary, or its plain text when it printed none."""
    try:
        return json.loads(text)
    except ValueError:
        return text


def command_escape(args):
    """Runs the escape writer on the seeded file and returns its exit code, 4 included."""
    seeded = seeded_findings_path(args.state)
    if not seeded.is_file():
        print(f"fix_loop_end escape: no seeded findings file at {seeded}", file=sys.stderr)
        return EXIT_BAD_INPUT

    writer_output = io.StringIO()
    writer_argv = ["--findings", str(seeded), "--loop-end", args.state, "--lane", args.lane]
    with contextlib.redirect_stdout(writer_output):
        code = log_escape.main(writer_argv)

    report = {"exit": code, "writer": writer_summary(writer_output.getvalue().strip())}
    if code == log_escape.EXIT_FAILED:
        note = "A source or append failed; report the reason and continue."
        report["notes"] = [note]
    print(json.dumps(report, indent=2))
    return code


def aikido_reply(state, target):
    """The reply text for one Aikido comment: fixed, ignored with the skip or ruling reason, or not fixed."""
    loop_end = state["reason"]
    for item in state["findings"]:
        if (script_utils.normalize_path(item["file"]), item["line"]) != (target["path"], target["line"]):
            continue
        if item["status"] == FIXED:
            return f"Fixed — {script_utils.one_line(item['title'], 160)}"
        if item["status"] in (REJECTED, SKIPPED):
            reason = item.get("reason") or f"{item['status']} in review"
            return f"@AikidoSec ignore: {script_utils.one_line(reason, 200)}"
        return f"Not fixed in this pass: {loop_end} — {script_utils.one_line(item['title'], 160)}"
    return f"Not fixed in this pass: {loop_end} — no matching finding"


def pr_number_arg(value):
    if not value.isdigit():
        raise argparse.ArgumentTypeError(f"--pr {value!r} is not a PR number")
    return value


def pr_slug_and_number(gh, repo, pr_number):
    """(repo slug, PR number, failure text or ""). With no --pr, gh asks the current branch for its PR."""
    code, slug = script_utils.run_command(
        [gh, "repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner"], cwd=repo
    )
    if code != 0:
        return "", "", f"gh could not name the repo: {script_utils.one_line(slug, 160)}"
    if pr_number:
        return slug, pr_number, ""
    code, number = script_utils.run_command([gh, "pr", "view", "--json", "number", "--jq", ".number"], cwd=repo)
    if code != 0:
        return "", "", f"gh could not name the PR: {script_utils.one_line(number, 160)}"
    return slug, number, ""


def run_reply(args):
    try:
        state = load_loop_end(args.state)
    except LoopEndError as error:
        print(f"fix_loop_end: {error}", file=sys.stderr)
        return EXIT_BAD_INPUT
    payload = command_reply(state, args)
    script_utils.write_json_atomically(args.state, state)
    print(json.dumps(payload, indent=2))
    return 0


def command_reply(state, args):
    """The replies and failures."""
    posted = state.setdefault("aikido_posted", {})
    replies = [f"{posted[t['comment_id']]} (already posted)" for t in args.aikido if t["comment_id"] in posted]
    pending = [target for target in args.aikido if target["comment_id"] not in posted]
    failures = []
    if pending:
        gh = os.environ.get("REVIEW_CORE_GH", "gh")
        slug, pr_number, failure = pr_slug_and_number(gh, state["repo"], args.pr)
        if failure:
            pending = []
            failures.append(f"Aikido replies NOT posted: {failure}. Report it and continue.")
        for target in pending:
            reply = aikido_reply(state, target)
            where = f"{target['path']}:{target['line']}"
            endpoint = f"repos/{slug}/pulls/{pr_number}/comments/{target['comment_id']}/replies"
            code, output = script_utils.run_command(
                [gh, "api", "--method", "POST", endpoint, "-f", f"body={reply}"], cwd=state["repo"]
            )
            if code != 0:
                failures.append(f"{where} reply FAILED: {script_utils.one_line(output, 160)}")
                continue
            posted[target["comment_id"]] = f"{where}: {reply}"
            replies.append(posted[target["comment_id"]])
    return {"replies": replies, "failures": failures}


def main(argv=None):
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)

    p_escape = sub.add_parser("escape", help="/review findings=: log the seeded findings the user reported")
    p_escape.add_argument("--state", required=True)
    p_escape.add_argument("--lane", default=DEFAULT_ESCAPE_LANE)
    p_escape.set_defaults(func=command_escape)

    p_seed = sub.add_parser("seed", help="/review findings=: stamp the escape findings file")
    p_seed.add_argument("--findings", required=True)
    p_seed.add_argument("--repo", help="the reviewed checkout; defaults to the current checkout")
    p_seed.add_argument("--pr-comments", default=None, help="the fetch-pr-comments output the items' ids refer to")
    p_seed.set_defaults(func=command_seed)

    p_reply = sub.add_parser("reply", help="/review findings=: reply to each Aikido PR comment on the loop's outcome")
    p_reply.add_argument("--state", required=True)
    p_reply.add_argument("--aikido", action="append", required=True, type=aikido_target)
    p_reply.add_argument("--pr", default=None, type=pr_number_arg, help="the comments' PR; default: the branch's")
    p_reply.set_defaults(func=run_reply)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
