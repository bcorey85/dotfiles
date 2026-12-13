"""python_surfaces.py: the Python (Django and Django REST) side of code/spec_surfaces.py.

Reads every tracked .py file of a repo, minus tests and migrations, into one index of class and function
definitions, and answers what the spec checks ask of the code: what a definition hands work to, whether it writes or
copies a row, which classes are generic endpoints, which handlers create, and which serializers are built without a
context. The Django names it keys on are the constants below."""

import ast
import builtins
import pathlib
import re
import warnings
from typing import NamedTuple

import finding_paths
import python_calls
import script_utils
from source_paths import is_test_path

MODELS_PATH = re.compile(r"(^|/)models(\.py$|/)")
GENERIC_TOKENS = ("ContentType", "content_type", "model_type", "GenericForeignKey", "get_for_model")
ENDPOINT_BASE = re.compile(r"(View|ViewSet|API|Api)$")
HTTP_HANDLERS = {"get", "post", "put", "patch", "delete"}
READ_HANDLERS = {"get", "list", "retrieve", "get_queryset", "filter_queryset", "get_object"}
CREATE_HANDLERS = {"post", "create", "perform_create"}
CREATE_BASE = re.compile(r"Create|^ModelViewSet$")
QUERYSET_HANDLERS = {"get_queryset", "get_object"}
UPDATE_HANDLERS = {"put", "patch", "delete", "update", "partial_update", "destroy", "perform_update", "perform_destroy"}
UPDATE_BASE = re.compile(r"Update|Destroy|^ModelViewSet$")
ROW_WRITES = {"save", "delete", "bulk_create", "bulk_update"}
COPY_FIELDS = {"pk", "id"}
BUILTINS = set(dir(builtins))
REACH_STOP = {
    "save",
    "delete",
    "get",
    "filter",
    "all",
    "first",
    "exists",
    "count",
    "update",
    "create",
    "append",
    "items",
    "keys",
    "values",
    "pop",
    "is_valid",
    "get_serializer",
    "get_object",
    "get_queryset",
    "add",
    "extend",
    "setdefault",
    "select_related",
    "prefetch_related",
    "annotate",
    "order_by",
    "exclude",
    "distinct",
    "none",
    "atomic",
    "format",
    "join",
    "strip",
    "split",
    "lower",
    "upper",
    "replace",
}


class Definition(NamedTuple):
    name: str
    kind: str
    path: str
    line: int
    end: int
    owner: str
    node: ast.AST
    module_classes: frozenset

    @property
    def place(self):
        return f"{self.path}:{self.line}"


def _call_name(call):
    return python_calls.called_name(call) or ""


def _base_names(node):
    return [python_calls.expression_name(base) for base in node.bases]


def _calls(node):
    return [child for child in ast.walk(node) if isinstance(child, ast.Call)]


def _own_method_names(node):
    return {child.name for child in node.body if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))}


def _definition(node, kind, path, owner, module_classes):
    end = node.end_lineno or node.lineno
    return Definition(node.name, kind, path, node.lineno, end, owner, node, module_classes)


def _definitions_of(path, tree):
    module_classes = frozenset(node.name for node in tree.body if isinstance(node, ast.ClassDef))
    found = []

    def visit(node, owner):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                found.append(_definition(child, "class", path, owner, module_classes))
                visit(child, child.name)
                continue
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                found.append(_definition(child, "def", path, owner, module_classes))
                visit(child, "")
                continue
            visit(child, owner)

    visit(tree, "")
    return found


