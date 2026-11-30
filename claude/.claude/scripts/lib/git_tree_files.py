"""Reading the files of one git commit without a checkout: the file list, the blobs, a copy on disk, and a word search.

Every call runs git with `GIT_NO_LAZY_FETCH=1` and a 60 second limit, and raises `GitTreeError` on any failure."""
import os
import pathlib
from typing import NamedTuple

import script_utils

TIMEOUT_SECONDS = 60
REGULAR_MODES = ("100644", "100755")


class GitTreeError(Exception):
    pass


class TreeFile(NamedTuple):
    mode: str
    oid: str
    path: str


def run_tree_git(repo_dir, args, stdin=None, ok_codes=(0,)):
    env = dict(os.environ, GIT_NO_LAZY_FETCH="1")
    return script_utils.run_or_raise(["git", "-C", str(repo_dir), *args], GitTreeError, check=True, ok_codes=ok_codes,
                                     timeout=TIMEOUT_SECONDS, as_bytes=True, stdin=stdin, env=env)


def list_files(repo_dir, commit):
    """Every blob, symlink and submodule entry of the commit's tree, in tree order."""
    finished = run_tree_git(repo_dir, ["ls-tree", "-r", "-z", "--full-tree", commit])
    files = []
    for entry in finished.stdout.split(b"\0"):
        if not entry:
            continue
        head, tab, raw_path = entry.partition(b"\t")
        fields = head.decode("ascii", "replace").split(" ")
        if not tab or len(fields) != 3:
            raise GitTreeError(f"git ls-tree gave an entry that is not `<mode> <type> <oid>\\t<path>`: {entry[:80]!r}")
        mode, _, oid = fields
        path = os.fsdecode(raw_path)
        files.append(TreeFile(mode=mode, oid=oid, path=path))
    return files


def read_blobs(repo_dir, oids):
    """{oid: bytes} for the blobs. Empty `oids` runs no git; a missing object or a bad frame raises."""
    if not oids:
        return {}

    stdin = ("\n".join(oids) + "\n").encode()
    data = run_tree_git(repo_dir, ["cat-file", "--batch"], stdin=stdin).stdout
    blobs = {}
    position = 0
    for oid in oids:
        newline = data.find(b"\n", position)
        header = data[position:newline].decode("ascii", "replace").split(" ") if newline >= 0 else []
        if len(header) != 3 or header[0] != oid or header[1] != "blob" or not header[2].isdigit():
            raise GitTreeError(f"git cat-file did not give a blob for {oid}: {header!r}")
        size = int(header[2])
        body_end = newline + 1 + size
        if data[body_end:body_end + 1] != b"\n":
            raise GitTreeError(f"git cat-file gave a bad frame for {oid}")
        blobs[oid] = data[newline + 1:body_end]
        position = body_end + 1
    return blobs


def _is_safe_path(path):
    if path.startswith("/"):
        return False
    return all(part not in ("", ".", "..") and part.casefold() != ".git" for part in path.split("/"))


def write_copy(root, files, folder):
    """Write the regular files (modes 100644 and 100755) of `files`, read from the repo at `root`, under `folder`,
    skipping symlinks, submodules and any unsafe path, and make an empty `.git` folder there."""
    wanted = [item for item in files if item.mode in REGULAR_MODES and _is_safe_path(item.path)]
    unique_oids = sorted({item.oid for item in wanted})
    blobs = read_blobs(root, unique_oids)
    target_root = pathlib.Path(folder)
    try:
        (target_root / ".git").mkdir(parents=True, exist_ok=True)
        for item in wanted:
            target = target_root / item.path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(blobs[item.oid])
            target.chmod(0o755 if item.mode == "100755" else 0o644)
    except OSError as error:
        raise GitTreeError(f"cannot write the copy under {folder}: {error}") from error


def files_naming(repo_dir, commit, word):
    """The sorted paths of the commit's text files, outside `docs/`, that hold `word` as a whole word."""
    argv = ["grep", "--no-color", "--no-recurse-submodules", "-lzwF", "-I", "-e", word]
    argv += [commit, "--", ".", ":(exclude)docs/"]
    finished = run_tree_git(repo_dir, argv, ok_codes=(0, 1))
    error_text = finished.stderr.strip()
    if error_text:
        raise GitTreeError(f"git grep printed an error, so its answer may be partial: {error_text}")
    paths = []
    for entry in finished.stdout.split(b"\0"):
        if not entry:
            continue
        _, _, raw_path = entry.partition(b":")
        paths.append(os.fsdecode(raw_path))
    return sorted(paths)
