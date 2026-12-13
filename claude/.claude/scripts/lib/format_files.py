"""The repo's autofix formatters, run on a list of files: oxlint or eslint --fix for web scripts; oxfmt or Prettier,
or Biome when configured at turn end, for web and document files; and (when asked) ruff for Python files.
Also `lint_problems`, a check-mode lint that fixes nothing:
ruff, oxlint or eslint, returning (command, output) per failing linter. Any repo, any file list."""

import contextlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
from collections import namedtuple

import gate_env
import oxlint_ignore
import script_utils
from plan_format import PLANS_DIR
from pre_commit_format import RUFF_CHECK_HOOK_IDS, RUFF_FORMAT_HOOK_ID, read_pre_commit_config
from pre_commit_format import PreCommitConfig as PreCommitConfig
from pre_commit_format import parse_ruff_hooks as parse_ruff_hooks
from pre_commit_format import top_level_exclude as top_level_exclude
from toml_file import read_toml
from worktree_snapshot import UNREADABLE, file_hash

LINT_TIMEOUT_SECONDS = 300
LINT_SUFFIXES = (".ts", ".tsx", ".js", ".jsx", ".vue")
FORMAT_ONLY_SUFFIXES = (".json", ".css", ".scss", ".md")
PYTHON_SUFFIX = ".py"
PROMPT_MARKDOWN_DIR = ".claude"
PROMPT_MARKDOWN_PREFIX = ".config/opencode/"
PROMPT_MARKDOWN_NAMES = {"CLAUDE.md", "CLAUDE.local.md", "AGENTS.md"}
LIST_ITEM_START = re.compile(r"^[ \t]*(?:[-*+]|\d+[.)])[ \t]+")
FENCE_LINE = re.compile(r"^[ \t]*(`{3,}|~{3,})")
BACKTICK_RUN = re.compile(r"`+")
RUFF_FORMAT_COMMAND = "ruff format"
RUFF_FORMAT_SKIP_ARGS = {"--check", "--diff", "--force-exclude"}
RUFF_CHECK_SKIP_ARGS = {"--fix", "--force-exclude"}
RUST_SUFFIX = ".rs"
RUSTFMT_COMMANDS = ("cargo fmt", "rustfmt")
RUSTFMT_CONFIG_FILES = ("rustfmt.toml", ".rustfmt.toml")
# rustfmt's own default is 2015, which cannot parse later syntax; cargo new has written 2021 or later since Rust 1.56.
DEFAULT_RUST_EDITION = "2021"
ESLINT_FLAT_CONFIG_FILES = (
    "eslint.config.js",
    "eslint.config.mjs",
    "eslint.config.cjs",
    "eslint.config.ts",
    "eslint.config.mts",
    "eslint.config.cts",
)
# With this flag oxlint exits 0 when its ignore config leaves out every named file. Older releases reject it.
OXLINT_ALLOW_NO_FILES_FLAG = "--no-error-on-unmatched-pattern"
OXLINT_FLAG_PROBES = {}
LINT_TOOLS = ("oxlint", "eslint")
FORMAT_TOOLS = ("oxfmt", "prettier")
WEB_FORMAT_COMMANDS = {
    "biome": (["biome"], ["format", "--write", "--"]),
    "oxfmt": (["npx", "oxfmt"], []),
    "prettier": (["npx", "--yes", "prettier"], ["--write"]),
}
# What marks a folder as configuring a web tool: a config file in it, or this key in its package.json.
WEB_TOOL_CONFIG_FILES = {
    "biome": ("biome.json", "biome.jsonc"),
    "oxlint": (".oxlintrc.json", "oxlint.config.ts"),
    "eslint": (
        *ESLINT_FLAT_CONFIG_FILES,
        ".eslintrc",
        ".eslintrc.js",
        ".eslintrc.cjs",
        ".eslintrc.json",
        ".eslintrc.yaml",
        ".eslintrc.yml",
    ),
    "oxfmt": (".oxfmtrc.json", ".oxfmtrc.jsonc", "oxfmt.config.ts"),
    "prettier": (
        ".prettierrc",
        ".prettierrc.json",
        ".prettierrc.yaml",
        ".prettierrc.yml",
        ".prettierrc.json5",
        ".prettierrc.js",
        ".prettierrc.cjs",
        ".prettierrc.mjs",
        ".prettierrc.toml",
        "prettier.config.js",
        "prettier.config.cjs",
        "prettier.config.mjs",
        "prettier.config.ts",
    ),
}
TURN_END_PRETTIER_CONFIGS = (
    "prettier.config.mts",
    "prettier.config.cts",
    ".prettierrc.ts",
    ".prettierrc.mts",
    ".prettierrc.cts",
)
WEB_TOOL_PACKAGE_KEYS = {"oxlint": "oxlint", "eslint": "eslintConfig", "oxfmt": "oxfmt", "prettier": "prettier"}


