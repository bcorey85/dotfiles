#!/usr/bin/env python3
"""spec_surfaces.py: the surface checks /eng-spec runs on a saved spec before it is final.

  research <task dir>                          a view or serializer `02-research.md` cites that reaches a row-writing
                                               model method, or such a model method, when no phase of `spec.md` names
                                               it or anything it reaches; outside Python, a cited View or Serializer
                                               name no phase names
  census <task dir> [--access] [--lock M,...]  for an access or visibility rule, the generic endpoints that pick their
                                               model from a type field; for a lock or invariant rule on models M, the
                                               methods of M that write a row and the copy paths in M's app
  parity <task dir>                            for each endpoint or function a phase cites: a create handler, and
                                               unless a queryset handler changes, an update or destroy handler, that no
                                               phase changes while a phase changes the read side, and a serializer
                                               built with no context

A surface is placed when a phase names it in backticks or cites a line inside it, and excluded when a `What We're NOT
Doing` item names it in backticks and gives a reason. Exit 0 clean, 1 one line per surface to place or exclude, 2 bad
input.

The research check reads names in any language; the code side of every check reads Python with Django and Django
REST names (lib/python_surfaces.py), and the census and parity checks find nothing in other languages."""

import argparse
import pathlib
import re
import sys
from typing import NamedTuple

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(SCRIPTS_DIR / folder) for folder in ("code", "lib")]
import plan_format
import plan_sections
import python_surfaces
import script_utils
import source_paths
from plan_sections import RESEARCH_FILE_NAME, SPEC_FILE_NAME

# Tells a bare `models.py` from a dotted name such as `Class.method`.
SOURCE_SUFFIXES = (
    ".py",
    ".go",
    ".rs",
    ".rb",
    ".java",
    ".kt",
    ".php",
    ".sql",
    ".sh",
    ".md",
    ".yaml",
    ".yml",
    ".toml",
    *source_paths.PACKAGE_SUFFIXES,
    *source_paths.UI_SUFFIXES,
)
# A code span followed by a line citation: `name` :12, `name` (`path:12`), `name` (`:12-14`), `name` (12).
RESEARCH_CITATION = re.compile(r"`(?P<code>[^`\n]+)`\s*(?:\(\s*`?(?:[\w./-]*:)?|:)\d+")
IDENTIFIER = re.compile(r"^[A-Za-z_][\w.:]*")
VIEW_NAME = re.compile(r"^[A-Z]\w*(View|ViewSet|List|Detail|Controller|Handler|Endpoint)$")
SERIALIZER_NAME = re.compile(r"^[A-Z]\w*Serializer$")
PATH_CITATION = re.compile(r"^(?P<path>[\w./-]+\.\w+)(?::(?P<line>\d+)(?:-\d+)?)?$")
LINE_CITATION = re.compile(r"^:(?P<line>\d+)(?:-\d+)?$")
CLASS_NAME = re.compile(r"^(?P<cls>[A-Z]\w*)(?:\.(?P<method>\w+))?(?:\(.*\))?$")
ENDPOINT_SUFFIX = re.compile(r"(List|Detail|View|ViewSet|Mixin|API)+$")
CREATE_WORDS = re.compile(r"\b(create|creates|post|upload|uploads|perform_create|add|adds)\b", re.I)
UPDATE_WORDS = re.compile(
    r"\b(update|updates|patch|patches|put|edit|edits|delete|deletes|destroy|destroys|"
    r"perform_update|perform_destroy|partial_update)\b",
    re.I,
)
CONTEXT_WORD = re.compile(r"\bcontext\b", re.I)
REASON_WORDS = 3


class InputError(Exception):
    """A task folder or argument the checks cannot read."""


class ChangedClasses(NamedTuple):
    create: set
    update: set


class Finding(NamedTuple):
    key: str
    name: str
    message: str


def word_pattern(name):
    return re.compile(rf"(?<![\w]){re.escape(name)}(?![\w])")


def names_file(path_match):
    path = path_match.group("path")
    return "/" in path or bool(path_match.group("line")) or path.lower().endswith(SOURCE_SUFFIXES)


