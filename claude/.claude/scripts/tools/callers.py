"""Usage: callers.py [--root DIR]... [--repo DIR] <path-or-name> [...]
       callers.py --staged

Lists every reference to each named script across the toolkit repos, so a cut never rests on a hand search.

A script is named by its path or by its name (`sweep_pairs`, `herdr-wake-limited`). A hit is any line that holds
the name's stem in either spelling (underscores or hyphens), with no letter, digit, `_` or `-` on either side. The
search reads hidden folders and follows each repo's .gitignore. It skips .git, *.jsonl, the file itself, and these
folders at a repo's top: archive/, *-sealed/, ledger/, findings/, proposals/, docs/research/, docs/changes/notes/,
docs/plans/.

Each hit is `live`, or `removable-with-it` when the file is itself one of the named scripts, or is a test named for
one (test_<stem>, <stem>_test, <stem>.test, <stem>.spec) that imports no other script from that script's folder.

Roots: ~/agent-evals, ~/dotfiles and ~/agent-ledger-dev, or the CALLERS_ROOTS list (colon-separated), or each
--root. --repo DIR searches DIR in place of the root that shares its first commit, or adds it when none does.

--staged checks the commit staged in the current repo: every deleted script (.py, .sh or no suffix under
claude/.claude/scripts/, claude/.claude/skills/*/scripts/ or any bin/) not re-added under the same file name, with
the repo itself as --repo. It is the pre-commit check.

Exit: 0 no live caller, 1 a live caller, 2 a usage error or a failed search.
"""
import argparse
import ast
import dataclasses
import os
import pathlib
import re
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "lib"))
from script_core import git_output

EXIT_NO_LIVE_CALLER = 0
EXIT_LIVE_CALLER = 1
EXIT_ERROR = 2
LIVE = "live"
REMOVABLE = "removable-with-it"
DEFAULT_ROOTS = ("~/agent-evals", "~/dotfiles", "~/agent-ledger-dev")
EXCLUDE_GLOBS = ("!.git", "!*.jsonl", "!/archive/", "!/*-sealed/", "!/ledger/", "!/findings/", "!/proposals/",
                 "!/docs/research/", "!/docs/changes/notes/", "!/docs/plans/")
SCRIPT_SUFFIXES = (".py", ".sh")
SCRIPT_DIR_RE = re.compile(r"^claude/\.claude/(scripts|skills/[^/]+/scripts)/|(^|/)bin/")
TEST_AFFIXES_RE = re.compile(r"^test[_-]|[_-]test$")
TEST_INFIX_RE = re.compile(r"\.(test|spec)\.")
SNIPPET_CHARS = 160


class SearchError(Exception):
    """rg or git could not give its answer."""


@dataclasses.dataclass(frozen=True)
class Target:
    stem: str
    path: pathlib.Path | None


@dataclasses.dataclass(frozen=True)
class Hit:
    path: pathlib.Path
    line: int
    text: str
    mark: str


def spelling_key(name):
    return name.replace("-", "_")


def file_stem(name):
    """The name without its .py or .sh suffix."""
    for suffix in SCRIPT_SUFFIXES:
        if name.endswith(suffix):
            return name[: -len(suffix)]
    return name


def target_of(argument):
    if "/" in argument:
        path = pathlib.Path(argument).expanduser().absolute()
        return Target(file_stem(path.name), path)
    return Target(file_stem(argument), None)


def stem_pattern(stem):
    spelled = "[_-]".join(re.escape(part) for part in re.split(r"[_-]", stem))
    return f"(^|[^A-Za-z0-9_-]){spelled}([^A-Za-z0-9_-]|$)"


