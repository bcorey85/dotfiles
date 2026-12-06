#!/usr/bin/env python3
"""Deterministic AST and hygiene lint for dotfiles toolkit scripts (zero allowlists).

Enforces:
  TL001: import fcntl outside claude/.claude/scripts/lib/file_lock.py
  TL002: .fromisoformat() outside claude/.claude/scripts/lib/iso_time.py
  TL003: shlex.split() outside claude/.claude/scripts/lib/shell_command.py
  TL004: non-atomic .write_text() or open(..., "w") outside lib/script_core.py
  TL005: silent except Exception / contextlib.suppress(Exception) in hook scripts
  TL006: missing script paths named in claude/.claude/scripts/CLAUDE.md
  TL007: broken `imports nothing` / `standard library only` claims in scripts/CLAUDE.md
  TL008: zero-reference scripts under claude/.claude/scripts/
  TL009: per-folder file/line ceiling ratchet (tests/folder_ceilings.json)

Exit 0 when clean, 1 when violations are found.
"""
import ast
import json
import pathlib
import re
import subprocess
import sys

FILE_LOCK_PATH = "claude/.claude/scripts/lib/file_lock.py"
ISO_TIME_PATH = "claude/.claude/scripts/lib/iso_time.py"
SHELL_COMMAND_PATH = "claude/.claude/scripts/lib/shell_command.py"
SCRIPT_CORE_PATH = "claude/.claude/scripts/lib/script_core.py"

HOOK_EXTRA_PATHS = frozenset({"claude/.claude/scripts/review/deferred_push_check.py"})
SCRIPT_SUBDIRS = ("lib", "code", "review", "gates", "telemetry", "tools")
PATH_REF_RE = re.compile(r"`((?:lib|code|review|gates|telemetry|tools)/[A-Za-z0-9_.-]+)`")
IMPORTS_NOTHING_RE = re.compile(
    r"`((?:lib|code|review|gates|telemetry|tools)/[A-Za-z0-9_.-]+\.py)`[^.`]*?,"
    r" which imports nothing(?! of the toolkit)"
)
STDLIB_ONLY_RE = re.compile(
    r"`((?:lib|code|review|gates|telemetry|tools)/[A-Za-z0-9_.-]+\.py)`[^.]*?"
    r"(?:standard library only|which imports nothing of the toolkit)"
)


def _is_hook_script(rel_path):
    return rel_path.startswith("claude/.claude/scripts/gates/") or rel_path in HOOK_EXTRA_PATHS


def _open_write_mode(call_node):
    """Return the mode string if call_node is open(..., 'w...') (not append), else None."""
    is_open = isinstance(call_node.func, ast.Name) and call_node.func.id == "open"
    if not is_open:
        return None
    mode = None
    if len(call_node.args) >= 2 and isinstance(call_node.args[1], ast.Constant):
        mode = call_node.args[1].value
    for kw in call_node.keywords:
        if kw.arg == "mode" and isinstance(kw.value, ast.Constant):
            mode = kw.value.value
    if isinstance(mode, str) and "w" in mode and "a" not in mode:
        return mode
    return None


def _is_broad_exception(handler):
    if handler.type is None:
        return True
    return isinstance(handler.type, ast.Name) and handler.type.id in ("Exception", "BaseException")


