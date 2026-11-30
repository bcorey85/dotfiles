"""import_statements.py: the names an import statement brings in, and the files it can mean. Standard library,
`code_text` and `declared_names` only.

Reads Python `from ... import`, the JS family (`import`, `export ... from`, `require`) and Rust `use`. One reader per
language gives ImportStatement rows; `imported_files` resolves a row against the module paths of a tree.
JS and Rust text is read with comments and multi-line string bodies (JS template literals, Rust strings and raw
strings) blanked, so import text inside them is no statement; a stray backtick or quote may hide later imports.
Three shapes are not blanked, so import text inside them still reads as a statement: a JS template literal nested in
another (inside a `${...}`), a quoted JS string continued with backslash-newline, and a nested Rust block comment
(blanking ends at the first `*/`).
Raises ImportReadError on text that does not parse."""
import ast
import pathlib
import posixpath
import re
import warnings
from typing import NamedTuple

import code_text
from declared_names import JS_SUFFIXES

PYTHON, JS, RUST = "python", "js", "rust"
TAIL, RELATIVE, CRATE = "tail", "relative", "crate"
BOM = "\ufeff"
INDEX_NAMES = {PYTHON: "__init__", JS: "index", RUST: "mod"}
RUST_ROOT_NAMES = ("lib", "main")
LONE_ALIAS_SIGNS = ("@", "~", "#")

_CLAUSE_CHARACTER = r"(?:(?!^[ \t]*(?:import|export)\b)[\w$\s,*{}])"
JS_FROM = re.compile(
    rf"^[ \t]*(?:import|export)\b\s*(?:type\s+(?!from\b))?(?P<clause>{_CLAUSE_CHARACTER}*?)\bfrom\s*"
    r"""['"](?P<spec>[^'"\n]+)['"]""", re.MULTILINE)
JS_REQUIRE = re.compile(
    r"""^[ \t]*(?:const|let|var)\s+(?P<clause>\{[^}'";(]*\})\s*=\s*require\(\s*['"](?P<spec>[^'"\n]+)['"]\s*\)""",
    re.MULTILINE)
RUST_USE = re.compile(r"^[ \t]*(?:pub(?:\([^)]*\))?\s+)?use\s+(?P<tree>[^;]*);", re.MULTILINE)
BRACED = re.compile(r"\{([^}]*)\}")
WORD = re.compile(r"[\w$]+")


class ImportReadError(Exception):
    pass


class ImportStatement(NamedTuple):
    line: int            # 1-based
    names: frozenset     # names as the source module calls them
    anchor: str          # TAIL, RELATIVE or CRATE
    ups: int             # folders up from the importer's module folder; RELATIVE only
    segments: tuple      # module path after the anchor


def language(suffix):
    """`python`, `js` or `rust` for a file suffix with a reader; None for any other."""
    if suffix == ".py":
        return PYTHON
    if suffix in JS_SUFFIXES:
        return JS
    if suffix == ".rs":
        return RUST
    return None


def _line_of(text, position):
    return text.count("\n", 0, position) + 1


def _python_statements(text):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError, MemoryError) as error:
        raise ImportReadError(f"does not parse as Python: {error}") from error
    statements = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.ImportFrom):
            continue
        names = frozenset(alias.name for alias in node.names if alias.name != "*")
        if not names:
            continue
        segments = tuple(node.module.split(".")) if node.module else ()
        anchor = TAIL if node.level == 0 else RELATIVE
        ups = max(node.level - 1, 0)
        statements.append(ImportStatement(node.lineno, names, anchor, ups, segments))
    return statements


def _clause_names(clause):
    """The names a JS import clause brings in: the default name and the braced names, `type`, `as` and `:` cut."""
    names = set()
    outside = BRACED.sub("", clause)
    for part in outside.split(","):
        word = part.strip()
        if WORD.fullmatch(word):
            names.add(word)
    for group in BRACED.findall(clause):
        for part in group.split(","):
            item = re.sub(r"^type\s+", "", part.strip())
            found = WORD.match(item)
            if found:
                names.add(found.group(0))
    return frozenset(names)


