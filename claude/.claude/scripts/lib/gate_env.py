"""The environment variables a repo's gate commands need: the plans' `NAME=value` words and the ones a personal
per-repo file lists. `repo_check_env` owns the environment the coder gate, full_check.py, criteria_dry_run.py and
gate_commands.py run a repo's check commands in: those variables, then `check_env` (the pyenv pin and pnpm PATH).
The linters of lib/format_files.py run in the caller's own environment.

The personal file is `~/.claude/gate-env.json` (the file `CLAUDE_GATE_ENV_FILE` names instead, when set), shaped
{"<repo name>": ["NAME=value", ...]}. It lives in the home folder, so a company repo gets no toolkit file. Plan text is
read through plan_format; this module reads and checks the personal file and merges it under the plans' assignments.
"""
import json
import os
import pathlib
import shutil

import plan_format
import script_utils

PERSONAL_GATE_ENV_FILE = pathlib.Path("~/.claude/gate-env.json")
PERSONAL_GATE_ENV_VAR = "CLAUDE_GATE_ENV_FILE"
PYTHON_VERSION_FILE = ".python-version"
NODE_MANIFEST_NAMES = ("pnpm-lock.yaml", "pnpm-workspace.yaml", "package.json")


def main_checkout_pin(repo):
    """The `.python-version` file of the repo's main checkout, or None when git cannot say or the main checkout has
    none. Read only when the repo has no pin of its own, as a linked worktree has when the file is gitignored and not
    linked."""
    main_dir = script_utils.main_checkout_dir(repo)
    if main_dir is None or main_dir.is_bare:
        return None

    pin_file = main_dir.folder / PYTHON_VERSION_FILE
    if not pin_file.is_file():
        return None
    return pin_file


def own_pin_exists(repo):
    """Whether `repo` or a folder above it, up to the top of its work tree, has a `.python-version`: the pyenv
    walk from a subfolder, cut off at the top of the work tree."""
    start = pathlib.Path(repo).resolve()
    top = (script_utils.repo_root(repo) or start).resolve()
    return script_utils.nearest_file_upward(start, PYTHON_VERSION_FILE, top) is not None


def has_node_manifest(repo):
    """Whether `repo` (walking up to its work-tree top, or in an immediate subfolder such as `frontend/`) holds a
    package.json, pnpm-lock.yaml or pnpm-workspace.yaml."""
    start = pathlib.Path(repo).resolve()
    top = (script_utils.repo_root(repo) or start).resolve()
    for name in NODE_MANIFEST_NAMES:
        if script_utils.nearest_file_upward(start, name, top) is not None:
            return True
    if not start.is_dir():
        return False
    for child in start.iterdir():
        if not child.is_dir() or child.name.startswith(".") or child.name == "node_modules":
            continue
        if any((child / name).is_file() for name in NODE_MANIFEST_NAMES):
            return True
    return False


def _nvm_pnpm_dirs(home):
    versions_dir = home / ".nvm" / "versions" / "node"
    if not versions_dir.is_dir():
        return []
    return [entry / "bin" for entry in sorted(versions_dir.iterdir(), reverse=True) if entry.is_dir()]


def pnpm_bin_dir(repo, environment):
    """The first standard directory holding an executable `pnpm`, or None when none exists."""
    home_value = environment.get("HOME")
    home = pathlib.Path(home_value) if home_value else pathlib.Path.home()
    candidates = []
    pnpm_home = environment.get("PNPM_HOME")
    if pnpm_home:
        candidates.append(pathlib.Path(pnpm_home))
    candidates += [
        home / ".local" / "share" / "pnpm",
        home / "Library" / "pnpm",
        home / ".volta" / "bin",
        home / ".local" / "share" / "mise" / "shims",
        home / ".asdf" / "shims",
        home / ".fnm" / "aliases" / "default" / "bin",
        *_nvm_pnpm_dirs(home),
        pathlib.Path("/opt/homebrew/bin"),
        pathlib.Path("/usr/local/bin"),
        pathlib.Path(repo).resolve() / "node_modules" / ".bin",
    ]
    for directory in candidates:
        binary = directory / "pnpm"
        if binary.is_file() and os.access(binary, os.X_OK):
            return directory
    return None


def _apply_pyenv_env(repo, environment):
    if not own_pin_exists(repo):
        pin_file = main_checkout_pin(repo)
        if pin_file is None:
            return

        version = script_utils.first_nonempty_line(pin_file)
        if version:
            # pyenv reads PYENV_VERSION before any .python-version file, so the caller's value stays.
            environment.setdefault("PYENV_VERSION", version)

    pyenv_root = pathlib.Path(environment.get("PYENV_ROOT") or pathlib.Path.home() / ".pyenv")
    shims = pyenv_root / "shims"
    if shims.is_dir():
        environment["PATH"] = os.pathsep.join([str(shims), environment.get("PATH", "")])