def run_quiet(command, repo):
    with contextlib.suppress(OSError):
        subprocess.run(
            command, cwd=repo, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )


def tool_available(repo, name, top=None):
    """True when the tool is on PATH or installed locally (`local_binary`)."""
    return bool(shutil.which(name)) or locally_installed(repo, name, top)


def locally_installed(repo, name, top=None):
    return local_binary(repo, name, top) is not None


def local_binary(folder, name, top=None):
    """The executable `name` in the nearest node_modules/.bin from `folder` up to `top`, else None. With no `top`,
    only `folder` is searched."""
    start = pathlib.Path(folder).resolve()
    last = pathlib.Path(top or folder).resolve()
    for candidate in (start, *start.parents):
        binary = candidate / "node_modules" / ".bin" / name
        if binary.exists() and os.access(binary, os.X_OK):
            return str(binary)
        if candidate == last:
            break
    return None


def tool_configured(repo, name):
    """True when the repo has the tool's config file, or a package.json key that configures it."""
    repo_path = pathlib.Path(repo)
    if any((repo_path / config).is_file() for config in WEB_TOOL_CONFIG_FILES[name]):
        return True
    package_key = WEB_TOOL_PACKAGE_KEYS.get(name)
    if package_key is None:
        return False

    package = repo_path / "package.json"
    if not package.is_file():
        return False

    try:
        manifest = json.loads(package.read_text(errors="replace"))
    except json.JSONDecodeError:
        return False
    return isinstance(manifest, dict) and package_key in manifest


def web_tool_enabled(repo, name):
    """True when the repo configures the tool or has it in node_modules/.bin."""
    return locally_installed(repo, name) or tool_configured(repo, name)


def first_lint_tool(use_oxlint, use_eslint):
    """ "oxlint" when it is wanted, else "eslint" when that is, else None."""
    if use_oxlint:
        return "oxlint"
    if use_eslint:
        return "eslint"
    return None


def web_fix_tool(repo, configured_only=False, top=None):
    """ "oxlint", "eslint" or None: the web linter whose `--fix` pass runs on the repo's script files. With
    `configured_only`, one the repo configures or has in node_modules/.bin, that can run: a configured linter that is
    not installed does not displace an installed one. A binary may be hoisted to any folder up to `top`."""
    if configured_only:
        use_oxlint = web_tool_enabled(repo, "oxlint") and tool_available(repo, "oxlint", top)
        use_eslint = web_tool_enabled(repo, "eslint") and tool_available(repo, "eslint", top)
        return first_lint_tool(use_oxlint, use_eslint)

    return first_lint_tool(tool_available(repo, "oxlint", top), locally_installed(repo, "eslint", top))


