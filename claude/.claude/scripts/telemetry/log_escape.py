#!/usr/bin/env python3
"""log_escape.py: write one escape pair per defect the user reported, tied to the review credit it got past.

usage: log_escape.py --findings <file> [--loop-end <file>] [--lane L] [--check]
       log_escape.py --retract --file F --line N --reason R [--branch B]

--findings reads the escape findings JSON through lib/escape_findings.py. Each `user_reported` item that no live
escape row already holds (same repo, branch, file and line) becomes:
  - a review_escape row and an escape_text row (the same row plus `desc`), when a review credit qualifies; or
  - a review-findings finding row of its stage gate, through log-review-finding, when none does. Its `actioned` is
    `fixed` when the --loop-end file lists that file and line as fixed, else `none`.
A fact the writer could not get is named in the row's `failed`. A prod finding without a branch in the JSON is
written without a branch or credit, never attributed to the current checkout.

--check validates the file and writes nothing, whatever the telemetry switch says. --retract appends a withdrawn
marker to both escape files for the live row of that file and line.

Prints {"logged", "already", "pre_credit", "failed"}. `logged` counts primary escape rows written, even when the
text append fails. Exit 0; 2 for a bad file, with nothing written; 4 when a row carries `failed` or an append
failed. With telemetry off it prints `not logged` and exits 0.
"""

import argparse
import dataclasses
import datetime
import json
import pathlib
import subprocess
import sys

TELEMETRY_DIR = pathlib.Path(__file__).resolve().parent
SCRIPTS_DIR = TELEMETRY_DIR.parent
sys.path[:0] = [str(TELEMETRY_DIR), str(SCRIPTS_DIR / "lib"), str(SCRIPTS_DIR / "review")]
import branch_identity
import credited_review
import escape_findings
import fix_loop_end
import iso_time
import miss_reason
import script_utils
import worktree_snapshot

APPEND_ROW = TELEMETRY_DIR / "append-jsonl-row"
LOG_FINDING = SCRIPTS_DIR.parent / "skills" / "review" / "log-review-finding"
ROW_ESCAPE = "review_escape"
ROW_TEXT = "escape_text"
SNAPSHOT_REF_PREFIX = "refs/review-snapshots/seed-"
EXIT_BAD_INPUT = 2
EXIT_FAILED = 4
DEFAULT_LANE = "code"
DEFAULT_STAGE = "cc"
PROD_STAGE = "prod"
MARKER_DROPPED_KEYS = ("date", "schema_version", "repo", "session", "withdrawn", "reason", "retract_of")
TELEMETRY_OFF_TEXT = "not logged: toolkit telemetry is off"


@dataclasses.dataclass
class Summary:
    logged: int = 0
    already: int = 0
    pre_credit: int = 0
    failed: list = dataclasses.field(default_factory=list)

    def as_json(self):
        return {"logged": self.logged, "already": self.already, "pre_credit": self.pre_credit,
                "failed": self.failed}


@dataclasses.dataclass
class ItemContext:
    """Everything one item's rows are built from."""
    item: dict
    stage: str
    branch: str | None
    head: str | None
    line_commit: str | None
    credit: dict
    miss_reason: str | None
    failed: list


def local_rows(root, row_type):
    """The rows in the local file of `row_type`, oldest first."""
    done = subprocess.run(["bash", str(APPEND_ROW), "--local-path", row_type], cwd=root, capture_output=True,
                          text=True)
    if done.returncode != 0:
        return []

    return script_utils.read_jsonl(done.stdout.strip())


def target_key(row):
    return (row.get("branch"), row.get("file"), row.get("line"))


def live_rows(root, row_type):
    """The rows of `row_type` that no withdrawn marker retracts, markers left out."""
    rows = local_rows(root, row_type)
    retracted = {(row.get("retract_of"), *target_key(row)) for row in rows if row.get("withdrawn") == 1}
    return [row for row in rows
            if row.get("withdrawn") != 1 and (row.get("date"), *target_key(row)) not in retracted]


def append_row(root, row_type, row):
    """Appends `row` strictly. Returns the append-jsonl-row stderr when it failed, else None."""
    done = subprocess.run(["bash", str(APPEND_ROW), "--strict", row_type], input=json.dumps(row), cwd=root,
                          capture_output=True, text=True)
    if done.stderr:
        sys.stderr.write(done.stderr)
    if done.returncode == 0:
        return None

    return done.stderr.strip() or f"append-jsonl-row exited {done.returncode}"


def unique(names):
    return list(dict.fromkeys(names))


def credit_edge(root, findings, stage, line_commit, failed):
    """The time a credit must precede: the seed time, else the merge time of a prod escape, else now."""
    if findings.seeded_at:
        return iso_time.parse_zoned_iso_timestamp(findings.seeded_at)

    if stage == PROD_STAGE and line_commit:
        committed = script_utils.git_output(root, "show", "-s", "--format=%cI", line_commit)
        try:
            return iso_time.parse_zoned_iso_timestamp(committed or "")
        except iso_time.IsoTimestampError:
            failed.append("line_commit")

    return datetime.datetime.now(datetime.timezone.utc)


