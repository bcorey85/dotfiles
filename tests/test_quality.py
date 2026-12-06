#!/usr/bin/env python3
"""Deterministic test-quality lint for dotfiles tests/scripts/.

Catches four tautological / change-detector test patterns:
  1. prose-pinning: reading toolkit markdown (SKILL.md, CLAUDE.md, orchestration.md,
     agents/*.md, skills/*.md) and asserting verbatim prose sentences.
  2. self-mocking: patching 2+ methods on the same object/module in a test that only
     asserts mock calls (or 4+ patches on the same object/module).
  3. private-helper: calling a `_private()` attribute directly on an imported module/object
     (excluding `self._*` and NamedTuple `_asdict`/`_replace`/`_make`).
  4. verbatim-wording: `assertEqual` with a multi-line prose string >= 120 chars and >= 18 words.

Exit 0 when clean, 1 when violations are found.
"""
import ast
import pathlib
import re
import sys
from collections import Counter

NAMEDTUPLE_PUBLIC = frozenset({"_asdict", "_replace", "_make", "_fields"})
TOOLKIT_MD_SIGNAL = re.compile(
    r"(CLAUDE_DIR|OPENCODE_AGENTS_DIR|CODE_SKILL_FILE|CODE_FORK_AGENT_FILE|CODE_PHASE_END_FILE"
    r"|SKILL\.md|CLAUDE\.md|orchestration\.md|agents/|skills/_shared/)"
)
PROSE_ASSERT_METHODS = frozenset({"assertIn", "assertNotIn", "assertEqual"})
MOCK_ASSERT_METHODS = frozenset(
    {
        "assert_called",
        "assert_called_once",
        "assert_called_with",
        "assert_called_once_with",
        "assert_any_call",
        "assert_has_calls",
        "assert_not_called",
    }
)
MOCK_ATTR_NAMES = frozenset({"call_args", "call_args_list", "call_count", "called"})


def is_prose_sentence(text):
    """True when text looks like a verbatim prose sentence (not a command, path, or structured template)."""
    stripped = text.strip()
    if len(stripped) < 45 or "\n" in stripped:
        return False
    words = [w for w in stripped.split() if any(ch.isalpha() for ch in w)]
    if len(words) < 8:
        return False
    return not stripped.startswith(("`", "#", "-", "*", "http://", "https://", "git ", "python3 ", "bash "))


def patch_target_name(call_node):
    """Return dotted name of the first argument to mock.patch.object(target, ...), else None."""
    if not isinstance(call_node.func, ast.Attribute) or call_node.func.attr != "object":
        return None
    owner = call_node.func.value
    is_patch = (isinstance(owner, ast.Name) and owner.id == "patch") or (
        isinstance(owner, ast.Attribute) and owner.attr == "patch"
    )
    if not is_patch or not call_node.args:
        return None
    try:
        return ast.unparse(call_node.args[0])
    except Exception:
        return None


def check_test_function(fn_node, file_reads_toolkit_md, rel_path):
    """Return list of (line, code, message) violations for one test_* function."""
    violations = []
    patch_targets = Counter()
    total_asserts = 0
    mock_asserts = 0

    for node in ast.walk(fn_node):
        if isinstance(node, ast.Assert):
            total_asserts += 1
        elif isinstance(node, ast.Call):
            target = patch_target_name(node)
            if target is not None:
                patch_targets[target] += 1

            if isinstance(node.func, ast.Attribute):
                attr = node.func.attr
                # 1. Direct _private() helper call on non-self receiver
                if (
                    attr.startswith("_")
                    and not attr.startswith("__")
                    and attr not in NAMEDTUPLE_PUBLIC
                    and not (isinstance(node.func.value, ast.Name) and node.func.value.id == "self")
                ):
                    violations.append(
                        (
                            node.lineno,
                            "TQ003",
                            f"{rel_path}:{node.lineno}: private-helper call `.{attr}()` in {fn_node.name}",
                        )
                    )

                # Track mock vs non-mock assertions
                if attr in MOCK_ASSERT_METHODS:
                    total_asserts += 1
                    mock_asserts += 1
                elif attr.startswith("assert"):
                    total_asserts += 1
                    has_mock_ref = any(
                        isinstance(sub, ast.Attribute) and sub.attr in MOCK_ATTR_NAMES for sub in ast.walk(node)
                    )
                    if has_mock_ref:
                        mock_asserts += 1

                # 2. Full-paragraph exact-message equality (skip structured markdown docs starting with `# `)
                if attr == "assertEqual":
                    for arg in node.args[:2]:
                        if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                            val = arg.value
                            if (
                                "\n" in val
                                and not val.lstrip().startswith("# ")
                                and len(val) >= 120
                                and len(val.split()) >= 18
                            ):
                                violations.append(
                                    (
                                        node.lineno,
                                        "TQ004",
                                        f"{rel_path}:{node.lineno}: verbatim multi-line prose assertEqual "
                                        f"({len(val)} chars) in {fn_node.name}",
                                    )
                                )

                # 3. Markdown prose-pinning in files reading toolkit markdown
                if file_reads_toolkit_md and attr in PROSE_ASSERT_METHODS:
                    for arg in node.args[:2]:
                        if (
                            isinstance(arg, ast.Constant)
                            and isinstance(arg.value, str)
                            and is_prose_sentence(arg.value)
                        ):
                            violations.append(
                                (
                                    node.lineno,
                                    "TQ001",
                                    f"{rel_path}:{node.lineno}: verbatim markdown prose-pinning in {fn_node.name}",
                                )
                            )

    # 4. Self-mocking: 2+ patch.object on the same target with mock-only assertions, or 4+ patches on the same target
    if patch_targets:
        top_target, top_count = patch_targets.most_common(1)[0]
        if top_count >= 4:
            violations.append(
                (
                    fn_node.lineno,
                    "TQ002",
                    f"{rel_path}:{fn_node.lineno}: self-mocking test ({top_count} patches on "
                    f"`{top_target}`, max 3) in {fn_node.name}",
                )
            )
        elif top_count >= 2 and mock_asserts > 0 and mock_asserts >= total_asserts:
            violations.append(
                (
                    fn_node.lineno,
                    "TQ002",
                    f"{rel_path}:{fn_node.lineno}: self-mocking mock-only test ({top_count} patches on "
                    f"`{top_target}`) in {fn_node.name}",
                )
            )

    return violations