def web_check_tool(repo, top=None):
    """ "oxlint", "eslint" or None: the first web linter that the folder `repo` configures and that can run, for the
    check-mode lint of `lint_problems`. A binary may be hoisted to any folder up to `top`."""
    use_oxlint = tool_configured(repo, "oxlint") and tool_available(repo, "oxlint", top)
    use_eslint = tool_configured(repo, "eslint") and tool_available(repo, "eslint", top)
    return first_lint_tool(use_oxlint, use_eslint)


def web_tool_launcher(repo, tool, top=None):
    """The local binary (`local_binary`), else the bare tool name for PATH. Never npx, which does not search PATH."""
    binary = local_binary(repo, tool, top)
    return [binary or tool]


def web_lint_command(repo, tool, lint_files, fix, top=None):
    launcher = web_tool_launcher(repo, tool, top)
    fix_flags = ["--fix"] if fix else []
    if tool == "oxlint":
        # The fix pass does not read the exit code, so only the check asks oxlint what it accepts.
        ignore_flags = [] if fix else oxlint_ignore_flags(launcher, repo)
        return [*launcher, *fix_flags, *ignore_flags, *lint_files]
    if not uses_eslint_flat_config(repo):
        # Legacy .eslintrc mode rejects --no-warn-ignored, and with --max-warnings=0
        # the "file ignored" warning for an ignored file would exit 1.
        return [*launcher, *fix_flags, *lint_files]
    if not fix:
        # Check mode: only eslint errors are violations, as in eslint's own exit code that CI and pre-commit use.
        return [*launcher, "--no-warn-ignored", *lint_files]
    return [*launcher, *fix_flags, "--no-warn-ignored", "--max-warnings=0", *lint_files]


def oxlint_ignore_flags(launcher, repo):
    """[OXLINT_ALLOW_NO_FILES_FLAG] when this oxlint's --help lists the flag, else []. A process caches the first
    probe per launcher and repo that exits 0; a failed probe runs again on the next call."""
    key = (tuple(launcher), str(repo))
    if key in OXLINT_FLAG_PROBES:
        return list(OXLINT_FLAG_PROBES[key])

    code, help_text = script_utils.run_command([*launcher, "--help"], repo, timeout=LINT_TIMEOUT_SECONDS)
    flags = [OXLINT_ALLOW_NO_FILES_FLAG] if OXLINT_ALLOW_NO_FILES_FLAG in help_text else []
    if code != 0:
        return flags

    OXLINT_FLAG_PROBES[key] = flags
    return list(flags)


def uses_eslint_flat_config(repo):
    """True when the repo root holds an eslint.config.* file."""
    repo_path = pathlib.Path(repo)
    return any((repo_path / config).is_file() for config in ESLINT_FLAT_CONFIG_FILES)


def web_lint_files(repo, tool, lint_files):
    """The `lint_files` the web linter `tool` is given. oxlint gets none that its ignore sources leave out: some
    releases lint such a file when it is named."""
    if tool != "oxlint":
        return lint_files
    ignored = oxlint_ignore.ignored_files(repo, lint_files)
    return [path for path in lint_files if path not in ignored]


def web_root(repo, path, tools, folder_has_tool=web_tool_enabled):
    """The nearest folder above `path` inside the repo for which `folder_has_tool` is true of one of `tools`, else the
    repo root."""
    root = pathlib.Path(repo).resolve()
    folder = (root / path).resolve().parent
    while folder != root and root in folder.parents:
        if any(folder_has_tool(folder, name) for name in tools):
            return folder
        folder = folder.parent
    return root


def web_groups(repo, paths, tools, folder_has_tool=web_tool_enabled, *, skip_unreadable=False):
    """{web root for `tools` (`web_root`): its files among `paths`, relative to it}."""
    groups = {}
    for path in paths:
        try:
            folder = web_root(repo, path, tools, folder_has_tool)
        except OSError as error:
            if not skip_unreadable:
                raise
            print(f"format_changed: skipping lint lookup for {path}: {error}", file=sys.stderr)
            continue
        relative = os.path.relpath(pathlib.Path(repo).resolve() / path, folder)
        groups.setdefault(str(folder), []).append(relative)
    return groups