def run_search_command(command, cwd):
    try:
        return subprocess.run(command, cwd=cwd, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    except OSError as error:
        raise SearchError(f"cannot run {command[0]}: {error}") from error


def first_commits(root):
    """The root commits of the repo at root, or an empty set when root is no git repo."""
    listing = git_output(root, "rev-list", "--max-parents=0", "HEAD")
    if listing is None:
        return frozenset()
    return frozenset(listing.split())


def search_roots(roots, repo):
    """The roots that exist, with repo in place of the root that shares its first commit."""
    existing = []
    for root in roots:
        if root.is_dir():
            existing.append(root)
            continue
        print(f"callers: {root} not found; not searched", file=sys.stderr)
    if repo is None:
        return existing
    repo_commits = first_commits(repo)
    kept = [root for root in existing if root.resolve() != repo.resolve()
            and not (repo_commits and first_commits(root) & repo_commits)]
    return [repo, *kept]


def is_self(path, target):
    if target.path is not None:
        return path == target.path
    return spelling_key(file_stem(path.name)) == spelling_key(target.stem)


def subject_stem(name):
    """The script a test file is named for (test_x.py -> x), or None when the name is no test name."""
    base = name.split(".", 1)[0]
    if TEST_INFIX_RE.search(name):
        return spelling_key(base)
    stripped = TEST_AFFIXES_RE.sub("", base)
    if stripped == base:
        return None
    return spelling_key(stripped)


def imported_modules(path):
    """The top-level module names a Python file imports, or None when it does not parse."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, SyntaxError, ValueError):
        return None
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            names.add(node.module.split(".")[0])
    return names


def script_folder(test_path, target):
    """The folder that holds the target script: its path's parent, or the test's folder when the script sits there."""
    if target.path is not None:
        return target.path.parent
    for suffix in (*SCRIPT_SUFFIXES, ""):
        if (test_path.parent / f"{target.stem}{suffix}").is_file():
            return test_path.parent
    return None


def tests_another_script(test_path, target, named):
    """Whether a Python test also imports a script from the target's folder that is not one of the named ones."""
    if test_path.suffix != ".py":
        return False
    folder = script_folder(test_path, target)
    if folder is None:
        return False
    modules = imported_modules(test_path)
    if modules is None:
        return True
    return any((folder / f"{module}.py").is_file() for module in modules if spelling_key(module) not in named)


def mark_of(path, targets):
    """removable-with-it for one of the named scripts, or a test named for one that tests no other script."""
    if any(is_self(path, target) for target in targets):
        return REMOVABLE
    named = {spelling_key(target.stem) for target in targets}
    subject = subject_stem(path.name)
    subject_targets = [target for target in targets if spelling_key(target.stem) == subject]
    if not subject_targets:
        return LIVE
    if tests_another_script(path, subject_targets[0], named):
        return LIVE
    return REMOVABLE


def rg_lines(pattern, root):
    command = ["rg", "--no-config", "--hidden", "--no-heading", "--with-filename", "--line-number", "--color=never",
               "-e", pattern]
    for glob in EXCLUDE_GLOBS:
        command += ["--glob", glob]
    finished = run_search_command(command, root)
    if finished.returncode == 1:
        return []
    if finished.returncode != 0:
        raise SearchError(f"rg failed in {root}: {finished.stderr.strip()}")
    return finished.stdout.splitlines()


def hits_for(target, targets, roots):
    hits = []
    pattern = stem_pattern(target.stem)
    for root in roots:
        for line in rg_lines(pattern, root):
            relative, number, text = line.split(":", 2)
            path = (root / relative).absolute()
            if is_self(path, target):
                continue
            hits.append(Hit(path, int(number), text.strip()[:SNIPPET_CHARS], mark_of(path, targets)))
    return hits


def print_callers(targets, roots):
    """Print each target's hits; return whether any is live."""
    any_live = False
    for target in targets:
        hits = hits_for(target, targets, roots)
        live_count = sum(hit.mark == LIVE for hit in hits)
        any_live = any_live or live_count > 0
        print(f"{target.path or target.stem}: {live_count} live, {len(hits) - live_count} {REMOVABLE}")
        for hit in hits:
            print(f"  {hit.mark:<17} {hit.path}:{hit.line}: {hit.text}")
    return any_live


def configured_roots(flag_roots):
    if flag_roots:
        return [pathlib.Path(root).expanduser().absolute() for root in flag_roots]
    listed = os.environ.get("CALLERS_ROOTS")
    names = listed.split(":") if listed else DEFAULT_ROOTS
    return [pathlib.Path(name).expanduser().absolute() for name in names if name]


def required_git_output(cwd, *args):
    listing = git_output(cwd, *args)
    if listing is None:
        raise SearchError(f"git {' '.join(args)} failed in {cwd}")
    return listing


def is_gated_script_path(relative):
    name = relative.rsplit("/", 1)[-1]
    if name == "__init__.py" or not SCRIPT_DIR_RE.search(relative):
        return False
    return name.endswith(SCRIPT_SUFFIXES) or "." not in name


def staged_deleted_scripts(repo):
    """The scripts the staged commit deletes, leaving out a move that keeps the file name."""
    listing = required_git_output(repo, "diff", "--cached", "--name-status", "-z", "--no-renames")
    fields = listing.removesuffix("\0").split("\0") if listing else []
    changes = list(zip(fields[0::2], fields[1::2], strict=True))
    added_names = {path.rsplit("/", 1)[-1] for status, path in changes if status == "A"}
    return [repo / path for status, path in changes
            if status == "D" and is_gated_script_path(path) and path.rsplit("/", 1)[-1] not in added_names]


def check_staged(roots):
    repo = pathlib.Path(required_git_output(pathlib.Path.cwd(), "rev-parse", "--show-toplevel"))
    deleted = staged_deleted_scripts(repo)
    if not deleted:
        return EXIT_NO_LIVE_CALLER
    targets = [Target(file_stem(path.name), path) for path in deleted]
    if not print_callers(targets, search_roots(roots, repo)):
        return EXIT_NO_LIVE_CALLER
    print("callers: refused: this commit deletes a script that a live caller above still names. Remove or update "
          "each live caller in this commit, or keep the script.", file=sys.stderr)
    return EXIT_LIVE_CALLER


def parsed_arguments(argv):
    usage = (__doc__ or "").split("\n\n", 1)[0].removeprefix("Usage: ")
    parser = argparse.ArgumentParser(usage=usage)
    parser.add_argument("scripts", nargs="*")
    parser.add_argument("--root", action="append", default=[])
    parser.add_argument("--repo")
    parser.add_argument("--staged", action="store_true")
    args = parser.parse_args(argv)
    if args.staged == bool(args.scripts):
        parser.error("name one or more scripts, or pass --staged alone")
    return args


def main(argv):
    args = parsed_arguments(argv)
    roots = configured_roots(args.root)
    try:
        if args.staged:
            return check_staged(roots)
        repo = pathlib.Path(args.repo).expanduser().absolute() if args.repo else None
        targets = [target_of(argument) for argument in args.scripts]
        found = search_roots(roots, repo)
        if not found:
            print("callers: no root to search", file=sys.stderr)
            return EXIT_ERROR
        return EXIT_LIVE_CALLER if print_callers(targets, found) else EXIT_NO_LIVE_CALLER
    except SearchError as error:
        print(f"callers: {error}", file=sys.stderr)
        return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