def _cut_js_tail(segments):
    """The segments, as a tuple, with a known JS suffix cut from the last, then a last `index` cut."""
    cut = list(segments)
    if cut:
        for suffix in JS_SUFFIXES:
            cut[-1] = cut[-1].removesuffix(suffix)
    if cut and cut[-1] == INDEX_NAMES[JS]:
        cut.pop()
    return tuple(cut)


def _relative_js(line, names, spec):
    parts = spec.split("/")
    ups = 0
    while ups < len(parts) and parts[ups] == "..":
        ups += 1
    rest = [part for part in parts[ups:] if part not in ("", ".")]
    segments = _cut_js_tail(rest)
    return ImportStatement(line, names, RELATIVE, ups, segments)


def _tail_js(line, names, spec):
    parts = spec.split("/")
    first = parts[0]
    if first.startswith("@") and len(first) > 1:
        return None
    if first.startswith(LONE_ALIAS_SIGNS):
        parts = parts[1:]
    if not parts:
        return None
    if len(parts) == 1 and first not in LONE_ALIAS_SIGNS:
        return None
    segments = _cut_js_tail(parts)
    return ImportStatement(line, names, TAIL, 0, segments)


def _js_statement(line, names, spec):
    if not names:
        return None
    if spec in (".", "..") or spec.startswith(("./", "../")):
        return _relative_js(line, names, spec)
    return _tail_js(line, names, spec)


def _js_statements(text):
    statements = []
    for pattern in (JS_FROM, JS_REQUIRE):
        for match in pattern.finditer(text):
            names = _clause_names(match.group("clause"))
            line = _line_of(text, match.start())
            statement = _js_statement(line, names, match.group("spec"))
            if statement:
                statements.append(statement)
    return statements


def _use_path(text):
    without_alias = re.sub(r"\s+as\s+\w+\s*$", "", text.strip())
    return [part.strip() for part in without_alias.split("::") if part.strip()]


def _expand_use(tree):
    """Every path of a `use` tree as a list of segments, braces expanded."""
    tree = tree.strip()
    brace = tree.find("{")
    if brace < 0:
        return [_use_path(tree)]
    close = tree.rfind("}")
    if close < brace:
        raise ImportReadError(f"a `use` tree has an unclosed brace: {tree[:60]!r}")
    prefix = _use_path(tree[:brace])
    paths = []
    for part in code_text.split_arguments(tree, brace + 1, multiline=True):
        item = part.strip()
        if item:
            paths.extend(prefix + rest for rest in _expand_use(item))
    return paths


def _rust_statement(line, path):
    parts = list(path)
    if not parts:
        return None
    leaf = parts.pop()
    if leaf in ("*", "self"):
        return None
    names = frozenset({leaf})
    if parts[:1] == ["crate"]:
        return ImportStatement(line, names, CRATE, 0, tuple(parts[1:]))
    if parts[:1] == ["self"]:
        return ImportStatement(line, names, RELATIVE, 0, tuple(parts[1:]))
    ups = 0
    while ups < len(parts) and parts[ups] == "super":
        ups += 1
    if ups:
        return ImportStatement(line, names, RELATIVE, ups, tuple(parts[ups:]))
    return ImportStatement(line, names, TAIL, 0, tuple(parts))


def _rust_statements(text):
    statements = []
    for match in RUST_USE.finditer(text):
        line = _line_of(text, match.start())
        try:
            paths = _expand_use(match.group("tree"))
        except RecursionError as error:
            raise ImportReadError(f"a `use` tree nests too deeply at line {line}") from error
        for path in paths:
            statement = _rust_statement(line, path)
            if statement:
                statements.append(statement)
    return statements