def run_web_lint_fix(repo, lint_files, configured_only, top):
    lint_tool = web_fix_tool(repo, configured_only, top)
    tool_files = web_lint_files(repo, lint_tool, lint_files) if lint_tool else []
    if tool_files:
        command = web_lint_command(repo, lint_tool, tool_files, fix=True, top=top)
        run_quiet(command, repo)


def run_web_format_group(repo, tool, binary, paths):
    fallback, flags = WEB_FORMAT_COMMANDS[tool]
    launcher = [binary] if binary else fallback
    cwd = pathlib.Path(repo)
    if tool == "prettier" and binary:
        package = pathlib.Path(binary).parents[2]
        if package.is_relative_to(cwd) and (package / ".prettierignore").is_file():
            paths = [os.path.relpath(cwd / path, package) for path in paths]
            cwd = package
    run_quiet([*launcher, *flags, *paths], cwd)


def run_web_format(repo, paths_to_format, enabled, top, *, require_web_config):
    if require_web_config:
        for tool in ("biome", *FORMAT_TOOLS):
            if not enabled(repo, tool):
                continue
            groups = {}
            for path in paths_to_format:
                binary = local_binary((pathlib.Path(repo) / path).parent, tool, top)
                groups.setdefault(binary, []).append(path)
            for binary, paths in groups.items():
                run_web_format_group(repo, tool, binary, paths)
            break
        return
    if enabled:
        use_oxfmt = enabled(repo, "oxfmt")
        use_prettier = enabled(repo, "prettier")
    else:
        use_oxfmt = tool_available(repo, "oxfmt", top)
        use_prettier = True
    if use_oxfmt:
        run_quiet(["npx", "oxfmt", *paths_to_format], repo)
    elif use_prettier:
        run_quiet(["npx", "--yes", "prettier", "--write", *paths_to_format], repo)


def repo_has_ruff_config_file(repo):
    """True when the repo has a ruff.toml, a .ruff.toml, or a pyproject.toml with a [tool.ruff] table."""
    repo_path = pathlib.Path(repo)
    if (repo_path / "ruff.toml").is_file() or (repo_path / ".ruff.toml").is_file():
        return True

    pyproject = read_toml(repo_path / "pyproject.toml")
    return "ruff" in pyproject.get("tool", {})


def repo_configures_ruff(repo, pre_commit):
    """True when the repo has a ruff config file (`repo_has_ruff_config_file`) or a .pre-commit-config.yaml hook
    with id ruff, ruff-check or ruff-format. `pre_commit` is the repo's PreCommitConfig."""
    if repo_has_ruff_config_file(repo):
        return True
    return bool(pre_commit.ruff_hooks)


def ruff_matches(repo, binary, version):
    try:
        code, output = script_utils.run_command([binary, "--version"], repo, timeout=5)
    except OSError as error:
        print(f"format_files: cannot check {binary} version: {error}", file=sys.stderr)
        return False
    return code == 0 and output.split()[:2] == ["ruff", version]


def ruff_binary(repo, revisions, *, fix):
    """Use PATH as before unless pre-commit pins Ruff. Only a verified match may write; if the pin is
    unavailable, keep the existing read-only PATH lint rather than hiding its failures."""
    on_path = "ruff" if shutil.which("ruff") else None
    if not revisions:
        return on_path
    if len(revisions) == 1:
        version = next(iter(revisions))
        for folder in gate_env.VENV_FOLDERS:
            binary = f"{folder}/bin/ruff"
            if (pathlib.Path(repo) / binary).is_file() and ruff_matches(repo, binary, version):
                return binary
        if on_path and ruff_matches(repo, on_path, version):
            return on_path
    action = "skipping autofix" if fix else "linting with PATH Ruff" if on_path else "skipping lint"
    print(f"format_files: no Ruff matches pre-commit rev {', '.join(sorted(revisions))}; {action}", file=sys.stderr)
    return None if fix else on_path