def _check_owner_calls(node, rel_path, violations):
    if isinstance(node, ast.Import):
        for alias in node.names:
            if alias.name == "fcntl" and rel_path != FILE_LOCK_PATH:
                msg = f"{rel_path}:{node.lineno}: import fcntl outside file_lock.py"
                violations.append((node.lineno, "TL001", msg))
    elif isinstance(node, ast.ImportFrom):
        if node.module == "fcntl" and rel_path != FILE_LOCK_PATH:
            violations.append((node.lineno, "TL001", f"{rel_path}:{node.lineno}: from fcntl outside file_lock.py"))
    elif isinstance(node, ast.Call):
        func = node.func
        if isinstance(func, ast.Attribute) and func.attr == "fromisoformat" and rel_path != ISO_TIME_PATH:
            violations.append((node.lineno, "TL002", f"{rel_path}:{node.lineno}: .fromisoformat() outside iso_time.py"))
        if (
            isinstance(func, ast.Attribute)
            and func.attr == "split"
            and isinstance(func.value, ast.Name)
            and func.value.id == "shlex"
            and rel_path != SHELL_COMMAND_PATH
        ):
            msg = f"{rel_path}:{node.lineno}: shlex.split() outside shell_command.py"
            violations.append((node.lineno, "TL003", msg))
        if rel_path != SCRIPT_CORE_PATH:
            if isinstance(func, ast.Attribute) and func.attr == "write_text":
                violations.append((node.lineno, "TL004", f"{rel_path}:{node.lineno}: non-atomic .write_text()"))
            elif _open_write_mode(node) is not None:
                violations.append((node.lineno, "TL004", f"{rel_path}:{node.lineno}: non-atomic open(..., 'w')"))


def _check_hook_safety(node, rel_path, violations):
    if not _is_hook_script(rel_path):
        return
    if isinstance(node, ast.ExceptHandler) and _is_broad_exception(node):
        is_pass = len(node.body) == 1 and isinstance(node.body[0], ast.Pass)
        if is_pass or node.name is None:
            violations.append(
                (node.lineno, "TL005", f"{rel_path}:{node.lineno}: silent or unbound broad except in hook")
            )
    elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "suppress":
        for arg in node.args:
            if isinstance(arg, ast.Name) and arg.id in ("Exception", "BaseException"):
                violations.append(
                    (node.lineno, "TL005", f"{rel_path}:{node.lineno}: contextlib.suppress({arg.id}) in hook")
                )


def check_script_file(path, repo_root):
    try:
        rel_path = path.resolve().relative_to(repo_root.resolve()).as_posix()
    except ValueError:
        return []
    is_toolkit_script = rel_path.startswith("claude/.claude/scripts/") or (
        rel_path.startswith("claude/.claude/skills/") and "/scripts/" in rel_path
    )
    if not is_toolkit_script:
        return []
    src = path.read_text(encoding="utf-8", errors="replace")
    try:
        tree = ast.parse(src, filename=rel_path)
    except SyntaxError:
        return []

    violations = []
    for node in ast.walk(tree):
        _check_owner_calls(node, rel_path, violations)
        _check_hook_safety(node, rel_path, violations)
    return violations


