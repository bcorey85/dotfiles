"""Helpers for verify-prep: file/diff size guidance, clean-base-merge review scoping, and incremental verify scoping."""
import pathlib
import re

import verify_common as vc

OUTPUT_LIMIT_BYTES = 30 * 1024
FILE_TOKEN = re.compile(
    r"(?<![\w/.-])([A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)+|[A-Za-z0-9_-]+\.[A-Za-z0-9]{1,8})(?![\w/.-])"
)


def format_kb(byte_count):
    return f"{byte_count / 1024:.1f} KB"


def size_guidance_lines(context):
    """Lines naming the size of each plan/ticket/criteria file and the diff, plus slice-reading guidance."""
    parts = []
    for label, key in (("ticket", "ticket"), ("plan", "plan"), ("criteria", "criteriaPath")):
        path_value = context.get(key)
        if not path_value:
            continue
        file_path = pathlib.Path(path_value)
        if file_path.is_file():
            parts.append(f"{label} {format_kb(file_path.stat().st_size)}")
    diff_bytes = context.get("diff", {}).get("diffBytes", 0)
    parts.append(f"diff {format_kb(diff_bytes)}")
    return [
        f"  sizes: {', '.join(parts)}",
        "  read any file or diff over 30 KB in slices (one file per call, using offset/limit or per-file git diff) "
        "so nothing is truncated and printed twice.",
    ]


def _diff_name_set(top, left, right=None):
    argv = ["git", "diff", "--name-only", left] if right is None else ["git", "diff", "--name-only", left, right]
    done = vc.run(argv, cwd=top)
    if done.returncode != 0:
        return None
    return {line.strip() for line in done.stdout.splitlines() if line.strip()}


def clean_base_merge_scope(top, reviewed_head, head, base_ref):
    """When `head` differs from `reviewed_head` solely by a clean (conflict-free) merge of `base_ref`, return
    {"reviewedHead", "overlap", "mergeChanged"}; otherwise None."""
    if not reviewed_head or not head or reviewed_head == head:
        return None
    parents_run = vc.run(["git", "rev-list", "--parents", "-n", "1", head], cwd=top)
    if parents_run.returncode != 0:
        return None
    parents = parents_run.stdout.strip().split()
    if len(parents) != 3 or parents[1] != reviewed_head:
        return None
    parent_branch, parent_base = parents[1], parents[2]
    if vc.run(["git", "merge-base", "--is-ancestor", parent_base, base_ref], cwd=top).returncode != 0:
        return None

    # Confirm the merge had no conflict edits: git merge-tree --write-tree reproduces HEAD^{tree} exactly.
    tree_run = vc.run(["git", "merge-tree", "--write-tree", parent_branch, parent_base], cwd=top)
    head_tree_run = vc.run(["git", "rev-parse", f"{head}^{{tree}}"], cwd=top)
    if tree_run.returncode != 0 or head_tree_run.returncode != 0:
        return None
    merged_tree = tree_run.stdout.splitlines()[0].strip() if tree_run.stdout.strip() else ""
    if merged_tree != head_tree_run.stdout.strip():
        return None

    old_base_run = vc.run(["git", "merge-base", parent_branch, parent_base], cwd=top)
    if old_base_run.returncode != 0:
        return None
    old_base = old_base_run.stdout.strip()
    branch_files = _diff_name_set(top, old_base, parent_branch)
    base_files = _diff_name_set(top, old_base, parent_base)
    if branch_files is None or base_files is None:
        return None
    return {
        "reviewedHead": reviewed_head,
        "overlap": sorted(branch_files & base_files),
        "mergeChanged": sorted(base_files),
    }


def scoped_merge_review_prompt(merge_scope):
    """Narrowed branch-wide review prompt for a clean merge of the base."""
    overlap = ", ".join(merge_scope["overlap"]) if merge_scope["overlap"] else "none"
    merge_changed = ", ".join(merge_scope["mergeChanged"]) if merge_scope["mergeChanged"] else "none"
    return (
        f"Scoped post-merge peer review, report only: the branch was reviewed at {merge_scope['reviewedHead'][:10]} "
        "and HEAD differs only by a clean merge of the base. Review ONLY the files both sides changed "
        f"({overlap}) and this branch's callers of code the merge changed ({merge_changed}). "
        "Label each finding blocker/ask/fix/nit, with file:line, a concrete failure scenario and a proposed change; "
        "each blocker states its firing precondition and reproduction. Do not edit files."
    )


def _cited_paths(row, top):
    """Repo-relative file paths cited in a verify row's evidence or item text."""
    text = f"{row.get('evidence', '')} {row.get('item', '')}"
    found = set()
    for match in FILE_TOKEN.finditer(text):
        token = match.group(1).strip("`'\",:;()")
        if (top / token).exists():
            found.add(token)
    return found


def _matching_row(ticket_line, rows):
    """Find the prior verify row matching `ticket_line` (`<label>: <text>`)."""
    label = ticket_line.split(":", 1)[0].strip()
    for row in rows:
        item = str(row.get("item", "")).strip()
        if item in (ticket_line, label) or item.startswith(f"{label}:") or item.startswith(f"{label} "):
            return row
    return None


def narrow_verifier_criteria(top, head, ticket_lines, last_verify, untracked):
    """When a previous verify logged passing rows with cited files and only a subset of files changed since then,
    return {"sha", "regrade", "carryOver", "changed"}; return None when the full payload must run."""
    if not last_verify or not ticket_lines:
        return None
    last_head = last_verify.get("head")
    last_rows = last_verify.get("rows")
    if not last_head or not isinstance(last_rows, list) or not last_rows or last_head == head:
        return None
    changed = _diff_name_set(top, last_head)
    if changed is None:
        return None
    changed = changed | set(untracked)
    if not changed:
        return None

    regrade = []
    carry_over = []
    for line in ticket_lines:
        row = _matching_row(line, last_rows)
        if row is None or row.get("verdict") != "done":
            regrade.append(line)
            continue
        cited = _cited_paths(row, top)
        if not cited or (cited & changed):
            regrade.append(line)
        else:
            carry_over.append(line)
    if not carry_over:
        return None
    return {"sha": last_head, "regrade": regrade, "carryOver": carry_over, "changed": sorted(changed)}