def files_seen_by_hooks(hooks, hook_ids, python_files):
    """The `python_files` that at least one hook with an id in `hook_ids` takes (`RuffHook.takes`): its `files:`
    regex matches the file and its `exclude:` regex does not. When no hook has an id in `hook_ids`, no file: the
    command has no hook of its kind."""
    own_hooks = [hook for hook in hooks if hook.hook_id in hook_ids]
    return [path for path in python_files if any(hook.takes(path) for hook in own_hooks)]


def files_not_excluded_by_every_hook(hooks, hook_ids, python_files):
    """The `python_files` left after dropping each one that every hook with an id in `hook_ids` excludes. With no
    such hook, all of them."""
    own_hooks = [hook for hook in hooks if hook.hook_id in hook_ids]
    if not own_hooks:
        return list(python_files)
    return [path for path in python_files if not all(hook.excludes(path) for hook in own_hooks)]


# collections.namedtuple, not typing.NamedTuple: the Stop hook imports this module, and typing adds to its start-up.
RuffTargets = namedtuple("RuffTargets", ["format", "check"])


def ruff_targets(repo, python_files, pre_commit):
    """The Python files that `ruff format` and `ruff check` run on. With a ruff config file, all of them but the
    files that every ruff hook of the command's kind excludes (`files_not_excluded_by_every_hook`). When only
    pre-commit hooks enable ruff, the files that a ruff-format hook, and a ruff or ruff-check hook, take (see
    `files_seen_by_hooks`). `pre_commit` is the repo's PreCommitConfig."""
    hooks = pre_commit.ruff_hooks
    if repo_has_ruff_config_file(repo):
        return RuffTargets(
            files_not_excluded_by_every_hook(hooks, (RUFF_FORMAT_HOOK_ID,), python_files),
            files_not_excluded_by_every_hook(hooks, RUFF_CHECK_HOOK_IDS, python_files),
        )

    return RuffTargets(
        files_seen_by_hooks(hooks, (RUFF_FORMAT_HOOK_ID,), python_files),
        files_seen_by_hooks(hooks, RUFF_CHECK_HOOK_IDS, python_files),
    )


def repo_formats_with_ruff(repo, pre_commit, check_command=""):
    """True when the repo shows it formats with ruff: a [tool.ruff.format] table in pyproject.toml, a [format] table in
    ruff.toml or .ruff.toml, the hook id `ruff-format` or the text `ruff format` in .pre-commit-config.yaml, or
    `ruff format` named in the check command. `pre_commit` is the repo's PreCommitConfig."""
    repo_path = pathlib.Path(repo)
    if RUFF_FORMAT_COMMAND in check_command:
        return True

    for name in ("ruff.toml", ".ruff.toml"):
        if "format" in read_toml(repo_path / name):
            return True

    pyproject = read_toml(repo_path / "pyproject.toml")
    if "format" in pyproject.get("tool", {}).get("ruff", {}):
        return True

    return RUFF_FORMAT_HOOK_ID in pre_commit.hook_ids() or RUFF_FORMAT_COMMAND in pre_commit.text


def ruff_hook_args(hooks, hook_ids, skip_flags):
    """Ordered unique CLI args from pre-commit hooks in `hook_ids`, omitting flags in `skip_flags`."""
    collected = []
    for hook in hooks:
        if hook.hook_id not in hook_ids:
            continue
        for arg in hook.args:
            if arg not in skip_flags and arg not in collected:
                collected.append(arg)
    return collected