class EscapeWriter:
    def __init__(self, root, lane, findings, fixed_lines):
        self.root = root
        self.lane = lane
        self.findings = findings
        self.fixed_lines = fixed_lines
        self.repo_name = script_utils.repo_name(root)
        self.summary = Summary()
        self.seen = {(row.get("repo"), *target_key(row)) for row in live_rows(root, ROW_ESCAPE)}
        self.branch_cache = None
        self.seed_tried = False
        self.seed_commit = None

    def log_all(self):
        for item in self.findings.items:
            if item["user_reported"]:
                self.log_item(item)

    def resolve_branch(self, stage, failed):
        if self.findings.branch:
            return self.findings.branch

        if stage == PROD_STAGE:
            print("log_escape: branch: prod finding has no branch in the findings JSON", file=sys.stderr)
            failed.append("branch")
            return None

        if self.branch_cache is None:
            try:
                self.branch_cache = branch_identity.branch_of(self.root)
            except branch_identity.BranchUnresolvedError as error:
                print(f"log_escape: branch: {error}", file=sys.stderr)
                self.branch_cache = ""

        if not self.branch_cache:
            failed.append("branch")
            return None

        return self.branch_cache

    def line_commit_for(self, item, failed):
        stamped = item.get("line_commit") or self.findings.line_commit
        if stamped:
            return stamped

        if not self.seed_tried:
            self.seed_tried = True
            self.seed_commit = self.take_seed()

        if not self.seed_commit:
            failed.append("line_commit")
        return self.seed_commit

    def take_seed(self):
        stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        try:
            return worktree_snapshot.save_snapshot(self.root, SNAPSHOT_REF_PREFIX + stamp)
        except (worktree_snapshot.WorkTreeTreeError, script_utils.GitCallError, OSError) as error:
            print(f"log_escape: line_commit: {error}", file=sys.stderr)
            return None

    def find_credit(self, stage, branch, line_commit, failed):
        if branch is None:
            failed.append("credit")
            return {}

        edge = credit_edge(self.root, self.findings, stage, line_commit, failed)
        credit = credited_review.lookup(self.root, branch, edge, line_commit)
        failed.extend(credit.get("failed", []))
        return credit

    def bucket_miss(self, item, branch, credit, failed):
        if "credit_at" not in credit:
            failed.append("miss_reason")
            return None

        escape = {"file": item["file"], "line": item["line"], "branch": branch}
        try:
            return miss_reason.bucket(self.root, escape, credit)
        except miss_reason.MissReasonError as error:
            print(f"log_escape: miss_reason: {error}", file=sys.stderr)
            failed.append("miss_reason")
            return None

    def log_item(self, item):
        failed = []
        stage = item.get("stage") or self.findings.stage or DEFAULT_STAGE
        branch = self.resolve_branch(stage, failed)
        key = (self.repo_name, branch, item["file"], item["line"])
        if key in self.seen:
            self.summary.already += 1
            return

        line_commit = self.line_commit_for(item, failed)
        credit = self.find_credit(stage, branch, line_commit, failed)
        if credit.get("pre_credit"):
            self.write_pre_credit(item, stage, branch)
            self.seen.add(key)
            return

        miss = self.bucket_miss(item, branch, credit, failed)
        head = script_utils.head_commit(self.root)
        if not head:
            failed.append("head")
        context = ItemContext(item, stage, branch, head, line_commit, credit, miss, unique(failed))
        if self.write_pair(context):
            self.seen.add(key)

    def escape_row(self, ctx):
        item = ctx.item
        row = {"branch": ctx.branch, "head": ctx.head, "stage_found": ctx.stage, "file": item["file"],
               "line": item["line"], "level": item["level"], "class": item["class"], "rule_id": item["rule_id"],
               "lane": self.lane, "line_commit": ctx.line_commit, "user_reported": 1,
               "credit_at": ctx.credit.get("credit_at"), "run_id": ctx.credit.get("run_id"),
               "miss_reason": ctx.miss_reason, "failed": ctx.failed or None}
        return {key: value for key, value in row.items() if value is not None}

    def record_failure(self, item, failed, reason=None):
        entry = {"file": item["file"], "line": item["line"], "failed": failed}
        if reason:
            entry["reason"] = reason
        self.summary.failed.append(entry)

    def write_pair(self, ctx):
        """Attempt both appends and return whether the primary escape row was written."""
        row = self.escape_row(ctx)
        text_row = {**row, "desc": ctx.item["title"]}
        text_problem = append_row(self.root, ROW_TEXT, text_row)
        escape_problem = append_row(self.root, ROW_ESCAPE, row)
        problems = [problem for problem in (text_problem, escape_problem) if problem]
        if problems:
            self.record_failure(ctx.item, [*ctx.failed, "append"], "\n".join(problems))
        elif ctx.failed:
            self.record_failure(ctx.item, ctx.failed)

        if escape_problem:
            return False
        self.summary.logged += 1
        return True

    def write_pre_credit(self, item, stage, branch):
        fixed = (script_utils.normalize_path(item["file"]), item["line"]) in self.fixed_lines
        arguments = [f"root={self.root}", "kind=finding", f"gate={stage}", "scope=standalone", "iter=0",
                     "disposition=fix", f"actioned={'fixed' if fixed else 'none'}", f"file={item['file']}",
                     f"line={item['line']}", f"class={item['class']}", f"level={item['level']}",
                     f"rule_id={item['rule_id']}", "strict=1"]
        if branch:
            arguments.append(f"branch={branch}")

        done = subprocess.run(["bash", str(LOG_FINDING), *arguments], cwd=self.root, capture_output=True, text=True)
        if done.returncode != 0:
            sys.stderr.write(done.stderr)
            self.record_failure(item, ["append"], done.stderr.strip())
            return

        self.summary.pre_credit += 1