def import_statements(text, suffix):
    """The ImportStatements of a file's text, by line; [] for a suffix with no reader."""
    readers = {PYTHON: _python_statements, JS: _js_statements, RUST: _rust_statements}
    language_name = language(suffix)
    reader = readers.get(language_name)
    if reader is None:
        return []
    text = text.removeprefix(BOM)
    if language_name == JS:
        text = code_text.blank_slash_comments(text, quotes="'\"", block_quotes="`")
    if language_name == RUST:
        text = code_text.blank_slash_comments(text, quotes="", block_quotes='"', rust=True)
    return sorted(reader(text), key=lambda statement: statement.line)


def language_of_path(path):
    return language(pathlib.PurePosixPath(path).suffix)


def module_path(path):
    """The path without its suffix; a last `index` (JS), `__init__` (Python) or `mod` (Rust) is cut."""
    pure = pathlib.PurePosixPath(path)
    parts = list(pure.with_suffix("").parts)
    if parts and parts[-1] == INDEX_NAMES.get(language(pure.suffix)):
        parts.pop()
    return "/".join(parts)


def modules_of(paths, language_name):
    """{module_path: [files]} of the paths of that language, each list sorted."""
    modules = {}
    for path in sorted(paths):
        if language_of_path(path) == language_name:
            modules.setdefault(module_path(path), []).append(path)
    return modules


def _importer_folder(importer_path, language_name):
    """The folder parts a relative import starts from."""
    if language_name != RUST:
        return list(pathlib.PurePosixPath(importer_path).parent.parts)
    parts = [part for part in module_path(importer_path).split("/") if part]
    if parts and parts[-1] in RUST_ROOT_NAMES:
        parts.pop()
    return parts


def _module_files(modules, key, importer_path):
    """The files of the module at the key; for Rust also those of the crate root file (`lib`, `main`) in that
    folder."""
    files = list(modules.get(key, []))
    if language_of_path(importer_path) == RUST:
        for root_name in RUST_ROOT_NAMES:
            root_key = f"{key}/{root_name}" if key else root_name
            files.extend(modules.get(root_key, []))
    return files


def _relative_files(statement, importer_path, modules):
    folder = _importer_folder(importer_path, language_of_path(importer_path))
    if statement.ups > len(folder):
        return []
    start = folder[:len(folder) - statement.ups]
    joined = "/".join(part for part in [*start, *statement.segments] if part)
    normalized = posixpath.normpath(joined)
    if normalized == ".." or normalized.startswith("../"):
        return []
    key = "" if normalized == "." else normalized
    return _module_files(modules, key, importer_path)


def _crate_files(statement, importer_path, modules):
    folders = importer_path.split("/")[:-1]
    if "src" not in folders:
        return []
    last_src = max(index for index, part in enumerate(folders) if part == "src")
    key = "/".join([*folders[:last_src + 1], *statement.segments])
    return _module_files(modules, key, importer_path)


def _comparable_key(key, language_name):
    if language_name != RUST:
        return key
    parts = [part.replace("-", "_") for part in key.split("/") if part != "src"]
    if parts and parts[-1] in RUST_ROOT_NAMES:
        parts.pop()
    return "/".join(parts)


def _tail_files(statement, importer_path, modules):
    joined = "/".join(statement.segments)
    if not joined:
        return []
    language_name = language_of_path(importer_path)
    files = []
    for key, key_files in modules.items():
        comparable = _comparable_key(key, language_name)
        if comparable == joined or comparable.endswith("/" + joined):
            files.extend(key_files)
    return files


def imported_files(statement, importer_path, modules):
    """Every file the statement can mean, sorted, given {module_path: [files]} of the importer's language."""
    resolvers = {RELATIVE: _relative_files, CRATE: _crate_files, TAIL: _tail_files}
    files = resolvers[statement.anchor](statement, importer_path, modules)
    return sorted(set(files))
