"""The files a Bash command writes inside its git work tree, as `bash_ast_file_writes.ast_file_writes` reads
them."""
import os

import bash_ast_file_writes
import script_utils
import shell_directory
from bash_ast_walk import UNREAD_DIRECTORY

_HOME_PREFIXES = ("~/", "$HOME/", "${HOME}/")


def _target_path(write):
    # The absolute path of the write, or None when its target, or the folder of a relative target, cannot be read. A
    # copy into a folder writes the source's name inside it.
    path = _named_path(write)
    if path is None or not write.source_name:
        return path
    if write.target.endswith("/") or os.path.isdir(path):
        return os.path.join(path, write.source_name)
    return path


def _named_path(write):
    raw_target = write.raw_target
    for prefix in _HOME_PREFIXES:
        if raw_target.startswith(prefix):
            return os.path.realpath(os.path.join(os.path.expanduser("~"), raw_target[len(prefix):]))
    if shell_directory.UNREAD_FOLDER.search(raw_target):
        return None
    if not os.path.isabs(write.target) and UNREAD_DIRECTORY in write.directory:
        return None
    return os.path.realpath(os.path.join(write.directory, write.target))


def repo_file_writes(command, cwd):
    """The work-tree-relative paths `command`, run in cwd, writes (see `bash_ast_file_writes.ast_file_writes`). A path
    inside the git directory, outside the work tree, or under an expansion is left out; outside a work tree the list
    is empty."""
    writes = bash_ast_file_writes.ast_file_writes(command, cwd) or []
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