class Spec:
    """A saved spec's phase sections, the code lines each phase cites, and its exclusion items."""

    def __init__(self, spec_path, index):
        self.lines = spec_path.read_text(encoding="utf-8").splitlines()
        spans, failures = plan_sections.phase_spans(self.lines)
        if failures:
            failure = failures[0]
            raise InputError(f"{spec_path}:{failure['line']}: {failure['detail']}")
        if not spans:
            raise InputError(f"{spec_path}: no `## Phase <n>` section")
        self.phases = [(phase_id, self.lines[span["start"] : span["end"]]) for phase_id, span in spans]
        self.phase_lines = [line for _, lines in self.phases for line in lines]
        self.exclusions = plan_sections.not_doing_items(self.lines)
        self.index = index
        self.citations = {phase_id: self._phase_citations(lines) for phase_id, lines in self.phases}

    def cited_line_count(self):
        return sum(len(cited) for cited in self.citations.values())

    def _phase_citations(self, lines):
        """(path, line, phase line text) for every line a phase cites, and (definition, text) for every class or
        Class.method a phase names in backticks."""
        cited = []
        current_file = None
        for text in lines:
            target = current_file
            for span in script_utils.backticked_spans(text):
                path_match = PATH_CITATION.match(span)
                resolved = self.index.resolve_path(path_match.group("path")) if path_match else None
                if path_match and (resolved or names_file(path_match)):
                    target = resolved
                    if plan_sections.FILE_ENTRY.match(text):
                        current_file = resolved
                    if resolved and path_match.group("line"):
                        cited.append((resolved, int(path_match.group("line")), text))
                    continue
                line_match = LINE_CITATION.match(span)
                if line_match and target:
                    cited.append((target, int(line_match.group("line")), text))
                    continue
                cited.extend((d.path, d.line, text) for d in self._named_definitions(span))
        return cited

    def _named_definitions(self, span):
        name = CLASS_NAME.match(span)
        if not name:
            return []
        classes = self.index.classes(name.group("cls"))
        if len(classes) != 1:
            return []
        if not name.group("method"):
            return classes
        return [m for m in self.index.methods_of(classes[0]) if m.name == name.group("method")]

    def placed(self, name, definitions=()):
        """Whether a phase names the surface in backticks or cites a line inside one of its definitions."""
        pattern = word_pattern(name)
        if any(pattern.search(span) for line in self.phase_lines for span in script_utils.backticked_spans(line)):
            return True
        return any(
            d.path == path and d.line <= line <= d.end
            for cited in self.citations.values()
            for path, line, _ in cited
            for d in definitions
        )

    def excluded(self, name):
        pattern = word_pattern(name)
        for item in self.exclusions:
            named = [span for span in script_utils.backticked_spans(item) if pattern.search(span)]
            reason = script_utils.without_backticked_spans(item).split()
            if named and len(reason) >= REASON_WORDS:
                return True
        return False

    def settled(self, name, definitions=()):
        return self.placed(name, definitions) or self.excluded(name)


def research_citations(text):
    """(name, line number) for every code span the research file cites with a line, once per name."""
    seen = {}
    for number, line in enumerate(text.splitlines(), 1):
        for match in RESEARCH_CITATION.finditer(line):
            identifier = IDENTIFIER.match(match.group("code"))
            if not identifier:
                continue
            name = re.split(r"\.|::", identifier.group(0).rstrip(".:"))[-1]
            if name:
                seen.setdefault(name, number)
    return list(seen.items())


def research_surface(index, name):
    """The definitions a cited name resolves to that count as a view, serializer or model method, or None when it
    resolves to none of them."""
    found = []
    for definition in index.by_name.get(name, []):
        if definition.kind == "class" and (SERIALIZER_NAME.match(name) or python_surfaces.is_endpoint(definition.node)):
            found.append(definition)
        if definition.kind == "def" and name in index.writing_model_methods and python_surfaces.writes_rows(definition):
            found.append(definition)
    return found


