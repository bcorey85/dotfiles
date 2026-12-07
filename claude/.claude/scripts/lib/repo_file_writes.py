"""The files a Bash command writes inside its git work tree: output redirects, a heredoc's `> file` and `tee` files."""
import os

import bash_ast
import script_utils
import shell_directory

_HOME_PREFIXES = ("~/", "$HOME/", "${HOME}/")


def _target_path(write):
    # The absolute path of the write, or None when its target, or the folder of a relative target, cannot be read.
    raw_target = write.raw_target
    for prefix in _HOME_PREFIXES:
        if raw_target.startswith(prefix):
            return os.path.realpath(os.path.join(os.path.expanduser("~"), raw_target[len(prefix):]))
    if shell_directory.UNREAD_FOLDER.search(raw_target):
        return None
    if not os.path.isabs(write.target) and bash_ast.UNREAD_DIRECTORY in write.directory:
        return None
    return os.path.realpath(os.path.join(write.directory, write.target))


def repo_file_writes(command, cwd):
    """The work-tree-relative paths `command`, run in cwd, writes through a redirect or `tee`. A path inside the git
    directory, outside the work tree, or under an expansion is left out; outside a work tree the list is empty."""
    writes = bash_ast.ast_file_writes(command, cwd) or []
    target_paths = [path for path in map(_target_path, writes) if path]
    if not target_paths:
        return []
    top = script_utils.work_tree_top(cwd)
    if top is None:
        return []
    git_dir = os.path.join(top, ".git")
    inside = []
    for path in target_paths:
        if path == top or not script_utils.path_is_under(path, top) or script_utils.path_is_under(path, git_dir):
            continue
        inside.append(os.path.relpath(path, top))
    return list(dict.fromkeys(inside))
