"""Input sizing, clean base-merge review scoping, and incremental plan-verifier scoping for verify-prep."""

import pathlib

import script_utils
import verify_common as vc

SLICE_LIMIT_BYTES = 25 * 1024


def format_size(num_bytes):
    """Human-readable byte size: `<N> B` under 1 KB, `<N.N> KB` at or above 1 KB."""
    if num_bytes < 1024:
        return f"{num_bytes} B"
    return f"{num_bytes / 1024:.1f} KB"


def collect_plan_files(ticket_path, plan_path, criteria_path, folder_mode):
    """Unique existing plan/ticket/criteria files in display order, plus sibling markdown files in folder mode."""
    seen = set()
    files = []
    for candidate in (ticket_path, plan_path, criteria_path):
        if not candidate:
            continue
        resolved = pathlib.Path(candidate).resolve()
        if resolved.is_file() and resolved not in seen:
            seen.add(resolved)
            files.append(resolved)
    if folder_mode and (ticket_path or plan_path):
        folder = pathlib.Path(ticket_path or plan_path).parent
        if folder.is_dir():
            for md_file in sorted(folder.glob("*.md")):
                resolved = md_file.resolve()
                if resolved.is_file() and resolved not in seen:
                    seen.add(resolved)
                    files.append(resolved)
    return files


def measure_inputs(top, merge_base, ticket_path, plan_path, criteria_path, folder_mode):
    """Byte sizes of each plan file and of `git diff <merge_base>`."""
    plan_files = collect_plan_files(ticket_path, plan_path, criteria_path, folder_mode)
    file_entries = [{"path": str(path), "bytes": path.stat().st_size} for path in plan_files]
    diff_stdout = vc.run(["git", "diff", merge_base], cwd=top, check=True).stdout
    return {"files": file_entries, "diffBytes": len(diff_stdout.encode("utf-8"))}


def input_size_lines(sizes, merge_base):
    """Prompt lines listing each plan file and the diff with its size and the slice-reading rule."""
    lines = [
        "input sizes (read any entry over 25 KB in slices, one file per call; never cat multiple files together):"
    ]
    for entry in sizes["files"]:
        suffix = " — read in slices" if entry["bytes"] > SLICE_LIMIT_BYTES else ""
        lines.append(f"- {entry['path']}: {format_size(entry['bytes'])}{suffix}")
    diff_bytes = sizes["diffBytes"]
    diff_suffix = " — read in slices" if diff_bytes > SLICE_LIMIT_BYTES else ""
    lines.append(f"- diff (`git diff {merge_base}`): {format_size(diff_bytes)}{diff_suffix}")
    return lines


def _diff_name_only(top, start_ref, end_ref):
    done = vc.run(["git", "diff", "--name-only", start_ref, end_ref], cwd=top)
    if done.returncode != 0:
        return None
    return sorted({line.strip() for line in done.stdout.splitlines() if line.strip()})