def check_research(spec, index, research_text):
    problems = []
    for name, number in research_citations(research_text):
        if not index.by_name.get(name):
            if (VIEW_NAME.match(name) or SERIALIZER_NAME.match(name)) and not spec.settled(name):
                problems.append(f"research: `{name}` ({RESEARCH_FILE_NAME}:{number}) is in no phase")
            continue
        definitions = research_surface(index, name)
        if not definitions or spec.settled(name, definitions):
            continue
        reached = set().union(*(index.reach(d) for d in definitions))
        model_calls = sorted(reached & index.writing_model_methods)
        is_model_method = any(d.kind == "def" for d in definitions)
        if not (model_calls or is_model_method):
            continue
        handed_to = [other for other in reached if other in index.writing_model_methods or index.classes(other)]
        if any(spec.placed(other) for other in handed_to):
            continue
        via = f", reaches {', '.join(model_calls[:4])}" if model_calls else ""
        problems.append(
            f"research: `{name}` ({RESEARCH_FILE_NAME}:{number}{via}) is in no phase, nor is anything it reaches"
        )
    return problems


def census_surfaces(index, access, lock_models):
    """(rule, name, definitions) for every surface the rule kinds list, once per name and model class."""
    surfaces = {}
    if access:
        for cls in index.generic_endpoints():
            surfaces.setdefault(("access", cls.name, ""), []).append(cls)
    for model_name in lock_models:
        models = index.model_classes(model_name)
        if not models:
            raise InputError(f"--lock {model_name}: no model class of that name in a models module")
        for model in models:
            for method in index.methods_of(model):
                if python_surfaces.writes_rows(method):
                    surfaces.setdefault((f"lock {model_name}", method.name, model.place), []).append(method)
            for copier in index.copy_paths(index.app_folder(model)):
                surfaces.setdefault((f"copy {model_name}", copier.name, model.place), []).append(copier)
    merged = {}
    for (rule, name, _), definitions in surfaces.items():
        places = tuple(d.place for d in definitions)
        merged.setdefault((name, places), (rule, definitions))
    return [(rule, name, definitions) for (name, _), (rule, definitions) in merged.items()]


def check_census(spec, index, access, lock_models):
    problems = []
    for rule, name, definitions in census_surfaces(index, access, lock_models):
        if spec.settled(name, definitions):
            continue
        bases = [base for d in definitions if d.kind == "class" for base in index.local_bases(d)]
        if any(spec.settled(base.name, [base]) for base in bases):
            continue
        places = ", ".join(d.place for d in definitions[:3])
        problems.append(f"census ({rule}): `{name}` ({places}) is in no phase")
    return problems


def touched_definitions(index, cited):
    """{definition: [phase line texts]} for the innermost definition around each cited line."""
    touched = {}
    for path, line, text in cited:
        definition = index.enclosing(path, line)
        if definition is not None:
            touched.setdefault(definition, []).append(text)
    return touched


def names_write_path(lines, cls, words):
    stem = ENDPOINT_SUFFIX.sub("", cls.name) or cls.name
    return any(stem.lower() in line.lower() and words.search(line) for line in lines)


def changed_classes(index, touched_by_phase, handlers):
    """The classes whose handler among `handlers` any phase cites."""
    return {
        index.owner_class(definition)
        for touched in touched_by_phase.values()
        for definition in touched
        if definition.kind == "def" and definition.name in handlers
    }


def path_is_covered(index, spec, cls, changed, words):
    inherited_changed = any(base in changed for base in index.local_bases(cls))
    return cls in changed or inherited_changed or names_write_path(spec.phase_lines, cls, words)


def parity_message(phase_id, cls, methods, path_text):
    return (
        f"parity: Phase {phase_id} changes `{cls.name}` {', '.join(sorted(methods))} ({cls.place}) "
        f"but no phase changes its {path_text}"
    )


def read_only_classes(index, touched):
    """{class: changed handler names} for each endpoint class whose changed handlers are all reads."""
    by_class = {}
    for definition in touched:
        cls = index.owner_class(definition)
        if cls is not None and definition.kind == "def":
            by_class.setdefault(cls, set()).add(definition.name)
    return {cls: methods for cls, methods in by_class.items() if methods <= python_surfaces.READ_HANDLERS}


def parity_problems(index, spec, phase_id, touched, changed):
    problems = []
    for cls, methods in read_only_classes(index, touched).items():
        creates = python_surfaces.create_handlers(cls)
        if creates and not path_is_covered(index, spec, cls, changed.create, CREATE_WORDS):
            message = parity_message(phase_id, cls, methods, f"create path {creates[0]}")
            problems.append(Finding(cls.place, cls.name, message))
        writes = python_surfaces.update_handlers(cls)
        if methods & python_surfaces.QUERYSET_HANDLERS or not writes:
            continue
        if path_is_covered(index, spec, cls, changed.update, UPDATE_WORDS):
            continue
        message = parity_message(phase_id, cls, methods, f"update/destroy path {', '.join(writes)}")
        problems.append(Finding(f"{cls.place}:write", cls.name, message))
    return problems