def run_python_formatters(
    repo, python_files, pre_commit, configured_only=False, check_command="", *, format_only=False
):
    if not python_files or not repo_configures_ruff(repo, pre_commit):
        return

    targets = ruff_targets(repo, python_files, pre_commit)
    formats = targets.format and (not configured_only or repo_formats_with_ruff(repo, pre_commit, check_command))
    checks = targets.check and not format_only
    if not formats and not checks:
        return
    ruff = ruff_binary(repo, pre_commit.ruff_revisions(), fix=True)
    if not ruff:
        return
    if formats:
        format_args = ruff_hook_args(pre_commit.ruff_hooks, (RUFF_FORMAT_HOOK_ID,), RUFF_FORMAT_SKIP_ARGS)
        run_quiet([ruff, "format", "--force-exclude", *format_args, *targets.format], repo)
    if checks:
        check_args = ruff_hook_args(pre_commit.ruff_hooks, RUFF_CHECK_HOOK_IDS, RUFF_CHECK_SKIP_ARGS)
        run_quiet([ruff, "check", "--fix", "--force-exclude", *check_args, *targets.check], repo)


def repo_formats_with_rustfmt(repo, check_command=""):
    """True when the repo shows it formats Rust with rustfmt: a rustfmt.toml or .rustfmt.toml at its root, or
    `cargo fmt` or `rustfmt` named in the check command."""
    repo_path = pathlib.Path(repo)
    if any(name in check_command for name in RUSTFMT_COMMANDS):
        return True
    return any((repo_path / name).is_file() for name in RUSTFMT_CONFIG_FILES)


def manifest_edition(manifest, key):
    """The edition string under `key` ("package" or "workspace.package") of a parsed Cargo.toml, or None."""
    table = manifest
    for part in key.split("."):
        table = table.get(part, {}) if isinstance(table, dict) else {}
    edition = table.get("edition") if isinstance(table, dict) else None
    return edition if isinstance(edition, str) else None


def rust_edition(repo, path):
    """The edition of the crate that holds `path`: the nearest Cargo.toml's [package] edition, else the nearest
    [workspace.package] edition at or above it inside the repo, else DEFAULT_RUST_EDITION."""
    root = pathlib.Path(repo).resolve()
    folder = (root / path).parent
    package_seen = False
    while folder == root or folder.is_relative_to(root):
        manifest = read_toml(folder / "Cargo.toml")
        if not package_seen and "package" in manifest:
            package_seen = True
            edition = manifest_edition(manifest, "package")
            if edition:
                return edition
        edition = manifest_edition(manifest, "workspace.package")
        if edition:
            return edition
        if folder == root:
            break
        folder = folder.parent
    return DEFAULT_RUST_EDITION


def run_rust_formatters(repo, rust_files, check_command=""):
    if not rust_files or not shutil.which("rustfmt") or not repo_formats_with_rustfmt(repo, check_command):
        return

    by_edition = {}
    for path in rust_files:
        edition = rust_edition(repo, path)
        by_edition.setdefault(edition, []).append(path)
    for edition, files in by_edition.items():
        run_quiet(["rustfmt", "--edition", edition, *files], repo)


def is_prompt_markdown(path):
    """True for a .md file a model reads as prompt text: under a .claude folder or .config/opencode/, or named
    CLAUDE.md, CLAUDE.local.md or AGENTS.md at any depth."""
    if not path.endswith(".md"):
        return False
    parts = pathlib.PurePosixPath(path).parts
    if PROMPT_MARKDOWN_DIR in parts[:-1] or parts[-1] in PROMPT_MARKDOWN_NAMES:
        return True
    return f"/{PROMPT_MARKDOWN_PREFIX}" in f"/{path}"


def has_unclosed_code_span(line):
    """True when a markdown line opens an inline backtick code span that does not close on the same line."""
    open_length = 0
    for match in BACKTICK_RUN.finditer(line):
        length = len(match.group(0))
        if open_length == 0:
            open_length = length
        elif length == open_length:
            open_length = 0
    return open_length != 0


def _lines_have_multiline_code_span_in_list(lines):
    in_fence = False
    in_list_item = False
    for line in lines:
        if FENCE_LINE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if LIST_ITEM_START.match(line):
            in_list_item = True
        elif not line.strip() or not line[0].isspace():
            in_list_item = False
        if in_list_item and has_unclosed_code_span(line):
            return True
    return False