def _file_imports(path):
    tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"), filename=str(path))
    names = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.extend(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.append(node.module.split(".")[0])
    return names


def check_scripts_claude_md(repo_root):
    scripts_dir = repo_root / "claude" / ".claude" / "scripts"
    claude_md = scripts_dir / "CLAUDE.md"
    if not claude_md.is_file():
        return []
    violations = []
    stdlib = getattr(sys, "stdlib_module_names", frozenset())
    for lineno, line in enumerate(claude_md.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        for match in PATH_REF_RE.finditer(line):
            rel = match.group(1)
            if not (scripts_dir / rel).exists():
                violations.append((lineno, "TL006", f"claude/.claude/scripts/CLAUDE.md:{lineno}: missing path `{rel}`"))
        for match in IMPORTS_NOTHING_RE.finditer(line):
            rel = match.group(1)
            target = scripts_dir / rel
            if target.is_file():
                imports = _file_imports(target)
                if imports:
                    msg = f"scripts/CLAUDE.md:{lineno}: `{rel}` claims 'imports nothing' but imports {imports}"
                    violations.append((lineno, "TL007", msg))
        for match in STDLIB_ONLY_RE.finditer(line):
            rel = match.group(1)
            target = scripts_dir / rel
            if target.is_file():
                non_std = [mod for mod in _file_imports(target) if mod not in stdlib]
                if non_std:
                    msg = f"scripts/CLAUDE.md:{lineno}: `{rel}` claims stdlib-only but imports {non_std}"
                    violations.append((lineno, "TL007", msg))
    return violations


def check_unreferenced_scripts(repo_root):
    scripts_dir = repo_root / "claude" / ".claude" / "scripts"
    tracked = subprocess.run(
        ["git", "-C", str(repo_root), "ls-files"],
        capture_output=True, text=True, check=False,
    )
    if tracked.returncode != 0:
        return []
    searchable = []
    for rel in tracked.stdout.splitlines():
        if rel.startswith("docs/changes/"):
            continue
        p = repo_root / rel
        if p.is_file():
            searchable.append((rel, p.read_text(encoding="utf-8", errors="replace")))

    violations = []
    for subdir in SCRIPT_SUBDIRS:
        folder = scripts_dir / subdir
        if not folder.is_dir():
            continue
        for script in sorted(folder.iterdir()):
            if not script.is_file() or script.name.startswith(".") or script.suffix == ".pyc":
                continue
            rel = script.relative_to(repo_root).as_posix()
            tokens = {script.name}
            if script.suffix == ".py":
                tokens.add(script.stem)
            referenced = any(
                other_rel != rel and any(tok in text for tok in tokens)
                for other_rel, text in searchable
            )
            if not referenced:
                violations.append((1, "TL008", f"{rel}: zero references across repo"))
    return violations


def check_folder_ceilings(repo_root):
    ceilings_file = repo_root / "tests" / "folder_ceilings.json"
    if not ceilings_file.is_file():
        return [(1, "TL009", "tests/folder_ceilings.json: missing per-folder ratchet config")]
    ceilings = json.loads(ceilings_file.read_text(encoding="utf-8"))
    scripts_dir = repo_root / "claude" / ".claude" / "scripts"
    violations = []
    for sub in sorted(scripts_dir.iterdir()):
        if not sub.is_dir() or sub.name == "__pycache__":
            continue
        cfg = ceilings.get(sub.name)
        if not isinstance(cfg, dict) or not str(cfg.get("reason", "")).strip():
            msg = f"claude/.claude/scripts/{sub.name}: missing ceiling or reason in tests/folder_ceilings.json"
            violations.append((1, "TL009", msg))
            continue
        files = [
            f for f in sorted(sub.rglob("*"))
            if f.is_file() and "__pycache__" not in f.parts and f.suffix != ".pyc"
        ]
        total_lines = sum(len(f.read_text(encoding="utf-8", errors="replace").splitlines()) for f in files)
        if len(files) > cfg["max_files"]:
            violations.append(
                (1, "TL009",
                 f"claude/.claude/scripts/{sub.name}: {len(files)} files exceeds ceiling {cfg['max_files']} "
                 f"(delete/merge a file or raise tests/folder_ceilings.json with a reason)")
            )
        if total_lines > cfg["max_lines"]:
            violations.append(
                (1, "TL009",
                 f"claude/.claude/scripts/{sub.name}: {total_lines} lines exceeds ceiling {cfg['max_lines']} "
                 f"(delete/merge lines or raise tests/folder_ceilings.json with a reason)")
            )
    return violations


def all_toolkit_scripts(repo_root):
    scripts = []
    for root in (repo_root / "claude" / ".claude" / "scripts", repo_root / "claude" / ".claude" / "skills"):
        if not root.is_dir():
            continue
        for p in sorted(root.rglob("*.py")):
            rel_parts = p.relative_to(root).parts
            if "__pycache__" in rel_parts or "synced" in rel_parts or any(part.startswith(".") for part in rel_parts):
                continue
            scripts.append(p)
    for extra in ("review/verify-log", "review/verify-prep"):
        p = repo_root / "claude" / ".claude" / "scripts" / extra
        if p.is_file():
            scripts.append(p)
    return scripts


def main(argv):
    repo_root = pathlib.Path(__file__).resolve().parent.parent
    paths = [pathlib.Path(arg) for arg in argv] if argv else all_toolkit_scripts(repo_root)
    violations = []
    for p in paths:
        if p.is_file():
            violations.extend(check_script_file(p, repo_root))
    if not argv:
        violations.extend(check_scripts_claude_md(repo_root))
        violations.extend(check_unreferenced_scripts(repo_root))
        violations.extend(check_folder_ceilings(repo_root))

    for _line, code, message in violations:
        print(f"{message} [{code}]")
    if violations:
        noun = "error" if len(violations) == 1 else "errors"
        print(f"Found {len(violations)} {noun}.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