def qualified_name(index, definition):
    cls = index.owner_class(definition)
    if cls is None:
        return definition.name
    return f"{cls.name}.{definition.name}"


def context_problems(index, phase_id, phase_lines, touched):
    problems = []
    for definition, texts in touched.items():
        if definition.kind != "def":
            continue
        lines = python_surfaces.serializers_without_context(definition)
        if not lines:
            continue
        naming = [line for line in phase_lines if word_pattern(definition.name).search(line)] + texts
        if any(CONTEXT_WORD.search(line) for line in naming):
            continue
        name = qualified_name(index, definition)
        message = (
            f"context: Phase {phase_id} changes `{name}` ({definition.path}:{lines[0]}), "
            "which builds a serializer with no context"
        )
        problems.append(Finding(definition.place, name, message))
    return problems


def check_parity(spec, index):
    problems = []
    seen = set()
    touched_by_phase = {phase_id: touched_definitions(index, cited) for phase_id, cited in spec.citations.items()}
    changed = ChangedClasses(
        changed_classes(index, touched_by_phase, python_surfaces.CREATE_HANDLERS),
        changed_classes(index, touched_by_phase, python_surfaces.UPDATE_HANDLERS),
    )
    for phase_id, phase_lines in spec.phases:
        touched = touched_by_phase[phase_id]
        found = parity_problems(index, spec, phase_id, touched, changed)
        found += context_problems(index, phase_id, phase_lines, touched)
        for finding in found:
            if finding.key in seen or spec.excluded(finding.name):
                continue
            seen.add(finding.key)
            problems.append(finding.message)
    return problems


def read_task(task_dir):
    task = pathlib.Path(task_dir)
    spec_path = task / SPEC_FILE_NAME
    if not spec_path.is_file():
        raise InputError(f"{spec_path}: no such file")
    root = plan_format.repo_root_for_plan(spec_path)
    if root is None:
        raise InputError(f"{task}: not inside a git work tree")
    try:
        index = python_surfaces.PythonIndex(root)
    except script_utils.GitCallError as error:
        raise InputError(str(error)) from error
    for unparsed in index.unparsed:
        print(f"not read: {unparsed}", file=sys.stderr)
    return task, Spec(spec_path, index), index


def run(args):
    task, spec, index = read_task(args.task_dir)
    if args.verb == "research":
        research_path = task / RESEARCH_FILE_NAME
        if not research_path.is_file():
            raise InputError(f"{research_path}: no such file")
        research_text = research_path.read_text(encoding="utf-8")
        if not research_citations(research_text):
            print(f"research: {RESEARCH_FILE_NAME} cites no name with a line, so nothing was checked", file=sys.stderr)
        return check_research(spec, index, research_text)
    if not index.paths:
        print(f"{args.verb}: no Python source in the repo, so nothing was checked", file=sys.stderr)
        return []
    if args.verb == "census":
        lock_models = [name.strip() for name in (args.lock or "").split(",") if name.strip()]
        if not args.access and not lock_models:
            print("census: no --access or --lock, so no rule kind to list", file=sys.stderr)
            return []
        return check_census(spec, index, args.access, lock_models)
    if not spec.cited_line_count():
        print("parity: no phase cites a line of the repo's Python, so nothing was checked", file=sys.stderr)
    return check_parity(spec, index)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("verb", choices=("research", "census", "parity"))
    parser.add_argument("task_dir")
    parser.add_argument("--access", action="store_true", help="census: the ticket has an access or visibility rule")
    parser.add_argument("--lock", help="census: models a lock or invariant rule guards, comma-separated")
    args = parser.parse_args(argv)
    try:
        problems = run(args)
    except InputError as error:
        print(f"spec_surfaces: {error}", file=sys.stderr)
        return 2
    for problem in problems:
        print(problem)
    if problems:
        print(
            f"{len(problems)} to place in a phase, or to exclude under What We're NOT Doing as "
            "- `<name>`: <reason>; then rerun",
            file=sys.stderr,
        )
        return 1
    print(f"{args.verb}: clean", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
