"""Static scope for default unittest discovery in a flat Python checkout. Unknown scope never proves independence."""

import ast
import pathlib
import re
import sys

import script_utils
import source_paths

DISCOVERED_TEST = re.compile(r"test\w*\.py")
STARTUP_MODULES = {"__init__", "sitecustomize", "unittest", "usercustomize"}
SUPPORTED_STDLIB = {"__future__", "math", "unittest"}
DYNAMIC_NAMES = {
    "__builtins__",
    "__import__",
    "breakpoint",
    "compile",
    "delattr",
    "eval",
    "exec",
    "getattr",
    "globals",
    "locals",
    "open",
    "setattr",
    "vars",
    "load_tests",
    "__getattr__",
    "__getattribute__",
}
UNSUPPORTED_ATTRIBUTES = {
    "case",
    "defaultTestLoader",
    "import_module",
    "loader",
    "main",
    "mock",
    "modules",
    "os",
    "runner",
    "suite",
    "sys",
    "TestLoader",
    "util",
}


class UnknownScopeError(ValueError):
    """Discovery or an import is outside the supported subset."""


def flat_modules(root):
    """The root's regular .py modules; reject competing loaders and nested discovery."""
    modules = {}
    for path in root.iterdir():
        if path.is_symlink() or (path.is_dir() and (path / "__init__.py").exists()):
            raise UnknownScopeError(f"symlink or package: {path}")
        if path.suffix in {".so", ".pyd", ".pyc"} or (path.stem in STARTUP_MODULES and path.suffix == ".py"):
            raise UnknownScopeError(f"unsupported Python loader: {path}")
        if path.suffix == ".py" and path.stem.isidentifier() and path.is_file():
            modules[path.stem] = path
    return modules


def unsupported_node(node):
    if isinstance(node, ast.Attribute):
        return node.attr.startswith("__") or node.attr in DYNAMIC_NAMES or node.attr in UNSUPPORTED_ATTRIBUTES
    if isinstance(node, ast.Name):
        return node.id in DYNAMIC_NAMES
    if isinstance(node, ast.alias):
        return node.asname in DYNAMIC_NAMES
    return isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name in DYNAMIC_NAMES


def static_imports(path):
    """Collect absolute, single-module imports without executing project code."""
    imports = set()
    for node in ast.walk(ast.parse(path.read_bytes(), filename=str(path))):
        if unsupported_node(node):
            raise UnknownScopeError(f"dynamic dependency or discovery hook in {path}")
        if isinstance(node, ast.Import):
            imports.update(alias.name for alias in node.names)
        if isinstance(node, ast.ImportFrom):
            if node.level or not node.module:
                raise UnknownScopeError(f"relative import in {path}:{node.lineno}")
            if any(alias.name == "*" or alias.name in UNSUPPORTED_ATTRIBUTES for alias in node.names):
                raise UnknownScopeError(f"unsupported from import in {path}:{node.lineno}")
            imports.add(node.module)
    return imports


def discovery_dependencies(root):
    """Return the paths that default unittest discovery can load from this checkout, or raise UnknownScopeError."""
    tracked = script_utils.git_output(root, "ls-files", "-z")
    if tracked is None:
        raise UnknownScopeError(f"cannot list tracked paths in {root}")
    tracked_paths = set(tracked.split("\0"))
    modules = flat_modules(root)
    pending = [name for name, path in modules.items() if DISCOVERED_TEST.fullmatch(path.name)]
    if not pending:
        raise UnknownScopeError(f"no flat unittest discovery modules in {root}")

    seen = set()
    while pending:
        name = pending.pop()
        if name in seen:
            continue
        path = modules.get(name)
        if (root / name).is_dir():
            raise UnknownScopeError(f"package or namespace module {name!r} in {root}")
        if path is None and name in SUPPORTED_STDLIB:
            continue
        if path is None or path.name not in tracked_paths:
            raise UnknownScopeError(f"unresolved or untracked module {name!r} in {root}")
        seen.add(name)
        pending.extend(static_imports(path))
    return {modules[name].name for name in seen}


def dependencies(repo):
    """A supported root discovery's dependencies, or None when its scope cannot be proved."""
    root = pathlib.Path(repo).resolve()
    if root != script_utils.repo_root(root):
        return None
    try:
        return discovery_dependencies(root)
    except (OSError, SyntaxError, ValueError) as error:
        if not isinstance(error, UnknownScopeError):
            print(f"unittest scope: {root}: {error}", file=sys.stderr)
        return None


def outside_dependencies(repo, base):
    """Prove that the entire change consists of regular flat Python files outside discovery and its imports."""
    needed = dependencies(repo)
    if needed is None:
        return False
    changed = script_utils.diff_paths(repo, base)
    untracked = script_utils.untracked_paths(repo)
    if changed is None or untracked is None:
        return False
    changed.update(untracked)
    root = pathlib.Path(repo).resolve()
    return bool(changed) and all(independent_file(root, name, needed) for name in changed)


def independent_file(root, name, needed):
    path = root / name
    if name in needed or source_paths.is_test_path(name) or DISCOVERED_TEST.fullmatch(name):
        return False
    if path.parent != root or path.suffix != ".py" or not path.stem.isidentifier():
        return False
    if path.stem in STARTUP_MODULES or path.stem in sys.stdlib_module_names:
        return False
    return path.is_file() and not path.is_symlink()
