#!/usr/bin/env python3
"""Fixed steps of the /adr skill in one call each.

  adr_flow.py prep [<path-or-ticket>]
  adr_flow.py status [<path-or-ticket>]
  adr_flow.py check <adr-path>
  adr_flow.py finish <adr-path> [--task-dir <absolute-task-dir>] [--draft-is-current] [--keep-task-dir]

prep: resolve the task dir, print the target path, the PR url or "(pending)",
the ticket url, the absolute task dir, each source path with its line count,
then the template. It never prints a source body: read the sources with Read.
A standalone `keep` word in the argument is a trigger: prep drops it before
resolving and adds --keep-task-dir to the finish command it prints.
status: exit 1 with `adr: not finished` when a PR exists and the task dir
remains or several task dirs match, or when a task dir deleted from the work
tree is still in the committed tree or its docs/decisions ADR is not in it (the
committed tree is the branch's upstream, else HEAD), or with `adr: cannot tell`
(gh failed, detached HEAD, no task dir resolved on a branch with no ticket key,
not a task dir, a ticket key or an argument that names no task dir that was
ever committed); `adr: no PR yet` exits 0, and `adr: done` exits 0 when no task
dir remains: a legacy plan, an old-style docs/eng-specs dir, or a ticket key
whose plan folder was committed and then deleted, with its ADR committed. A task
dir that remains reads `adr: done` when a committed ADR names it or its key
(--keep-task-dir). With no argument on a ticket-key branch, the key from the
branch name goes through the same history check.
check: required sections filled, no `[placeholder]`, header bullets, section
line caps. finish: check, then delete the task dir only when it is exactly one
slug under the repo docs/plans dir, holds only plan files, and has nothing
staged. It also refuses when the draft is committed and unchanged but not a
descendant of the task dir's last commit, when an ignored task dir file is
newer than a committed draft, or the task dir has uncommitted entries, and
when the draft is untracked or edited but a task dir file is newer than it.
--draft-is-current skips the commit-order and file-age checks only, never the
uncommitted-entries check. --keep-task-dir runs the draft checks only, skips
every task dir check and the delete, and prints the kept task dir path. Both
flags together are accepted; --keep-task-dir wins.

Env overrides (tests): ADR_RESOLVE_SCRIPT, ADR_TEMPLATE, ADR_GH.
Exit: 0 ok, 1 usage / not a repo / check failed / status not finished or cannot tell, 2 refused delete.
"""

import json
import os
import re
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

CLAUDE_DIR = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(CLAUDE_DIR / "scripts" / "lib"))
import plan_format
import script_utils

RESOLVE_SCRIPT = os.environ.get("ADR_RESOLVE_SCRIPT") or str(CLAUDE_DIR / "scripts" / "tools" / "resolve-task-dir.sh")
TEMPLATE_PATH = os.environ.get("ADR_TEMPLATE") or str(CLAUDE_DIR / "skills" / "adr" / "adr-template.md")
GH_COMMAND = os.environ.get("ADR_GH") or "gh"

# Task-dir grammar, from every task dir under ~/dev: LED-0-telemetry-contract,
# unified-system, bulk-actions-0809, fuzzy-filter.
TASK_SLUG_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
# One ticket-key grammar (_shared/jira-ticket.md), case-sensitive, with an optional slug:
# LED-5, LED-5-yield-view, RES-2-queue-tui.
TICKET_KEY_PATTERN = re.compile(rf"^({plan_format.TICKET_KEY})(?:-(.+))?$")
# Files /eng-spec writes into a task dir: 00-ticket, 01-questions, 01-leak-check, 02-research,
# 03-decisions, 04-exploration, 05-plan-review-r1, plan-review-round1, spec, acceptance-criteria,
# the review shards (review-shard-A, review-shard-seam, spec-review-shard-a, plan-review-shard-b,
# review-round2-shard-a), and the architect plans seen in real task dirs (04-backend-plan, 05-frontend-plan).
# Other names seen in plan dirs (plan.md, slices.md, 04-acceptance-criteria.md) are user notes: finish refuses them.
PLAN_FILE_PATTERN = re.compile(
    r"^(?:00-ticket|01-questions|01-leak-check|02-research|03-decisions|04-exploration|05-plan-review-r[0-9]+"
    r"|plan-review-round[0-9]+|spec|acceptance-criteria|(?:(?:spec|plan)-)?review-shard-[A-Za-z]+"
    r"|[0-9]+-(?:backend|frontend)-plan|review-round[0-9]+-shard-[A-Za-z]+)\.md$"
)
SOURCE_FILES = ("spec.md", "03-decisions.md", "02-research.md")
DEFAULT_BRANCHES = ("main", "master")