def has_multiline_code_span_in_list(file_path):
    """True when a markdown file holds a multi-line inline code span inside a list item. Prettier and oxfmt strip
    the continuation indent on those spans and move their lines to column 0."""
    if not file_path.endswith(".md"):
        return False
    try:
        lines = pathlib.Path(file_path).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return False
    return _lines_have_multiline_code_span_in_list(lines)


# collections.namedtuple, not typing.NamedTuple: the Stop hook imports this module, and typing adds to its start-up.
SortedFiles = namedtuple("SortedFiles", ["lint", "web", "python", "rust"])


def sort_files(repo, paths, include_python, pre_commit):
    """The existing files among `paths`, grouped by the tools that handle them. Leaves out docs/plans/ and prompt
    markdown, which a model reads literally, markdown with a multi-line code span in a list item, and each file the
    top-level `exclude:` of the repo's pre-commit config matches. `pre_commit` is the repo's PreCommitConfig."""
    sorted_files = SortedFiles([], [], [], [])
    for path in paths:
        full_path = os.path.join(repo, path)
        if path.startswith(PLANS_DIR) or is_prompt_markdown(path) or not os.path.isfile(full_path):
            continue
        if has_multiline_code_span_in_list(full_path):
            continue
        if pre_commit.excludes(path):
            continue
        add_to_groups(sorted_files, path, include_python)
    return sorted_files


def add_to_groups(sorted_files, path, include_python):
    if path.endswith(LINT_SUFFIXES):
        sorted_files.lint.append(path)
        sorted_files.web.append(path)
    elif path.endswith(FORMAT_ONLY_SUFFIXES):
        sorted_files.web.append(path)
    elif include_python and path.endswith(PYTHON_SUFFIX):
        sorted_files.python.append(path)
    elif path.endswith(RUST_SUFFIX):
        sorted_files.rust.append(path)


def lint_command_problem(command, repo):
    """[(command text, output)] when the command ran and exited non-zero or timed out, else []. Only a linter that
    cannot start (command not found) is exempt."""
    code, output = script_utils.run_command(command, repo, timeout=LINT_TIMEOUT_SECONDS)
    # Fail-open on purpose for a missing program only: nothing ran, so there is nothing to report. A timeout
    # is fail-closed: an unfinished lint is no proof the files are clean.
    if code in (0, script_utils.COMMAND_NOT_FOUND_EXIT_CODE):
        return []
    return [(" ".join(command), output)]


def web_lint_problems(folder, lint_files, top):
    web_tool = web_check_tool(folder, top)
    tool_files = web_lint_files(folder, web_tool, lint_files) if web_tool else []
    if not tool_files:
        return []
    command = web_lint_command(folder, web_tool, tool_files, fix=False, top=top)
    return lint_command_problem(command, folder)


def lint_problems(repo, paths):
    """The lint violations the repo's configured linters report on the existing files among `paths`, as a list of
    (command text, output), one per linter that exited non-zero. Nothing is fixed. Python files go to
    `ruff check` using `ruff_binary` when configured (only the files `ruff_targets` returns); files the
    top-level pre-commit `exclude:` matches are skipped; web files go to the oxlint or eslint that the nearest folder
    above them (up to the repo root) configures and has installed, run from that folder (see `web_lint_files`).
    [] when every linter passes or none applies."""
    pre_commit = read_pre_commit_config(repo)
    files = sort_files(repo, paths, include_python=True, pre_commit=pre_commit)
    problems = []
    if files.python and repo_configures_ruff(repo, pre_commit):
        ruff_files = ruff_targets(repo, files.python, pre_commit).check
        revisions = pre_commit.ruff_revisions()
        if ruff_files and (ruff := ruff_binary(repo, revisions, fix=False)):
            # A repo can set fix = true. Never let a fallback linter rewrite a pinned file.
            read_only = ["--no-fix"] if revisions else []
            ruff_command = [ruff, "check", *read_only, "--force-exclude", "--output-format", "concise", *ruff_files]
            problems += lint_command_problem(ruff_command, repo)
    # Grouped by config only: a folder that merely holds a linter binary must not hide a config above it.
    check_groups = web_groups(repo, files.lint, LINT_TOOLS, folder_has_tool=tool_configured)
    for folder, lint_files in check_groups.items():
        problems += web_lint_problems(folder, lint_files, top=repo)
    return problems


