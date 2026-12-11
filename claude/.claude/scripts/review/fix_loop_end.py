#!/usr/bin/env python3
"""The /review findings= commands that run after the review loop ends.

They read the `loop-end-<stamp>.json` file /review writes:

  {"repo": "<absolute root>", "reason": "<loop end reason>", "blocker": "<text>" | null,
   "findings": [{"file": "<repo path>", "line": <n>, "title": "<title>",
                 "status": "fixed|skipped|rejected|open|advisory", "reason": "<skip or reject reason>"}]}

  escape  --state FILE --escape "file=<p>|class=<c>|level=<l>[|rule_id=<r>]|gate_missed=<g>|guard=<r>|desc=<text>"...
          [--lane LANE]        log an escape row per fixed file, once
  reply   --state FILE --aikido "<path>:<line>=<comment id>"... [--pr N]
                               reply to each Aikido PR comment on the finished loop's outcome, once
"""

import argparse
import json
import os
import pathlib
import sys

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent / folder) for folder in (".", "../lib")]
import script_utils
from review_row_vocab import LEVEL_KEY, RULE_ID_KEY, field_problem

ESCAPE_KEYS = ("file", "class", "gate_missed", "guard", "desc")
GRADE_KEYS = (LEVEL_KEY, RULE_ID_KEY)
LEGACY_SEVERITY_KEY = "severity"
LOG_ESCAPE = pathlib.Path(__file__).resolve().parents[1] / "telemetry" / "log-escape"
DEFAULT_ESCAPE_LANE = "code"
NO_BLOCKER = "none"
FIXED = "fixed"
SKIPPED = "skipped"
REJECTED = "rejected"
STATUSES = (FIXED, SKIPPED, REJECTED, "open", "advisory")
FINDING_KEYS = ("file", "line", "title", "status")


class LoopEndError(Exception):
    """The loop-end.json file is missing, unreadable or not in the documented shape."""


def load_loop_end(path):
    """The loop-end.json object; raises LoopEndError naming the file and the first field out of shape."""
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
        if not isinstance(item["line"], int):
            raise LoopEndError(f"{path}: findings[{index}] line must be a number")
    return loop_end


def escape_spec(spec):
    """The fields of one --escape value: |-separated key=value parts, every ESCAPE_KEYS key given, plus `lane`."""
    fields = {}
    for part in spec.split("|"):
        name, separator, value = part.partition("=")
        if not separator:
            raise argparse.ArgumentTypeError(f"--escape part {part!r} is not key=value (separate parts with |)")
        fields[name.strip()] = value.strip()
    missing = [name for name in ESCAPE_KEYS if not fields.get(name)]
    if not fields.get("level") and not fields.get(LEGACY_SEVERITY_KEY):
        missing.append("level")
    if missing:
        raise argparse.ArgumentTypeError(f"--escape {spec!r} lacks {', '.join(missing)}")
    extra = sorted(set(fields) - {*ESCAPE_KEYS, *GRADE_KEYS, LEGACY_SEVERITY_KEY, "lane"})
    if extra:
        raise argparse.ArgumentTypeError(f"--escape has unknown keys: {', '.join(extra)}")
    for key in GRADE_KEYS:
        if not fields.get(key):
            continue
        problem = field_problem(key, fields[key])
        if problem:
            raise argparse.ArgumentTypeError(f"--escape {spec!r}: {problem}")
    return fields


def aikido_target(spec):
    """{path, line, comment_id} of one --aikido value `<path>:<line>=<numeric comment id>`."""
    target, separator, comment_id = spec.rpartition("=")
    path, _, line = target.rpartition(":")
    comment_id = comment_id.strip()
    if not separator or not path or not line.strip().isdigit() or not comment_id.isdigit():
        raise argparse.ArgumentTypeError(f"--aikido {spec!r} is not <path>:<line>=<numeric comment id>")
    return {"path": script_utils.normalize_path(path), "line": int(line), "comment_id": comment_id}


def log_escape(state, fields, lane):
    """One note on the escape row for a fixed file: logged, already logged, not fixed, or the log failure."""
    named_file = script_utils.normalize_path(fields["file"])
    fixed = {script_utils.normalize_path(item["file"]) for item in state["findings"] if item["status"] == FIXED}
    if named_file not in fixed:
        return f"escape for {named_file} not logged: no fixed finding names that file (not applied)."
    logged = state.setdefault("escapes_logged", [])
    if named_file in logged:
        return f"escape for {named_file} already logged: skipped."
    repo = state["repo"]
    command = [
        "bash", str(LOG_ESCAPE), f"repo={script_utils.repo_name(repo)}", "stage_found=walkthrough",
        f"gate_missed={fields['gate_missed']}", f"class={fields['class']}",
        f"lane={fields.get('lane') or lane}", f"guard={fields['guard']}", "miss_reason=unknown",
        f"desc={script_utils.one_line(fields['desc'])}", f"file={named_file}",
    ]
    for key in (*GRADE_KEYS, LEGACY_SEVERITY_KEY):
        if fields.get(key):
            command.append(f"{key}={fields[key]}")
    code, output = script_utils.run_command(command, cwd=repo)
    if code != 0:
        return f"escape log FAILED for {named_file}: {output}. Mention it and continue."
    logged.append(named_file)
    return f"escape logged for {named_file} (guard={fields['guard']})"


def command_escape(state, args):
    if state.get("blocker"):
        return {"notes": ["escape rows skipped: the loop stopped on a blocker, so no fix was applied."]}
    return {"notes": [log_escape(state, fields, args.lane) for fields in args.escape]}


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

    p_escape = sub.add_parser("escape", help="/review findings=: log an escape row per fixed file the user reported")
    p_escape.add_argument("--state", required=True)
    p_escape.add_argument("--escape", action="append", required=True, type=escape_spec)
    p_escape.add_argument("--lane", default=DEFAULT_ESCAPE_LANE)
    p_escape.set_defaults(func=command_escape)

    p_reply = sub.add_parser("reply", help="/review findings=: reply to each Aikido PR comment on the loop's outcome")
    p_reply.add_argument("--state", required=True)
    p_reply.add_argument("--aikido", action="append", required=True, type=aikido_target)
    p_reply.add_argument("--pr", default=None, type=pr_number_arg, help="the comments' PR; default: the branch's")
    p_reply.set_defaults(func=command_reply)

    args = parser.parse_args(argv)
    try:
        state = load_loop_end(args.state)
    except LoopEndError as error:
        print(f"fix_loop_end: {error}", file=sys.stderr)
        return 2
    payload = args.func(state, args)
    script_utils.write_json_atomically(args.state, state)
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