def check_file(path, repo_root):
    try:
        rel_path = path.resolve().relative_to(repo_root.resolve()).as_posix()
    except ValueError:
        rel_path = str(path)
    if not (rel_path.startswith("tests/scripts/test_") and rel_path.endswith(".py")):
        return []
    src = path.read_text(encoding="utf-8", errors="replace")
    try:
        tree = ast.parse(src, filename=str(path))
    except SyntaxError:
        return []

    # Only flag prose-pinning in files that read toolkit markdown directly (and don't run scripts via subprocess)
    reads_toolkit_md = (
        bool(TOOLKIT_MD_SIGNAL.search(src))
        and ".read_text(" in src
        and "subprocess." not in src
        and "run_script(" not in src
        and "run_hook(" not in src
    )

    violations = []
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
            violations.extend(check_test_function(node, reads_toolkit_md, rel_path))
    return violations


MAX_SCRIPT_LOC = 1000
MAX_CLAUDE_MD_LINES = 60
MAX_CODER_CORE_WORDS = 1310


def check_size_caps(repo_root):
    """Enforce hard <= 1000 LOC on toolkit scripts (zero allowlists) and startup-context ceilings."""
    violations = []
    for folder in (repo_root / "claude" / ".claude" / "scripts", repo_root / "claude" / ".claude" / "skills"):
        if not folder.is_dir():
            continue
        for script in sorted(folder.rglob("*.py")):
            if "__pycache__" in script.parts or "synced" in script.parts:
                continue
            lines = len(script.read_text(encoding="utf-8", errors="replace").splitlines())
            if lines > MAX_SCRIPT_LOC:
                rel = script.relative_to(repo_root)
                violations.append((1, "size-cap", f"{rel}: {lines} lines (max {MAX_SCRIPT_LOC})"))
    claude_md = repo_root / "claude" / ".claude" / "CLAUDE.md"
    if claude_md.is_file():
        lines = len(claude_md.read_text(encoding="utf-8", errors="replace").splitlines())
        if lines > MAX_CLAUDE_MD_LINES:
            violations.append((1, "size-cap", f"claude/.claude/CLAUDE.md: {lines} lines (max {MAX_CLAUDE_MD_LINES})"))
    coder_core = repo_root / "claude" / ".claude" / "skills" / "coder-core" / "SKILL.md"
    if coder_core.is_file():
        words = len(coder_core.read_text(encoding="utf-8", errors="replace").split())
        if words > MAX_CODER_CORE_WORDS:
            msg = f"claude/.claude/skills/coder-core/SKILL.md: {words} words (max {MAX_CODER_CORE_WORDS})"
            violations.append((1, "size-cap", msg))
    return violations


def main(argv):
    repo_root = pathlib.Path(__file__).resolve().parent.parent
    paths = (
        [pathlib.Path(arg) for arg in argv]
        if argv
        else sorted((repo_root / "tests" / "scripts").glob("test_*.py"))
    )

    all_violations = [] if argv else check_size_caps(repo_root)
    for path in paths:
        if path.is_dir():
            for child in sorted(path.glob("test_*.py")):
                all_violations.extend(check_file(child, repo_root))
        elif path.is_file():
            all_violations.extend(check_file(path, repo_root))

    for _line, code, message in all_violations:
        print(f"{message} [{code}]")
    if all_violations:
        noun = "error" if len(all_violations) == 1 else "errors"
        print(f"Found {len(all_violations)} {noun}.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