def clean_base_merge_scope(top, head, base_ref, diff, earlier_context):
    """Scoped review metadata when HEAD differs from the reviewed commit only by a clean merge of `base_ref`.
    Returns None when the merge had a conflict, HEAD holds any other new commit, or the working tree is dirty."""
    prev_head = earlier_context.get(vc.REVIEW_LOGGED_HEAD)
    prev_base = earlier_context.get(vc.REVIEW_LOGGED_BASE)
    if not prev_head or not prev_base or prev_head == head:
        return None
    if diff["uncommitted"] or diff["untracked"]:
        return None

    parents_done = vc.run(["git", "rev-list", "--parents", "-n", "1", head], cwd=top)
    if parents_done.returncode != 0:
        return None
    parts = parents_done.stdout.strip().split()
    if len(parts) != 3:
        return None
    _, parent1, parent2 = parts
    if parent1 != prev_head:
        return None

    on_base = vc.run(["git", "merge-base", "--is-ancestor", parent2, base_ref], cwd=top)
    after_prev = vc.run(["git", "merge-base", "--is-ancestor", prev_base, parent2], cwd=top)
    if on_base.returncode != 0 or after_prev.returncode != 0:
        return None

    merge_tree = vc.run(["git", "merge-tree", "--write-tree", parent1, parent2], cwd=top)
    if merge_tree.returncode != 0:
        return None
    head_tree = vc.run(["git", "rev-parse", f"{head}^{{tree}}"], cwd=top)
    if head_tree.returncode != 0:
        return None
    computed_tree = merge_tree.stdout.splitlines()[0].strip() if merge_tree.stdout.strip() else ""
    if computed_tree != head_tree.stdout.strip():
        return None

    branch_files = _diff_name_only(top, prev_base, parent1)
    merge_files = _diff_name_only(top, prev_base, parent2)
    if branch_files is None or merge_files is None:
        return None
    both_sides = sorted(set(branch_files) & set(merge_files))
    return {
        "prevHead": prev_head,
        "prevBase": prev_base,
        "mergeParent": parent2,
        "bothSides": both_sides,
        "mergeFiles": merge_files,
        "branchFiles": branch_files,
    }


def _norm_rel(top, raw_path):
    if not raw_path:
        return ""
    candidate = pathlib.Path(raw_path)
    if candidate.is_absolute():
        rel = script_utils.repo_relative(top, candidate)
        return rel or str(candidate)
    return pathlib.PurePosixPath(raw_path.replace("\\", "/")).as_posix().lstrip("./")


def _row_matches_label(item_text, label):
    stripped = item_text.strip()
    return stripped == label or stripped.startswith(f"{label}:") or stripped.startswith(f"{label} ")


def incremental_verifier_scope(top, head, diff, criteria, earlier_context, plan_file_paths):
    """Narrowed verifier payload data when every file changed since the last logged verify maps to cited criterion rows.
    Returns None when no prior verify exists, a plan/criteria file changed, or any changed file cannot be mapped."""
    verified_head = earlier_context.get(vc.VERIFIED_HEAD)
    verified_rows = earlier_context.get(vc.VERIFIED_ROWS)
    if not verified_head or not isinstance(verified_rows, list) or not verified_rows:
        return None

    is_anc = vc.run(["git", "merge-base", "--is-ancestor", verified_head, head], cwd=top)
    if is_anc.returncode != 0:
        return None

    diff_done = vc.run(["git", "diff", "--name-only", verified_head], cwd=top)
    if diff_done.returncode != 0:
        return None
    raw_changed = {line.strip() for line in diff_done.stdout.splitlines() if line.strip()} | set(diff["untracked"])
    changed = sorted(
        path for path in raw_changed
        if not any(path.startswith(prefix) for prefix in vc.REVIEW_NEUTRAL_FOLDERS)
    )
    if not changed:
        return None

    plan_rels = {_norm_rel(top, path) for path in plan_file_paths}
    if any(path in plan_rels for path in changed):
        return None

    cited_files = {_norm_rel(top, row.get("file", "")) for row in verified_rows if row.get("file")}
    if any(path not in cited_files for path in changed):
        return None

    changed_set = set(changed)
    affected_rows = []
    carried_over = []
    for row in verified_rows:
        row_file = _norm_rel(top, row.get("file", ""))
        if row.get("verdict") != "done" or row_file in changed_set:
            affected_rows.append(row)
        else:
            carried_over.append(row)
    if not affected_rows or not carried_over:
        return None

    affected_lines = []
    for ticket_line in criteria["ticketLines"]:
        label = ticket_line.split(":", 1)[0].strip()
        if any(_row_matches_label(row.get("item", ""), label) for row in affected_rows):
            affected_lines.append(ticket_line)
    if not affected_lines:
        return None

    return {
        "verifiedHead": verified_head,
        "changedFiles": changed,
        "affectedLines": affected_lines,
        "carriedOver": carried_over,
    }