def turn_end_tool_configured(repo, name, *, on_read_error=False):
    if name == "prettier" and any((pathlib.Path(repo) / config).is_file() for config in TURN_END_PRETTIER_CONFIGS):
        return True
    try:
        return tool_configured(repo, name)
    except OSError as error:
        print(f"format_changed: cannot check {name} configuration in {repo}: {error}", file=sys.stderr)
        return on_read_error


def web_config_boundary(repo, name):
    # Do not fall through to an ancestor's formatter across a manifest that could configure Prettier.
    return turn_end_tool_configured(repo, name, on_read_error=True) or (
        name == "prettier" and (pathlib.Path(repo) / "package.yaml").is_file()
    )


def run_formatters(
    repo, paths, include_python=False, configured_only=False, check_command="", *, require_web_config=False
):
    """Run the autofix formatters on the existing files among `paths` (relative to `repo`), skipping docs/plans/ and
    prompt markdown (`is_prompt_markdown`) and files the top-level pre-commit `exclude:` matches: a model reads the
    first two literally, so a reflow changes what it does.
    Python files get `ruff format` and `ruff check --fix` only with `include_python`, when the repo configures ruff
    and `ruff_binary` finds a matching executable (only the files `ruff_targets` returns).
    With `configured_only`, a web linter runs only when the repo configures it and it can run,
    a web formatter only when the repo configures it or holds it in node_modules/.bin, and
    `ruff format` runs only when the repo shows it formats with ruff (`check_command` is the repo's check command).
    At turn end (`require_web_config`), require a web formatter config and run Python `ruff format` only (never
    `ruff check --fix`) when the repo configures ruff format. Linter selection is unchanged; skip a file's lint pass
    if its lint root cannot be read.
    Rust files get `rustfmt` with their crate's edition when rustfmt is on PATH and the repo shows it formats with
    rustfmt (`repo_formats_with_rustfmt`).
    A missing tool is skipped, with a warning for a missing Ruff pin. Returns the paths whose bytes changed."""
    pre_commit = read_pre_commit_config(repo)
    files = sort_files(repo, paths, include_python, pre_commit)
    candidates = files.web + files.python + files.rust
    root = pathlib.Path(repo)
    before = {path: file_hash(root, path) for path in candidates}

    for folder, lint_files in web_groups(repo, files.lint, LINT_TOOLS, skip_unreadable=require_web_config).items():
        run_web_lint_fix(folder, lint_files, configured_only, top=repo)
    tools = ("biome", *FORMAT_TOOLS) if require_web_config else FORMAT_TOOLS
    formatter_root = web_config_boundary if require_web_config else web_tool_enabled
    enabled = web_tool_enabled if configured_only else None
    if require_web_config:
        enabled = turn_end_tool_configured
    for folder, web_files in web_groups(repo, files.web, tools, folder_has_tool=formatter_root).items():
        run_web_format(folder, web_files, enabled, top=repo, require_web_config=require_web_config)
    run_python_formatters(
        repo,
        files.python,
        pre_commit,
        configured_only or require_web_config,
        check_command,
        format_only=require_web_config,
    )
    run_rust_formatters(repo, files.rust, check_command)

    return [path for path in candidates if file_hash(root, path) not in (before[path], UNREADABLE)]