SECTION_CAPS = {"Problem": 8, "Decision": 8, "Alternatives rejected": 12, "Assumptions": 6, "Watch out for": 10}
TLDR_SENTENCE_CAP = 3
REQUIRED_SECTIONS = ("TL;DR", "Problem", "Decision", "Alternatives rejected", "Assumptions", "Watch out for")
ASK_USER_SECTIONS = ("Alternatives rejected", "Assumptions")
REQUIRED_HEADER_FIELDS = ("Status", "Date", "Reversibility")
BRACKET_PATTERN = re.compile(r"\[([^\]]*)\](?:\(([^)]*)\))?")
CHECKBOX_MARKS = (" ", "x", "X")
LINK_TARGET_MARKS = ("://", "/", ".", "#")
TEMPLATE_TOKENS = ("ABC-XXX", "ABC-YYY", "repo#NNN")
# Placeholders the template puts inside inline code: matched against the raw line.
CODE_SAFE_TEMPLATE_TOKENS = ("[subsystem]",)
ALLOWED_EXTRA_SECTIONS = ("Addenda", "Related")
KNOWN_SECTIONS = REQUIRED_SECTIONS + ALLOWED_EXTRA_SECTIONS
ABBREVIATION_PATTERN = re.compile(r"\b(e\.g|i\.e)\.")
PENDING_PR = "(pending)"
NO_VALUE = "(none)"
SOURCES_HEADING = "sources (read with Read; bodies are not printed):"
NO_TASK_DIR_LINE = "no task dir to delete: finish takes no --task-dir"
INLINE_CODE_PATTERN = re.compile(r"`[^`]*`")
ISO_DATE_PATTERN = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}\b")

KEEP_WORD = "keep"
MODEL_STEPS_PREP = (
    "Model still does: read the sources above with Read, draft the ADR, ask the user when Alternatives "
    "rejected or Assumptions cannot be filled, Write the draft to the target path, then run "
    "`adr_flow.py finish <draft> [--task-dir <absolute task dir>]{keep_flag}`."
)
MODEL_STEPS_AMBIGUOUS = "Model still does: ask the user which candidate is the source, then rerun prep with it."
MODEL_STEPS_FINISH = (
    "Model still does: ask the user `Drafted to <path>. Adjust?`, apply their edits, "
    "then run `adr_flow.py check <path>`."
)


class RefusedError(Exception):
    pass


