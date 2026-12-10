"""Resolve the checkout that owns a plan."""

import pathlib

import script_utils

CLAUDE_PLANS_DIR = "claude-plans"


def repo_root_for_plan(plan):
    """The work-tree root for `plan`, whether `plan` sits inside the work tree or under `<git dir>/claude-plans/` of
    a plain repo or a linked worktree. None when no git work tree owns it."""
    top = script_utils.repo_root(plan.parent)
    if top is not None:
        return top.resolve()
    for ancestor in plan.parents:
        if ancestor.name != CLAUDE_PLANS_DIR:
            continue
        git_dir = ancestor.parent
        gitdir_file = git_dir / "gitdir"
        if gitdir_file.is_file():
            linked_git_file = pathlib.Path(gitdir_file.read_text().strip())
            if not linked_git_file.is_absolute():
                linked_git_file = (git_dir / linked_git_file).resolve()
            worktree_top = script_utils.repo_root(linked_git_file.parent)
            if worktree_top is not None:
                return worktree_top.resolve()
        if git_dir.name == ".git":
            plain_top = script_utils.repo_root(git_dir.parent)
            if plain_top is not None:
                return plain_top.resolve()
    return None