def _apply_pnpm_path(repo, environment):
    if not has_node_manifest(repo):
        return
    current_path = environment.get("PATH", "")
    if shutil.which("pnpm", path=current_path):
        return
    found = pnpm_bin_dir(repo, environment)
    if found is None:
        return
    environment["PATH"] = os.pathsep.join([current_path, str(found)]) if current_path else str(found)


def check_env(repo, env=None):
    """The full environment the coder gate, full_check.py, criteria_dry_run.py and gate_commands.project_python_runner
    run a check command of `repo` in: `env` (default `os.environ`) as a new dict. The repo's Python pin is the
    nearest `.python-version` from `repo` up to the top of its work tree, else the main checkout's. When only the
    main checkout pins a version, PYENV_VERSION is that file's first non-empty line, unless `env` already sets
    PYENV_VERSION, which wins as in pyenv's own order. With a pin, `$PYENV_ROOT/shims` (default `~/.pyenv/shims`)
    goes first on PATH when it is a folder. For a JS/TS repo whose PATH lacks `pnpm`, appends the first standard
    directory holding an executable `pnpm`. With neither, the env is unchanged."""
    environment = dict(os.environ if env is None else env)
    _apply_pyenv_env(repo, environment)
    _apply_pnpm_path(repo, environment)
    return environment


def repo_check_env(repo, plan_rel=None, overrides=None, env=None):
    """The environment every test or check command of `repo` runs in: `env` (default `os.environ`), the repo's gate-env
    assignments (`repo_gate_env`) over it, the name-to-value dict `overrides` over those, then `check_env`. Raises
    ValueError when the personal file is malformed."""
    assignments = repo_gate_env(repo, plan_rel)
    environment = dict(os.environ if env is None else env)
    environment.update(script_utils.environment_from_assignments(assignments))
    environment.update(overrides or {})
    return check_env(repo, environment)


def repo_gate_env(repo_root, plan_rel=None):
    """The environment variables the repo's gate commands need: the plans' assignments (`plan_format.plan_gate_env`)
    on top of the ones the personal file lists for the repo (`personal_gate_env`). A plan's assignment wins for the
    same name. Raises ValueError when the personal file is malformed."""
    root = pathlib.Path(repo_root)
    personal = personal_gate_env(root)
    planned = plan_format.plan_gate_env(root, plan_rel)
    return script_utils.last_per_name(personal + planned)


def gate_env_repo_name(root):
    """The key of the personal gate-env file: the last part of the origin URL without `.git`, else the name
    `script_utils.repo_name` gives (the main checkout's folder name)."""
    origin_url = script_utils.git_output(root, "remote", "get-url", "origin")
    if origin_url:
        return script_utils.repo_name_from_url(origin_url)

    return script_utils.repo_name(str(root))


def personal_gate_env_file():
    """The personal gate-env file: the file `CLAUDE_GATE_ENV_FILE` names, else `~/.claude/gate-env.json`."""
    return pathlib.Path(os.environ.get(PERSONAL_GATE_ENV_VAR) or PERSONAL_GATE_ENV_FILE).expanduser()


def personal_gate_env(root):
    """The literal `NAME=value` words that the personal file (`personal_gate_env_file`) lists under this repo's name.
    A missing file gives []. Raises ValueError naming the file and the entry for text that is not JSON, a shape other
    than {"<repo>": ["NAME=value", ...]}, or a word that is not a literal NAME=value (no quoting the loop cannot read
    back, no `$`, `;` or other shell syntax)."""
    env_file = personal_gate_env_file()
    try:
        file_text = env_file.read_text()
    except FileNotFoundError:
        return []

    try:
        listed = json.loads(file_text)
    except json.JSONDecodeError as error:
        raise ValueError(f"{env_file}: not valid JSON: {error}") from error

    if not isinstance(listed, dict):
        raise ValueError(f'{env_file}: expected {{"<repo name>": ["NAME=value", ...]}}, got {listed!r}')
    for repo, assignments in listed.items():
        if not script_utils.is_string_list(assignments):
            raise ValueError(f'{env_file}: entry {repo!r} must be a list of "NAME=value" words, got {assignments!r}')
        for word in assignments:
            if "\n" in word or not script_utils.ENV_ASSIGNMENT.fullmatch(word):
                raise ValueError(f"{env_file}: entry {repo!r}: {word!r} is not a literal NAME=value")

    return listed.get(gate_env_repo_name(root), [])