class PythonIndex:
    """Every class and function definition of the repo's tracked Python source, tests and migrations left out."""

    def __init__(self, root):
        self.root = pathlib.Path(root)
        self.definitions = []
        self.unparsed = []
        self.paths = []
        listing = script_utils.git_output(self.root, "ls-files", "-z", "*.py")
        if listing is None:
            raise script_utils.GitCallError(f"`git ls-files` failed in {self.root}")
        for path in listing.split("\0"):
            folders, _, name = path.rpartition("/")
            if not path or "migrations" in folders.split("/") or name == "conftest.py" or is_test_path(path):
                continue
            self._read(path)
        self.by_name = {}
        for definition in self.definitions:
            self.by_name.setdefault(definition.name, []).append(definition)
        model_methods = [d for d in self.definitions if d.kind == "def" and d.owner and MODELS_PATH.search(d.path)]
        self.writing_model_methods = {d.name for d in model_methods if writes_rows(d)}

    def _read(self, path):
        try:
            source = (self.root / path).read_text(encoding="utf-8")
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                tree = ast.parse(source)
        except (OSError, SyntaxError, UnicodeDecodeError, ValueError) as error:
            self.unparsed.append(f"{path}: {error}")
            return
        self.paths.append(path)
        self.definitions.extend(_definitions_of(path, tree))

    def resolve_path(self, cited):
        """The indexed path the cited path names: itself, or the one indexed path that ends with it; else None."""
        cited = cited.removeprefix("./")
        return finding_paths.matching_repo_path(cited, self.paths, self.root)

    def enclosing(self, path, line):
        """The innermost definition in the file whose lines hold the line, or None."""
        holding = [d for d in self.definitions if d.path == path and d.line <= line <= d.end]
        if not holding:
            return None
        return max(holding, key=lambda d: d.line)

    def owner_class(self, definition):
        """The class a method sits in, or the definition itself when it is a class; None for a module function."""
        if definition.kind == "class":
            return definition
        holding = [
            d for d in self.classes(definition.owner) if d.path == definition.path and d.line < definition.line <= d.end
        ]
        if not holding:
            return None
        return max(holding, key=lambda d: d.line)

    def classes(self, name):
        return [d for d in self.by_name.get(name, []) if d.kind == "class"]

    def methods_of(self, cls):
        return [
            d
            for d in self.definitions
            if d.path == cls.path and d.owner == cls.name and d.kind == "def" and cls.line < d.line <= cls.end
        ]

    def reach(self, definition):
        """The names the definition hands work to: methods it calls, its bases defined in its own module and its
        serializer_class."""
        called = {_call_name(call) for call in _calls(definition.node)}
        reached = {
            name
            for name in called
            if name[:1].islower()
            and name not in REACH_STOP
            and name not in BUILTINS
            and not name.startswith("validate")
        }
        if definition.kind == "class":
            reached.update(base for base in _base_names(definition.node) if base in definition.module_classes)
            reached.update(_serializer_class_names(definition.node))
        return reached

    def local_bases(self, cls):
        """The base classes of the class that its own module defines."""
        names = [base for base in _base_names(cls.node) if base in cls.module_classes]
        return [base for name in names for base in self.classes(name) if base.path == cls.path]

    def is_model(self, definition):
        return definition.kind == "class" and bool(MODELS_PATH.search(definition.path))

    def generic_endpoints(self):
        """Top-level classes outside models modules that serve requests and pick their model from a generic type
        field."""
        found = []
        for cls in self.definitions:
            if cls.kind != "class" or cls.owner or self.is_model(cls) or not is_endpoint(cls.node):
                continue
            source = ast.unparse(cls.node)
            if any(token in source for token in GENERIC_TOKENS):
                found.append(cls)
        return found

    def model_classes(self, name):
        """Every model class with this name; two apps may each define one."""
        return [cls for cls in self.classes(name) if self.is_model(cls)]

    def app_folder(self, cls):
        """The app folder a model class sits in: the folder of models.py, or the parent of a models/ package."""
        parts = cls.path.split("/")
        app_end = parts.index("models") if "models" in parts[:-1] else len(parts) - 1
        parts = parts[:app_end]
        return "/".join(parts) + "/" if parts else ""

    def copy_paths(self, folder):
        """Functions under the folder that copy a row by clearing its pk or id, and every override of their names in
        the same files."""
        copiers = [d for d in self.definitions if d.kind == "def" and d.path.startswith(folder) and _clears_pk(d.node)]
        names = {d.name for d in copiers}
        files = {d.path for d in copiers}
        return [d for d in self.definitions if d.kind == "def" and d.name in names and d.path in files]


def _serializer_class_names(node):
    names = set()
    for statement in node.body:
        if not isinstance(statement, ast.Assign):
            continue
        if any(isinstance(target, ast.Name) and target.id == "serializer_class" for target in statement.targets):
            names.add(python_calls.expression_name(statement.value))
    return names - {""}


def is_endpoint(node):
    if any(ENDPOINT_BASE.search(base) for base in _base_names(node)):
        return True
    return bool(_own_method_names(node) & HTTP_HANDLERS)


def _clears_pk(node):
    for child in ast.walk(node):
        if not isinstance(child, ast.Assign):
            continue
        if not (isinstance(child.value, ast.Constant) and child.value.value is None):
            continue
        if any(isinstance(target, ast.Attribute) and target.attr in COPY_FIELDS for target in child.targets):
            return True
    return False


def writes_rows(definition):
    """Whether the function saves, deletes, bulk-writes or copies a row."""
    calls = _calls(definition.node)
    if any(_call_name(call) in ROW_WRITES for call in calls):
        return True
    if any(_is_queryset_update(call) for call in calls):
        return True
    return _clears_pk(definition.node)


def _is_queryset_update(call):
    """A QuerySet.update(field=value) call; dict.update takes a positional mapping instead."""
    return _call_name(call) == "update" and not call.args and bool(call.keywords)


def create_handlers(cls):
    """The create handlers the endpoint class defines, or the base it inherits one from; empty when it has none."""
    own = _own_method_names(cls.node) & CREATE_HANDLERS
    if own:
        return sorted(own)
    return [base for base in _base_names(cls.node) if CREATE_BASE.search(base)][:1]


def update_handlers(cls):
    """The update and destroy handlers the endpoint class defines, then the bases it inherits them from."""
    own = sorted(_own_method_names(cls.node) & UPDATE_HANDLERS)
    inherited = [base for base in _base_names(cls.node) if UPDATE_BASE.search(base)]
    return own + inherited


def serializers_without_context(definition):
    """Line numbers of the calls in the definition that build a serializer with no context keyword."""
    lines = []
    for call in _calls(definition.node):
        name = _call_name(call)
        if not (name.endswith("Serializer") or name == "serializer_class"):
            continue
        if any(keyword.arg == "context" for keyword in call.keywords):
            continue
        lines.append(call.lineno)
    return lines
