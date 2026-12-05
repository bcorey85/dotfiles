"""Close open agent-evals queue items after a dotfiles lane lands on its base branch.

Reads slugs from two places on the landed lane:
  1. `queue:` frontmatter (single slug string or list of slugs) on every added or modified
     `docs/changes/notes/20*.md` in `base_sha..landed_commit`.
  2. `Source: ~/agent-evals/queue/<slug>.md` lines in any `00-ticket.md` / `*-00-ticket.md`
     under `<git-dir>/claude-plans/*/` or `<lane>/docs/plans/*/`.

Already-closed items (`done` or `dropped`) are skipped. A failure to close prints a warning and
the exact `build_queue.py set` command, and never turns a landed push into an error."""
import json
import pathlib
import re
import shlex
import subprocess
import sys

import git_raw_diff
import plan_format
import script_utils

CHANGE_NOTE_PATTERN = re.compile(r"^docs/changes/notes/20[^/]*\.md$")
SLUG_PATTERN = re.compile(r"^[a-z0-9-]+$")
CLOSED_STATUSES = frozenset(("done", "dropped"))


def _git_stdout(repo, *args):
    finished = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=False
    )
    if finished.returncode != 0:
        return None
    return finished.stdout


def _slugs_from_queue_value(raw_value):
    if raw_value is None:
        return []
    try:
        parsed = json.loads(raw_value)
    except ValueError:
        return []
    if isinstance(parsed, str):
        return [parsed] if SLUG_PATTERN.fullmatch(parsed) else []
    if not isinstance(parsed, list):
        return []
    return [item for item in parsed if isinstance(item, str) and SLUG_PATTERN.fullmatch(item)]


def _slugs_from_change_notes(lane, base_sha, landed_commit):
    """Return `(pairs, first_note_stem)` from added/modified change notes in `base_sha..landed_commit`."""
    if not base_sha:
        return [], None
    raw = _git_stdout(lane, "diff", "--raw", "-z", "--no-abbrev", "--no-renames", base_sha, landed_commit)
    if not raw:
        return [], None
    try:
        entries = git_raw_diff.raw_entries(raw)
    except git_raw_diff.RawDiffError:
        return [], None

    pairs = []
    first_note_stem = None
    for entry in entries:
        if entry.status not in ("A", "M"):
            continue
        matched = [path for path in entry.paths if CHANGE_NOTE_PATTERN.match(path)]
        if not matched:
            continue
        note_stem = pathlib.Path(matched[0]).stem
        if first_note_stem is None:
            first_note_stem = note_stem
        blob = _git_stdout(lane, "cat-file", "blob", entry.new_sha)
        if blob is None:
            continue
        raw_queue = script_utils.frontmatter_value(blob, "queue")
        for slug in _slugs_from_queue_value(raw_queue):
            pairs.append((slug, note_stem))
    return pairs, first_note_stem


def _ticket_files(lane):
    """Any `00-ticket.md` or `*-00-ticket.md` under the lane's git-dir or docs/plans folders."""
    roots = []
    git_dir = _git_stdout(lane, "rev-parse", "--path-format=absolute", "--git-dir")
    if git_dir:
        roots.append(pathlib.Path(git_dir.strip()) / "claude-plans")
    roots.append(pathlib.Path(lane) / "docs" / "plans")

    tickets = []
    for root in roots:
        if not root.is_dir():
            continue
        for folder in sorted(root.iterdir()):
            if not folder.is_dir():
                continue
            exact = folder / plan_format.TICKET_FILE_NAME
            if exact.is_file():
                tickets.append(exact)
                continue
            tickets.extend(sorted(folder.glob(f"*-{plan_format.TICKET_FILE_NAME}")))
    return tickets


def _slugs_from_tickets(lane):
    slugs = []
    for ticket in _ticket_files(lane):
        try:
            lines = ticket.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for _line_no, source_value in plan_format.queue_source_lines(lines):
            path_word = source_value.split(" ", 1)[0]
            file_name = path_word.removeprefix(plan_format.QUEUE_SOURCE_PREFIX)
            if not file_name.endswith(".md"):
                continue
            slug = file_name[:-3]
            if SLUG_PATTERN.fullmatch(slug):
                slugs.append(slug)
    return slugs


def collect_landed_slugs(lane, base_sha, landed_commit):
    """Return deduplicated `[(slug, note_stem_or_None)]` from landed change notes and lane tickets."""
    note_pairs, first_note_stem = _slugs_from_change_notes(lane, base_sha, landed_commit)
    seen = set()
    ordered = []
    for slug, note_stem in note_pairs:
        if slug in seen:
            continue
        seen.add(slug)
        ordered.append((slug, note_stem))
    for slug in _slugs_from_tickets(lane):
        if slug in seen:
            continue
        seen.add(slug)
        ordered.append((slug, first_note_stem))
    return ordered


def _item_is_open(item_file):
    if not item_file.is_file():
        return False
    try:
        text = item_file.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    raw_status = script_utils.frontmatter_value(text, "status")
    if raw_status is None:
        return False
    try:
        status = json.loads(raw_status)
    except ValueError:
        return False
    return isinstance(status, str) and status not in CLOSED_STATUSES


def _close_one(agent_evals, build_queue, slug, outcome, short, prefix):
    command = [sys.executable, str(build_queue), "set", slug, "--status", "done", "--outcome", outcome]
    finished = subprocess.run(command, cwd=str(agent_evals), capture_output=True, text=True, check=False)
    if finished.returncode == 0:
        print(f"{prefix}closed queue/{slug}.md ({short})")
        return True
    detail = (finished.stderr or finished.stdout).strip().splitlines()
    reason = detail[-1] if detail else f"exit {finished.returncode}"
    rerun = shlex.join(["python3", str(build_queue), "set", slug, "--status", "done", "--outcome", outcome])
    print(f"{prefix}WARNING: could not close queue/{slug}.md ({reason}); run: {rerun}")
    return False


def close_landed_queue_items(lane, base_sha, landed_commit, base, prefix="", agent_evals=None):
    """Close every open agent-evals queue item named by the landed lane's change notes or ticket.
    Returns `(closed_slugs, failed_slugs)`."""
    evals_dir = pathlib.Path(agent_evals) if agent_evals is not None else script_utils.agent_evals_dir()
    build_queue = evals_dir / "bin" / "build_queue.py"
    if not build_queue.is_file():
        return [], []

    targets = collect_landed_slugs(lane, base_sha, landed_commit)
    if not targets:
        return [], []

    short = landed_commit[:9]
    closed = []
    failed = []
    for slug, note_stem in targets:
        item_file = evals_dir / "queue" / f"{slug}.md"
        if not _item_is_open(item_file):
            continue
        outcome = f"dotfiles {base} {short} ({note_stem})" if note_stem else f"dotfiles {base} {short}"
        if _close_one(evals_dir, build_queue, slug, outcome, short, prefix):
            closed.append(slug)
        else:
            failed.append(slug)
    return closed, failed
