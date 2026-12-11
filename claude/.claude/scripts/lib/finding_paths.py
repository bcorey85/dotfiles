"""finding_paths.py: matching repo-relative paths inside review findings and prose."""

import pathlib
import re

from script_core import PATH_CHARS, PATH_NAME_CHARS

# What stands before and after a repo-relative path that a finding or note holds as a whole token: no longer path
# around it (`pkg/app.py`, `app.py/x`, `app.pyc`), but a sentence's closing dot may follow (`edit app.py.`).
# Path characters include `$`, `+` and `@` on both sides.
PATH_TOKEN_START = rf"(?<![{PATH_CHARS}/])"
PATH_TOKEN_END = rf"(?![{PATH_NAME_CHARS}/]|\.\w)"
CURRENT_FOLDER_PREFIX = re.compile(rf"{PATH_TOKEN_START}\./")


def names_path(path, text, as_token=False):
    """True when `text` holds `path` as a whole path: not the start or the middle of a longer name (`/x/app-v2`).
    With `as_token`, the boundaries are PATH_TOKEN_START and PATH_TOKEN_END, for a repo-relative path in prose."""
    if as_token:
        return re.search(f"{PATH_TOKEN_START}{re.escape(path)}{PATH_TOKEN_END}", text) is not None
    return re.search(rf"(?<![{PATH_CHARS}]){re.escape(path)}(?![{PATH_CHARS}])", text) is not None


def texts_relative_to(finding_texts, root):
    """The finding texts with each `root/` prefix and each leading `./` cut out, so a path under `root` or written
    `./lib/x.py` reads as its repo-relative path."""
    root_prefix = f"{root}/"
    return [CURRENT_FOLDER_PREFIX.sub("", text.replace(root_prefix, "")) for text in finding_texts]


def texts_name_path(finding_texts, path, root):
    """Whether one of the finding texts holds `path` as a whole token. A path under `root` counts as `path`."""
    relative_texts = texts_relative_to(finding_texts, root)
    return any(names_path(path, text, as_token=True) for text in relative_texts)


def path_has_tail(path, tail):
    """True when `path` is `tail` or ends with `/` and `tail`."""
    return bool(tail) and (path == tail or path.endswith(f"/{tail}"))


def path_in_repo(path, repo):
    """`path` relative to `repo` when it is absolute and sits under it, else unchanged."""
    if not path or not pathlib.PurePath(path).is_absolute():
        return path
    try:
        return pathlib.PurePath(path).relative_to(repo).as_posix()
    except ValueError:
        return path


def matching_repo_path(path, targets, repo):
    """The path in `targets` that `path` names (exact when `path` is a file in `repo`, else the sole tail match),
    None when none matches."""
    rel = path_in_repo(path, repo)
    if bool(rel) and (pathlib.Path(repo) / rel).is_file():
        return rel if rel in targets else None
    matches = [target for target in sorted(targets) if path_has_tail(target, rel)]
    return matches[0] if len(matches) == 1 else None


def texts_name_path_by_suffix(finding_texts, path, root, known_paths):
    """Whether one of the finding texts holds a proper trailing part of `path` (`x.py` for `lib/x.py`) that has a `/` or
    a `.` in it, as a whole token, and `path` is the only one of `known_paths` that ends with that part. A part that
    two known paths end with names neither."""
    parts = path.split("/")
    for start in range(1, len(parts)):
        suffix = "/".join(parts[start:])
        if "/" not in suffix and "." not in suffix:
            continue
        if not texts_name_path(finding_texts, suffix, root):
            continue
        owners = [known for known in known_paths if path_has_tail(known, suffix)]
        if owners == [path]:
            return True
    return False


def named_repo_files(finding_texts, root, known_paths):
    """The `known_paths` that `texts_name_repo_file` finds in the texts. Only a path whose file name occurs in them is
    matched, which keeps the cost low in a large repo."""
    joined_text = "\n".join(texts_relative_to(finding_texts, root))
    candidates = [path for path in known_paths if path.rsplit("/", 1)[-1] in joined_text]
    return {path for path in candidates if texts_name_repo_file(finding_texts, path, root, known_paths)}


def texts_name_repo_file(finding_texts, path, root, known_paths):
    """Whether the finding texts name `path`: in full, with a `./` prefix, or by a trailing part of it that no other of
    `known_paths` ends with."""
    if texts_name_path(finding_texts, path, root):
        return True
    return texts_name_path_by_suffix(finding_texts, path, root, known_paths)
