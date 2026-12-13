"""direct_edit_repo.py: whether a repo's CLAUDE.md declares it a "direct-edit repo".
Owner of that reading. Import it; never read the declaration another way."""

import script_utils


def is_direct_edit_repo(directory):
    root = script_utils.repo_root(directory)
    if root is None:
        return False
    try:
        with open(root / "CLAUDE.md", "rb") as handle:
            return b"direct-edit repo" in handle.read().lower()
    except OSError:
        return False