def run(command, cwd=None, timeout=30):
    try:
        return subprocess.run(command, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as error:
        return subprocess.CompletedProcess(command, 127, "", str(error))


def default_branches(root):
    names = set(DEFAULT_BRANCHES)
    origin_head = script_utils.remote_default_branch(root, RefusedError)
    if origin_head:
        names.add(origin_head.removeprefix("origin/"))
    return names


def resolve_task_dir(root, argument):
    command = ["bash", RESOLVE_SCRIPT]
    if argument:
        command.append(argument)
    resolution = run(command, cwd=root)
    lines = [line for line in resolution.stdout.splitlines() if line.strip()]
    kinds = {0: "task-dir", 5: "legacy-plan", 3: "ambiguous", 4: "none"}
    kind = kinds.get(resolution.returncode)
    if kind is None:
        raise SystemExit(f"adr-flow: resolve-task-dir.sh exited {resolution.returncode}: {resolution.stderr.strip()}")
    return kind, lines, resolution.stderr.strip()


def split_key_slug(name):
    """Return (key, slug) when name is KEY or KEY-slug, else None. slug is "" when absent."""
    match = TICKET_KEY_PATTERN.match(name)
    if not match:
        return None
    return match.group(1), match.group(2) or ""


def argument_key(argument):
    """The key when the whole argument is a bare ticket key (any case), else None."""
    parts = split_key_slug(argument.upper())
    if parts and not parts[1]:
        return parts[0]
    return None


def ticket_key_for(argument, task_name, branch_name):
    """Key from, in order: the argument, the task dir name, the branch name."""
    from_argument = argument_key(argument)
    if from_argument:
        return from_argument
    for name in (task_name, branch_name):
        parts = split_key_slug(name)
        if parts:
            return parts[0]
    return None


def target_slug(key, task_name, branch):
    branch_name = branch.removeprefix("feature/")
    feature_slug = branch_name if branch.startswith("feature/") else ""
    if key:
        for name in (task_name, branch_name):
            parts = split_key_slug(name)
            if parts and parts[0] == key:
                return f"{key}-{parts[1]}" if parts[1] else key
        return key
    return feature_slug or task_name or None


def ticket_url(task_dir):
    ticket_file = Path(task_dir) / "00-ticket.md"
    if not ticket_file.is_file():
        return None
    for line in ticket_file.read_text(errors="replace").splitlines():
        match = re.search(r"\*\*URL:\*\*\s*(\S+)", line)
        if match:
            return match.group(1)
    return None


class GhReadError(Exception):
    pass


def detect_pr(root, branch, fail_on_gh_error=False):
    """The PR url, or PENDING_PR. With fail_on_gh_error, a gh failure raises GhReadError instead of reading as no PR."""
    if not branch or branch in default_branches(root):
        return PENDING_PR
    view = run([GH_COMMAND, "pr", "view", "--json", "url", "-q", ".url"], cwd=root, timeout=20)
    view_url = view.stdout.strip()
    if view.returncode == 0 and view_url.startswith("http"):
        return view_url
    listing = run(
        [GH_COMMAND, "pr", "list", "--head", branch, "--state", "all", "--json", "url", "--limit", "1"],
        cwd=root,
        timeout=20,
    )
    if listing.returncode != 0:
        if fail_on_gh_error:
            raise GhReadError(f"gh failed ({listing.stderr.strip() or 'exit ' + str(listing.returncode)})")
        return PENDING_PR
    pull_requests = json.loads(listing.stdout or "[]")
    if pull_requests and str(pull_requests[0].get("url", "")).startswith("http"):
        return pull_requests[0]["url"]
    return PENDING_PR


def source_line(path):
    if not path.is_file():
        return f"- {path} (missing)"

    source_lines = path.read_text(errors="replace").splitlines()
    return f"- {path} ({len(source_lines)} lines)"


def task_dir_problem(root, task_dir):
    """Why task_dir is not a deletable task dir (exactly one slug under the repo plans dir), or None."""
    plans_dir = root / "docs" / "plans"
    given = Path(os.path.abspath(task_dir))
    if given.parent != plans_dir:
        return f"{task_dir} is not exactly one slug under {plans_dir}"
    if not TASK_SLUG_PATTERN.match(given.name):
        return f"{given}: slug `{given.name}` does not match the task-dir grammar {TASK_SLUG_PATTERN.pattern}"
    return None


def classify_task_dir(root, kind, resolved_lines):
    """Return (kind, task_path, problem) for a resolve-task-dir result.

    A task-dir result under docs/eng-specs becomes `old-style-dir`; a task-dir result anywhere else that is
    not one slug under docs/plans keeps its kind and carries the problem text.
    """
    if kind not in ("task-dir", "legacy-plan"):
        return kind, None, None
    task_path = root / resolved_lines[0]
    if kind == "legacy-plan":
        return kind, task_path, None
    problem = task_dir_problem(root, task_path)
    if problem is None:
        return kind, task_path, None
    if Path(os.path.abspath(task_path)).parent == root / "docs" / "eng-specs":
        return "old-style-dir", task_path, None
    return kind, task_path, problem


def report_header(root, branch, key):
    return ["# adr prep", f"repo: {root}", f"branch: {branch or '(detached)'}", f"ticket key: {key or NO_VALUE}"]


def split_keep_trigger(argument):
    """Return (argument without standalone `keep` words, whether one was there). `LED-7-keepalive` is no trigger."""
    words = argument.split()
    remaining = [word for word in words if word.lower() != KEEP_WORD]
    return " ".join(remaining), len(remaining) != len(words)


def _prep_source_lines(kind, task_path, resolve_error):
    if kind == "task-dir":
        url = ticket_url(task_path)
        return [
            f"ticket url: {url or '(none recorded; use the key as plain text)'}",
            f"task dir: {task_path} (pass exactly this to finish --task-dir)",
            SOURCES_HEADING,
            *(source_line(task_path / name) for name in SOURCE_FILES),
        ]
    if kind == "old-style-dir":
        return [
            f"old-style plan dir: {task_path}",
            NO_TASK_DIR_LINE,
            SOURCES_HEADING,
            *(source_line(path) for path in sorted(task_path.rglob("*")) if path.is_file()),
        ]
    if kind == "legacy-plan":
        return [f"legacy flat plan: {task_path}", NO_TASK_DIR_LINE, SOURCES_HEADING, source_line(task_path)]
    return [f"no spec ({resolve_error}): use the conversation, the branch diff and the ticket"]


def prep(raw_argument):
    argument, keep_requested = split_keep_trigger(raw_argument)
    keep_flag = " --keep-task-dir" if keep_requested else ""
    root = script_utils.repo_root(None)
    if root is None:
        print("adr-flow: not inside a git repository", file=sys.stderr)
        return 1

    names_existing_path = os.path.exists(argument) or os.path.exists(root / argument)
    if any(character.isspace() for character in argument) and not names_existing_path:
        print(
            f"adr-flow: prep takes one path or ticket key plus an optional keep; got: {raw_argument}",
            file=sys.stderr,
        )
        return 1

    branch = script_utils.current_branch(root) or ""
    kind, resolved_lines, resolve_error = resolve_task_dir(root, argument)
    kind, task_path, task_problem = classify_task_dir(root, kind, resolved_lines)
    if task_problem:
        print(f"not a task dir: {task_problem}", file=sys.stderr)
        return 1
    task_name = task_path.name.removesuffix(".md") if task_path else ""
    key = ticket_key_for(argument, task_name, branch.removeprefix("feature/"))
    report_lines = report_header(root, branch, key)

    if kind == "ambiguous":
        script_path = Path(__file__).resolve()
        report_lines.append("AMBIGUOUS: several matches, no target chosen. Candidates:")
        report_lines.extend(f"- {root / line}" for line in resolved_lines)
        rerun_arg = f'"<one candidate path above> {KEEP_WORD}"' if keep_requested else "<one candidate path above>"
        report_lines.extend([f"rerun: python3 {script_path} prep {rerun_arg}", "", MODEL_STEPS_AMBIGUOUS])
        print("\n".join(report_lines))
        return 0

    slug = target_slug(key, task_name, branch)

    if slug is None:
        report_lines.append("target: (no ticket key or feature/<slug> branch: ask the user for a name)")
    else:
        target = root / "docs" / "decisions" / f"{slug}.md"
        report_lines.append(f"target: {target}")
        if target.exists():
            report_lines.append(f"COLLISION: {target} already exists. Ask the user: pick another name or supersede it.")

    report_lines.append(f"date: {date.today().isoformat()}")
    report_lines.append(f"PR: {detect_pr(root, branch)}")
    report_lines.extend(_prep_source_lines(kind, task_path, resolve_error))

    report_lines.append("\n## Template")
    template_file = Path(TEMPLATE_PATH)
    report_lines.append(
        template_file.read_text().rstrip() if template_file.is_file() else f"(template missing: {TEMPLATE_PATH})"
    )
    report_lines.extend(["", MODEL_STEPS_PREP.format(keep_flag=keep_flag)])
    print("\n".join(report_lines))
    return 0


def parse_adr(text):
    """Split an ADR into (header_lines, sections, repeats, first_seen).

    Lines are (line number, text, is_fenced), blank lines dropped. Headings are level-2 and
    never taken from fenced code. HTML comments (the Addenda stub) are dropped. sections maps
    a heading to its lines; repeats lists (heading, first line, repeat line); first_seen maps
    a heading to its line number.
    """
    raw_lines = text.splitlines()
    fenced = script_utils.fenced_line_indexes(raw_lines)
    header_lines = []
    sections = {}
    first_seen = {}
    repeats = []
    current_lines = header_lines
    in_comment = False

    for index, raw_line in enumerate(raw_lines):
        number = index + 1
        is_fenced = index in fenced
        if is_fenced:
            line = raw_line
        else:
            line, in_comment = script_utils.visible_text(raw_line, in_comment)

        heading = None if is_fenced else re.match(r"^## (.+?)\s*$", line)
        if heading:
            name = heading.group(1)
            if name in sections:
                repeats.append((name, first_seen[name], number))
            else:
                sections[name] = []
                first_seen[name] = number
            current_lines = sections[name]
            continue

        if line.strip():
            current_lines.append((number, line, is_fenced))
    return header_lines, sections, repeats, first_seen


def sentence_count(lines):
    joined_text = " ".join(text for _, text, _ in lines)
    stripped_text = ABBREVIATION_PATTERN.sub(lambda match: match.group(1).replace(".", ""), joined_text.strip())
    sentences = [part for part in re.split(r"(?<=[.!?])\s+", stripped_text) if part]
    return len(sentences)


def is_placeholder_bracket(match):
    label, target = match.group(1), match.group(2)
    if target is None:
        return label not in CHECKBOX_MARKS
    return not any(mark in target for mark in LINK_TARGET_MARKS)


def has_placeholder(line):
    if any(token in line for token in CODE_SAFE_TEMPLATE_TOKENS):
        return True
    outside_code = INLINE_CODE_PATTERN.sub("", line)
    if any(token in outside_code for token in TEMPLATE_TOKENS):
        return True
    return any(is_placeholder_bracket(match) for match in BRACKET_PATTERN.finditer(outside_code))


def header_field_value(header_lines, field):
    pattern = re.compile(rf"^\s*[-*]\s+\*\*{field}(?::\*\*|\*\*:)\s*(\S.*)$")
    for _, text, is_fenced in header_lines:
        match = None if is_fenced else pattern.match(text)
        if match:
            return match.group(1)
    return None


def _check_adr_sections(adr_path, sections, repeats, first_seen):
    problems = [
        f"{adr_path}:{repeat_line}: heading `## {name}` repeats line {first_line}"
        for name, first_line, repeat_line in repeats
    ]
    allowed = ", ".join(f"`## {allowed_name}`" for allowed_name in KNOWN_SECTIONS)
    for name in sections:
        if name not in KNOWN_SECTIONS:
            problems.append(
                f"{adr_path}:{first_seen[name]}: unknown section `## {name}`; allowed sections: {allowed}; "
                "use ### for a sub-heading"
            )
    for name in REQUIRED_SECTIONS:
        if name not in sections:
            problems.append(f"{adr_path}: missing section `## {name}`")
    return problems


def _check_adr_content(adr_path, header_lines, sections):
    problems = []
    for field in REQUIRED_HEADER_FIELDS:
        value = header_field_value(header_lines, field)
        if value is None:
            problems.append(f"{adr_path}: missing header bullet `- **{field}**: <value>`")
        elif field == "Date" and not ISO_DATE_PATTERN.match(value):
            problems.append(f"{adr_path}: header `Date` is `{value}`, expected YYYY-MM-DD")

    all_lines = header_lines + [entry for lines in sections.values() for entry in lines]
    for number, line, is_fenced in sorted(all_lines):
        if not is_fenced and has_placeholder(line):
            problems.append(f"{adr_path}:{number}: unfilled placeholder: {line.strip()}")

    for name in REQUIRED_SECTIONS:
        if name not in sections:
            continue
        if any(entry[2] or not has_placeholder(entry[1]) for entry in sections[name]):
            continue
        suffix = "; ask the user, never invent" if name in ASK_USER_SECTIONS else ""
        problems.append(f"{adr_path}: `{name}` is empty or only placeholders{suffix}")
    return problems


def check_adr(adr_path):
    """Return (problems, notes) for one ADR file."""
    text = Path(adr_path).read_text(errors="replace")
    header_lines, sections, repeats, first_seen = parse_adr(text)
    problems = _check_adr_sections(adr_path, sections, repeats, first_seen)
    problems.extend(_check_adr_content(adr_path, header_lines, sections))

    if "TL;DR" in sections:
        tldr_sentences = sentence_count(sections["TL;DR"])
        if tldr_sentences > TLDR_SENTENCE_CAP:
            problems.append(f"{adr_path}: TL;DR has {tldr_sentences} sentences, cap {TLDR_SENTENCE_CAP}")

    for name, cap in SECTION_CAPS.items():
        if name in sections and len(sections[name]) > cap:
            problems.append(f"{adr_path}: `{name}` has {len(sections[name])} lines, cap {cap}")

    total = len(text.splitlines())
    notes = [f"{total} lines; target 50-80 (past that is eng-arch material)"] if total > 80 else []
    return problems, notes


def command_check(adr_path):
    if not Path(adr_path).is_file():
        print(f"adr-flow: no such file: {adr_path}", file=sys.stderr)
        return 1
    problems, notes = check_adr(adr_path)
    for problem in problems:
        print(f"FAIL {problem}")
    for note in notes:
        print(f"note: {note}")
    if problems:
        return 1
    print(f"check ok: {adr_path}")
    return 0


def git_status_entries(root, relative):
    """Return [(two-letter status, path)] for the task dir, renames and copies as the new path."""
    status_listing = run(
        ["git", "status", "--porcelain=v1", "-z", "--untracked-files=all", "--ignored", "--", relative], cwd=root
    )
    if status_listing.returncode != 0:
        raise RefusedError(f"git status failed: {status_listing.stderr.strip()}")

    entries = []
    skip_next = False
    for field in status_listing.stdout.split("\0"):
        if skip_next:
            skip_next = False
            continue
        if field == "":
            continue
        if len(field) < 4 or field[2] != " ":
            raise RefusedError(f"git status gave an entry this script cannot read: {field!r}")
        status, path = field[:2], field[3:]
        if "R" in status or "C" in status:
            skip_next = True
        entries.append((status, path))
    return entries


def refuse_hidden_edits(root, relative):
    """Refuse when a tracked file in the task dir is skip-worktree or assume-unchanged: git status cannot see its
    edits."""
    tracked_listing = run(["git", "ls-files", "-v", "-z", "--", relative], cwd=root)
    if tracked_listing.returncode != 0:
        raise RefusedError(f"git ls-files failed: {tracked_listing.stderr.strip()}")
    hidden = []
    for entry in tracked_listing.stdout.split("\0"):
        if len(entry) < 3:
            continue
        flag, path = entry[0], entry[2:]
        if flag == "S" or flag.islower():
            hidden.append(path)
    if hidden:
        raise RefusedError(
            f"tracked files hidden from git status (skip-worktree or assume-unchanged): {', '.join(hidden[:5])}"
        )


def is_plan_file(name):
    return bool(PLAN_FILE_PATTERN.match(name))


def non_plan_entries(root, task_dir, status_entries):
    """Paths in the task dir (on disk or deleted from a tracked set) that are not top-level plan files."""
    relative = task_dir.relative_to(root).as_posix()
    offenders = []
    for path in sorted(task_dir.rglob("*")):
        if path.parent != task_dir or path.is_dir() or not is_plan_file(path.name):
            offenders.append(path.relative_to(root).as_posix())
    for _, path in status_entries:
        inside = path[len(relative) + 1 :] if path.startswith(relative + "/") else path
        if "/" in inside or not is_plan_file(inside):
            offenders.append(path)
    return list(dict.fromkeys(offenders))


def refuse_other_ticket(adr_file, task_dir):
    adr_parts = split_key_slug(adr_file.stem)
    task_parts = split_key_slug(task_dir.name)
    if adr_parts and task_parts and adr_parts[0] != task_parts[0]:
        raise RefusedError(f"the draft is for {adr_parts[0]} but the task dir is for {task_parts[0]}")


def last_commit_of(root, path):
    """(hash, author time in ns) of the last commit that touched path, or None when no commit did.

    A rebase keeps the author time."""
    commit_listing = run(["git", "log", "-1", "--format=%H %at", "--", str(path)], cwd=root)
    fields = commit_listing.stdout.split()
    if commit_listing.returncode != 0 or len(fields) != 2:
        return None
    return fields[0], int(fields[1]) * 10**9


def committed_draft_refusal(adr_file):
    return RefusedError(
        f"{adr_file} is already committed and unchanged; write the new draft before deleting the task dir. "
        "If the user says the committed draft already holds the decision, rerun finish with --draft-is-current"
    )


def refuse_task_files_newer_than(task_files, cutoff_ns):
    """Refuse when a file in task_files changed after cutoff_ns: the draft may not hold it."""
    newer = sorted(path.name for path in task_files if path.is_file() and script_utils.last_change_ns(path) > cutoff_ns)
    if newer:
        raise RefusedError(
            f"task dir files are newer than the draft: {', '.join(newer[:10])}. "
            "Fold them into the draft, or rerun finish with --draft-is-current if the user says the draft holds them"
        )


def refuse_unproven_draft(root, adr_file, task_dir, status_entries, draft_is_current):
    """Refuse a delete when the draft may not hold the task dir's latest work.

    status_entries are the task dir's git status entries that validate_task_dir already read.
    Draft untracked or edited: refuse when a task dir file changed after the draft was written.
    Draft tracked and unchanged: refuse when the task dir has any uncommitted entry; then, unless
    draft_is_current, refuse when an ignored task dir file changed after the draft was written,
    and when the draft's last commit is not a descendant of the task dir's last commit (commit
    ancestry, not commit time; a task dir with no commit is refused too). A draft committed
    together with, or after, the task dir files is the new draft. draft_is_current skips the
    file-age and ancestry checks, never the uncommitted-changes check. The ignored-file age check
    uses the earlier of the draft's mtime and its last commit's author time: a rebase rewrites the
    draft's mtime and commit time but keeps the author time.
    """
    adr_path = adr_file.resolve()
    tracked = run(["git", "ls-files", "--error-unmatch", "--", str(adr_path)], cwd=root)
    changes = run(["git", "status", "--porcelain", "--", str(adr_path)], cwd=root)
    draft_mtime_ns = adr_path.stat().st_mtime_ns
    if tracked.returncode != 0 or changes.stdout.strip():
        if not draft_is_current:
            task_files = list(task_dir.rglob("*"))
            refuse_task_files_newer_than(task_files, draft_mtime_ns)
        return

    uncommitted = [path for status, path in status_entries if status != "!!"]
    if uncommitted:
        raise RefusedError(
            f"task dir has uncommitted changes: {', '.join(uncommitted[:10])}. "
            "Commit or discard them, then run finish again"
        )

    if draft_is_current:
        return
    ignored = [root / path for status, path in status_entries if status == "!!"]
    draft_commit = last_commit_of(root, adr_path)
    if draft_commit is None:
        raise committed_draft_refusal(adr_file)
    draft_hash, draft_author_ns = draft_commit
    refuse_task_files_newer_than(ignored, min(draft_mtime_ns, draft_author_ns))
    task_dir_commit = last_commit_of(root, task_dir)
    if task_dir_commit is not None:
        draft_follows_task_dir = run(["git", "merge-base", "--is-ancestor", task_dir_commit[0], draft_hash], cwd=root)
        if draft_follows_task_dir.returncode == 0:
            return
    raise committed_draft_refusal(adr_file)


def _check_task_dir_path(root, given):
    problem = task_dir_problem(root, given)
    if problem:
        raise RefusedError(problem)
    if given.is_symlink():
        raise RefusedError(f"{given} is a symlink")
    for parent in (root / "docs", root / "docs" / "plans"):
        if parent.is_symlink():
            raise RefusedError(f"{parent} is a symlink")
    if not given.is_dir():
        raise RefusedError(f"{given} is not a directory")
    if os.path.realpath(given) != str(given) or os.path.realpath(root) != str(root):
        raise RefusedError(f"{given} does not resolve to itself")
    given_root = script_utils.repo_root(given)
    if given_root != root:
        raise RefusedError(
            f"{given} belongs to the git repository at {given_root}, not {root}; git status cannot vouch for it"
        )


def validate_task_dir(root, task_dir_argument):
    """Return (the Path to delete, its git status entries), or raise Refused."""
    if not task_dir_argument:
        raise RefusedError("--task-dir is empty; pass the absolute task dir printed by prep, or omit the flag")
    if not os.path.isabs(task_dir_argument):
        raise RefusedError(f"--task-dir `{task_dir_argument}` is relative; pass the absolute task dir printed by prep")
    given = Path(os.path.abspath(task_dir_argument))
    _check_task_dir_path(root, given)

    relative = given.relative_to(root).as_posix()
    refuse_hidden_edits(root, relative)

    status_entries = git_status_entries(root, relative)
    staged_paths = [path for status, path in status_entries if status[0] not in " ?!"]
    if staged_paths:
        raise RefusedError(
            f"STOP: staged entries in the task dir: {', '.join(staged_paths[:10])}. "
            "The user must commit or unstage them, then run finish again. Nothing was unstaged."
        )

    offenders = non_plan_entries(root, given, status_entries)
    if offenders:
        raise RefusedError(f"the task dir holds files that are not plan files: {', '.join(offenders[:10])}")
    return given, status_entries


def kept_task_dir(root, argument):
    """The absolute path when argument names an existing task dir (absolute, a directory, one slug under plans), else
    None."""
    if not argument or not os.path.isabs(argument) or not os.path.isdir(argument):
        return None
    if task_dir_problem(root, argument) is not None:
        return None
    return Path(os.path.abspath(argument))


def _finish_keep_task_dir(kept, task_dir_argument, draft_inside_task_dir):
    if draft_inside_task_dir:
        print("FAIL the draft lives inside the task dir; move it to the prep target")
        return 1
    if kept is not None:
        print(f"task dir kept: {kept}")
    elif task_dir_argument is None:
        print("no task dir passed")
    elif task_dir_argument == "":
        print("no task dir kept: --task-dir is empty")
    else:
        print(f"no task dir kept: {task_dir_argument} is not a task dir")
    return 0


def _finish_delete_task_dir(root, adr_file, adr_path, task_dir_argument, draft_is_current, kept, draft_inside_task_dir):
    if draft_inside_task_dir:
        print("REFUSED delete: the draft lives inside the task dir; move it to the prep target")
        print(f"The draft passed the checks and stays at {adr_path}. Task dir kept.")
        return 2
    try:
        task_dir, status_entries = validate_task_dir(root, task_dir_argument)
        refuse_other_ticket(adr_file, task_dir)
        refuse_unproven_draft(root, adr_file, task_dir, status_entries, draft_is_current)
    except RefusedError as refusal:
        outcome = "Task dir kept." if kept is not None else "Nothing was deleted."
        print(f"REFUSED delete: {refusal}")
        print(f"The draft passed the checks and stays at {adr_path}. {outcome}")
        print(
            "To finish without deleting the task dir, rerun finish with --keep-task-dir."
            if kept is not None
            else "Pass the absolute task dir printed by prep, or omit --task-dir."
        )
        return 2
    shutil.rmtree(task_dir)
    print(f"deleted task dir: {task_dir.relative_to(root)}")
    return 0


def finish(adr_path, task_dir_argument, draft_is_current, keep_task_dir):
    adr_file = Path(adr_path)
    if not adr_file.is_file():
        print(f"adr-flow: no such file: {adr_path}", file=sys.stderr)
        return 1

    root = script_utils.repo_root(adr_file.resolve().parent)
    if root is None:
        print("adr-flow: the draft is not inside a git repository", file=sys.stderr)
        return 1

    problems, notes = check_adr(adr_path)
    for note in notes:
        print(f"note: {note}")
    if problems:
        for problem in problems:
            print(f"FAIL {problem}")
        print("Nothing deleted. Fix the draft, then run finish again.")
        return 1

    kept = kept_task_dir(root, task_dir_argument)
    draft_inside_task_dir = kept is not None and kept in adr_file.resolve().parents
    if keep_task_dir:
        rc = _finish_keep_task_dir(kept, task_dir_argument, draft_inside_task_dir)
    elif task_dir_argument is not None:
        rc = _finish_delete_task_dir(
            root, adr_file, adr_path, task_dir_argument, draft_is_current, kept, draft_inside_task_dir
        )
    else:
        print("no task dir deleted (none passed)")
        rc = 0
    if rc != 0:
        return rc

    print(f"Drafted to {adr_path}. Adjust?")
    print(MODEL_STEPS_FINISH)
    return 0


def committed_ref(root, branch):
    """The tree status reads: the branch's upstream when it has one, else HEAD. The work tree is never read, so a
    deletion or an ADR that is not committed does not count."""
    if script_utils.branch_merge_ref(root, branch):
        return "@{upstream}"
    return "HEAD"


def names_in_tree(root, ref, folder, dirs_only=False):
    """The entry names directly under `folder` (with a trailing slash) in the tree of `ref`. Raises RefusedError when
    git fails."""
    command = ["git", "ls-tree", "--name-only"]
    if dirs_only:
        command.append("-d")
    listing = run([*command, ref, "--", f"{folder}/"], cwd=root)
    if listing.returncode != 0:
        raise RefusedError(f"`{' '.join(command)} {ref} -- {folder}/` failed: {listing.stderr.strip()}")
    return [Path(line).name for line in listing.stdout.splitlines() if line.strip()]


def names_this_task(name, key, task_name):
    """Whether the dir or ADR file stem `name` is for the task dir `task_name`, or for ticket key `key`."""
    if task_name and name == task_name:
        return True
    if not key:
        return False
    return name == key or name.startswith(f"{key}-")


def adr_in_tree(root, ref, key, task_name, branch):
    """Whether the tree of `ref` holds an ADR under docs/decisions for the task dir or ticket key."""
    slug = target_slug(key, task_name, branch)
    stems = [name.removesuffix(".md") for name in names_in_tree(root, ref, "docs/decisions")]
    return any(stem == slug or names_this_task(stem, key, task_name) for stem in stems)


def unfinished_reason(root, branch, key, task_name):
    """Why the committed tree does not show the task finished, or None: the task dir is still in it, or the ADR is
    missing from it. `task_name` is "" for a ticket key, which matches every plan dir of that key."""
    ref = committed_ref(root, branch)
    plan_dirs = names_in_tree(root, ref, "docs/plans", dirs_only=True)
    plan_dir_key = "" if task_name else key
    remaining = [name for name in plan_dirs if names_this_task(name, plan_dir_key, task_name)]
    if remaining:
        return f"task dir docs/plans/{remaining[0]} is still in {ref}; run /adr and commit"
    if not adr_in_tree(root, ref, key, task_name, branch):
        slug = target_slug(key, task_name, branch)
        return f"docs/decisions/{slug}.md is not in {ref}; commit the ADR"
    return None


def print_finished_state(root, branch, key, task_name):
    reason = unfinished_reason(root, branch, key, task_name)
    if reason:
        print(f"adr: not finished: {reason}")
        return 1
    print("adr: done")
    return 0


def path_was_committed(root, pathspecs):
    """True when some commit touched one of the pathspecs. Raises RefusedError when git fails, so a git failure never
    reads as "never committed"."""
    command = ["git", "log", "-1", "--format=%H", "--", *pathspecs]
    history = run(command, cwd=root)
    if history.returncode != 0:
        raise RefusedError(f"`{' '.join(command)}` failed: {history.stderr.strip()}")
    return bool(history.stdout.strip())


def status_for_unresolved_argument(root, argument, branch):
    """Read `done` only for a committed ticket key's plan folder, a committed plan folder path that is gone, or a
    git-ignored plan folder whose ADR is already committed, and then only when the committed tree has dropped the
    folder and holds its ADR.

    Anything else is a wrong argument.
    """
    branch_name = branch.removeprefix("feature/")
    plans_ignored = script_utils.is_git_ignored(root / "docs/plans/probe")
    key = argument_key(argument)
    if key:
        key_pathspecs = [f"docs/plans/{key}", f"docs/plans/{key}-*"]
        if path_was_committed(root, key_pathspecs) or (
            plans_ignored and adr_in_tree(root, committed_ref(root, branch), key, "", branch)
        ):
            return print_finished_state(root, branch, key, "")
        print(f"adr: cannot tell: {argument} names no task dir and none was ever committed")
        return 1
    names_existing_path = os.path.exists(argument) or os.path.exists(root / argument)
    names_gone_plan_folder = not names_existing_path and task_dir_problem(root, root / argument) is None
    if names_gone_plan_folder:
        task_name = Path(argument).name
        task_key = ticket_key_for("", task_name, branch_name)
        if path_was_committed(root, [str(root / argument)]) or (
            plans_ignored and adr_in_tree(root, committed_ref(root, branch), task_key, task_name, branch)
        ):
            return print_finished_state(root, branch, task_key, task_name)
    print(f"adr: cannot tell: {argument} names no task dir under docs/plans")
    return 1


def _status_for_resolved(root, argument, branch, pr, kind, resolved_lines):
    if kind == "ambiguous":
        print(f"adr: not finished: PR {pr} exists and several task dirs match; rerun status with one path")
        return 1
    if kind == "none":
        if not argument:
            key_slug = split_key_slug(branch.removeprefix("feature/"))
            if key_slug:
                return status_for_unresolved_argument(root, key_slug[0], branch)
            print(f"adr: cannot tell: no task dir resolved for {branch}; rerun status with the task dir path")
            return 1
        return status_for_unresolved_argument(root, argument, branch)
    kind, task_path, task_problem = classify_task_dir(root, kind, resolved_lines)
    if kind != "task-dir":
        print("adr: done")
        return 0
    if task_problem:
        print(f"adr: cannot tell: not a task dir: {task_problem}")
        return 1

    # A task dir kept on purpose (finish --keep-task-dir) stays, so a committed ADR for it ends the task.
    key = ticket_key_for(argument, task_path.name, branch.removeprefix("feature/"))
    if adr_in_tree(root, committed_ref(root, branch), key, task_path.name, branch):
        print("adr: done")
        return 0
    print(f"adr: not finished: PR {pr} exists and task dir {task_path} remains; run /adr")
    return 1


def status(argument):
    root = script_utils.repo_root(None)
    if root is None:
        print("adr-flow: not inside a git repository", file=sys.stderr)
        return 1
    branch = script_utils.current_branch(root) or ""
    if not branch:
        print("adr: cannot tell: detached HEAD; check out the PR branch")
        return 1
    try:
        pr = detect_pr(root, branch, fail_on_gh_error=True)
    except GhReadError as error:
        print(f"adr: cannot tell: {error}")
        return 1
    if pr == PENDING_PR:
        print("adr: no PR yet")
        return 0
    kind, resolved_lines, _ = resolve_task_dir(root, argument)
    return _status_for_resolved(root, argument, branch, pr, kind, resolved_lines)


def _run_finish_cli(rest):
    task_dir_argument = None
    if "--task-dir" in rest:
        position = rest.index("--task-dir")
        if position + 1 >= len(rest):
            print("adr-flow: --task-dir needs a value", file=sys.stderr)
            return 1
        task_dir_argument = rest[position + 1]
        rest = rest[:position] + rest[position + 2 :]
    draft_is_current = "--draft-is-current" in rest
    keep_task_dir = "--keep-task-dir" in rest
    rest = [argument for argument in rest if argument not in ("--draft-is-current", "--keep-task-dir")]
    if len(rest) != 1:
        print(
            "usage: adr_flow.py finish <adr-path> [--task-dir <absolute-task-dir>] "
            "[--draft-is-current] [--keep-task-dir]",
            file=sys.stderr,
        )
        return 1
    return finish(rest[0], task_dir_argument, draft_is_current, keep_task_dir)


def main(argv):
    if len(argv) < 2 or argv[1] not in ("prep", "status", "check", "finish"):
        print(__doc__, file=sys.stderr)
        return 1

    verb, rest = argv[1], argv[2:]
    if verb in ("status", "prep"):
        if len(rest) > 1:
            print(f"adr-flow: {verb} takes one optional argument; quote it", file=sys.stderr)
            return 1
        handler = status if verb == "status" else prep
        try:
            return handler(rest[0] if rest else "")
        except RefusedError as refusal:
            print(f"adr-flow: {refusal}", file=sys.stderr)
            return 1

    if verb == "check":
        if len(rest) != 1:
            print("usage: adr_flow.py check <adr-path>", file=sys.stderr)
            return 1
        return command_check(rest[0])

    return _run_finish_cli(rest)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