def fixed_lines_of(loop_end_path):
    """The (file, line) pairs the loop-end file lists as fixed."""
    if not loop_end_path:
        return set()

    loop_end = fix_loop_end.load_loop_end(loop_end_path)
    return {(script_utils.normalize_path(finding["file"]), finding["line"])
            for finding in loop_end["findings"] if finding["status"] == fix_loop_end.FIXED}


def run_findings(args):
    try:
        findings = escape_findings.load(args.findings)
        fixed_lines = fixed_lines_of(args.loop_end)
    except (escape_findings.EscapeFindingsError, fix_loop_end.LoopEndError) as error:
        print(f"refusing to log: {args.findings}: {error}", file=sys.stderr)
        return EXIT_BAD_INPUT

    if args.check:
        return 0

    if not script_utils.telemetry_switch_on():
        print(TELEMETRY_OFF_TEXT)
        return 0

    root = script_utils.repo_root(pathlib.Path.cwd())
    if root is None:
        print("log_escape: not inside a git work tree", file=sys.stderr)
        return EXIT_FAILED

    writer = EscapeWriter(root, args.lane, findings, fixed_lines)
    writer.log_all()
    print(json.dumps(writer.summary.as_json()))
    return EXIT_FAILED if writer.summary.failed else 0


def retract_marker(target, reason):
    marker = {key: value for key, value in target.items() if key not in MARKER_DROPPED_KEYS}
    marker.update(reason=reason, withdrawn=1, retract_of=target["date"])
    return marker


def newest_live_target(root, row_type, branch, args):
    wanted = (branch, args.file, args.line)
    matches = [row for row in live_rows(root, row_type) if target_key(row) == wanted]
    return matches[-1] if matches else None


def run_retract(args):
    if not script_utils.telemetry_switch_on():
        print("not retracted: toolkit telemetry is off")
        return 0

    root = script_utils.repo_root(pathlib.Path.cwd())
    if root is None:
        print("log_escape: not inside a git work tree", file=sys.stderr)
        return EXIT_FAILED

    try:
        branch = args.branch or branch_identity.branch_of(root)
    except branch_identity.BranchUnresolvedError as error:
        print(f"refusing to retract: no branch: {error}", file=sys.stderr)
        return EXIT_FAILED

    if newest_live_target(root, ROW_ESCAPE, branch, args) is None:
        print(f"refusing to retract: no live escape row for {args.file}:{args.line} on {branch}.", file=sys.stderr)
        return 1

    failed = []
    for row_type in (ROW_TEXT, ROW_ESCAPE):
        target = newest_live_target(root, row_type, branch, args)
        if target is None:
            continue

        problem = append_row(root, row_type, retract_marker(target, args.reason))
        if problem:
            failed.append(problem)
    return EXIT_FAILED if failed else 0


def escape_parser():
    parser = argparse.ArgumentParser(prog="log_escape.py", description="Write escape rows from a findings JSON.")
    parser.add_argument("--findings", help="the escape findings JSON")
    parser.add_argument("--loop-end", help="the loop-end file of the fix loop that ran before")
    parser.add_argument("--lane", default=DEFAULT_LANE)
    parser.add_argument("--check", action="store_true", help="validate the file and write nothing")
    parser.add_argument("--retract", action="store_true", help="withdraw the live row of --file and --line")
    parser.add_argument("--file")
    parser.add_argument("--line", type=int)
    parser.add_argument("--reason")
    parser.add_argument("--branch")
    return parser


def main(argv):
    parser = escape_parser()
    args = parser.parse_args(argv)
    if args.retract:
        if not (args.file and args.line and args.reason):
            parser.error("--retract needs --file, --line and --reason")
        return run_retract(args)

    if not args.findings:
        parser.error("--findings is required")
    return run_findings(args)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
