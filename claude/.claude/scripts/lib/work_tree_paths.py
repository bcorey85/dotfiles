"""Locate the Git work tree containing a path that may no longer exist."""

import script_utils


def enclosing_work_tree(path):
    directory = script_utils.nearest_existing_folder(path)
    return script_utils.work_tree_top(directory)
