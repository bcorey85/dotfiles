"""The importer check of a plan: a symbol that an open, non-closing phase deletes, renames or re-signs, and
that a file of the same File entry defines in the plan's base tree, must not be imported by a file that
neither the phase nor an earlier phase lists. Importers are read from import statements (Python, JS family,
Rust `use`), by resolved module path; an ambiguous module path is not flagged.
A plan with no symbol never reads the base tree. Fail-open: input the check cannot read gives one not-read
line and keeps the failures already found."""
import pathlib
import re
import sys
from typing import NamedTuple

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(SCRIPTS_DIR / "lib"), str(SCRIPTS_DIR / "code")]
import git_tree_files
import import_statements
import path_summary
import plan_file_entries
import script_utils
from declared_names import declares
from git_tree_files import GitTreeError
from plan_base import CheckRows, base_not_read, located_row, not_read_line, open_phases

IDENTIFIER = r"[A-Za-z_]\w*"
ARGUMENTS = r"\([^`]*\)"
SPAN = rf"`{IDENTIFIER}(?:{ARGUMENTS})?`"
SPAN_NAME = re.compile(rf"`({IDENTIFIER})(?:{ARGUMENTS})?`")
VERBS = (r"delet(?:e|es|ed|ing)|remov(?:e|es|ed|ing)|drop(?:s|ped|ping)?|renam(?:e|es|ed|ing)|re-?sign(?:s|ed|ing)?"
         r"|chang(?:e|es|ed|ing)(?:\s+the)?\s+signature\s+of")
FILLERS = (r"the|both|all|its|their|two|three|old|unused|now-unused|dead|exported|exports?|helpers?|functions?|types?"
           r"|class(?:es)?|consts?|constants?|hooks?|components?")
SEPARATOR = r"\s*(?:,\s*and\b|,|\band\b|\+|/)\s*(?:the\s+)?"
LIST_FORM = re.compile(rf"\b(?:{VERBS})\s+(?:(?:{FILLERS})\s+)*(?P<list>{SPAN}(?:{SEPARATOR}{SPAN})*)",
                       re.IGNORECASE)
MORE_SPANS = re.compile(rf"(?:{SEPARATOR}`[^`]+`)*")
USE_NOUNS = r"call(?:[\s-]*sites?)?|caller|consumer|usage|use|import(?:er)?|re-?export|reference|mock|(?:unit\s+)?test"
USE_NOUN_BEFORE = re.compile(rf"\b(?:{USE_NOUNS})s?\s+(?:of|for|to)\s+(?:the\s+)?$", re.IGNORECASE)
POSSESSIVE = r"['\N{RIGHT SINGLE QUOTATION MARK}]s"
LEFT_OUT_AFTER = re.compile(
    rf"(?:\s*(?:where|if|imports?|from)\b|\s*{POSSESSIVE}\b"
    rf"|\s+(?:{USE_NOUNS}|parameter|param|argument|arg|prop|field|row)s?\b)", re.IGNORECASE)
USE_OF_SYMBOL_AFTER = re.compile(rf"(?:{POSSESSIVE})?\s+(?:{USE_NOUNS})s?\b", re.IGNORECASE)
NEGATOR = re.compile(
    r"\b(?:not|never|cannot|without|neither|nothing|no|none|nobody|avoid(?:s|ing)?)\b"
    r"|n['\N{RIGHT SINGLE QUOTATION MARK}]t\b|\binstead\s+of\b|\brather\s+than\b", re.IGNORECASE)
ABBREVIATION = re.compile(r"\b(?:e\.g|i\.e|etc|vs|cf)\.")
CLAUSE_END = re.compile(r"[.;:](?=[*_)\]\"']*(?:\s|$))")
RESIGN_VERBS = r"becomes|gains|loses|now\s+takes"
RESIGN_FORM = re.compile(
    rf"(?P<span>`(?P<name>{IDENTIFIER})(?:{ARGUMENTS})`)[^`.]{{0,40}}?\b(?P<verb>{RESIGN_VERBS})\b(?!\s+(?:no|nothing|none|neither)\b)",
    re.IGNORECASE)


class PlanSymbol(NamedTuple):
    line: int            # 1-based plan line of the first mention
    name: str


class PhaseWork(NamedTuple):
    number: str
    entry: object        # the FileEntry that holds the symbols
    symbols: list
    sections: list       # the phase's section last, the sections of the earlier phases before it


class Importer(NamedTuple):
    path: str
    line: int
    defining_file: str


def is_negated(line, position):
    """True when a negator stands earlier in the clause of the line that ends at the position; a clause starts at
    the line start or after the last `.`, `;` or `:` outside backticks that is followed by a blank or the end,
    closing marks such as `**` or `)` skipped (so `util.ts` and `v1.2` do not end it); the dot of an
    `ABBREVIATION` never ends one."""
    text_before = re.sub(r"`[^`]*`", "``", line[:position])
    without_abbreviations = ABBREVIATION.sub("", text_before)
    clause = CLAUSE_END.split(without_abbreviations)[-1]
    return bool(NEGATOR.search(clause))


def symbol_names(line):
    """The symbols one plan line says a phase deletes, renames or re-signs, in order, with no repeat."""
    names = []
    for match in LIST_FORM.finditer(line):
        after_list = MORE_SPANS.match(line, match.end()).end()
        if LEFT_OUT_AFTER.match(line, after_list) or is_negated(line, match.start()):
            continue
        listed_names = SPAN_NAME.findall(match.group("list"))
        names.extend(listed_names)
    for match in RESIGN_FORM.finditer(line):
        if USE_OF_SYMBOL_AFTER.match(line, match.end("span")):
            continue
        if USE_NOUN_BEFORE.search(line[:match.start("span")]):
            continue
        if is_negated(line, match.start("verb")):
            continue
        names.append(match.group("name"))
    return list(dict.fromkeys(names))


def entry_symbols(plan_lines, file_entry, fenced):
    """The PlanSymbols of the non-fenced lines of a FileEntry block."""
    first_line = {}
    for index in range(file_entry.start, file_entry.end):
        line = plan_lines[index]
        if index in fenced:
            continue
        for name in symbol_names(line):
            first_line.setdefault(name, index + 1)
    return [PlanSymbol(line, name) for name, line in first_line.items()]


def phase_work(plan_lines, plan):
    """The PhaseWork of each File entry block of an open, non-closing phase that names a symbol."""
    fenced = script_utils.fenced_line_indexes(plan_lines)
    work = []
    for entry, section, earlier in open_phases(plan):
        for file_entry in plan_file_entries.file_entries(plan_lines, section):
            symbols = entry_symbols(plan_lines, file_entry, fenced)
            if symbols:
                work.append(PhaseWork(entry["number"], file_entry, symbols, [*earlier, section]))
    return work


class TreeReader:
    """What the check reads from the base tree, each answer kept for the call."""

    def __init__(self, base):
        self.base = base
        self._oids = {item.path: item.oid for item in base.files() if item.mode in git_tree_files.REGULAR_MODES}
        self._blobs = {}
        self._naming = {}
        self._modules = {}

    def texts(self, paths):
        """{path: text} for the regular files among the paths."""
        wanted = [path for path in paths if path in self._oids]
        missing = sorted({self._oids[path] for path in wanted} - self._blobs.keys())
        self._blobs.update(git_tree_files.read_blobs(self.base.repo_dir, missing))
        return {path: self._blobs[self._oids[path]].decode("utf-8-sig", errors="replace") for path in wanted}

    def naming(self, symbol):
        if symbol not in self._naming:
            self._naming[symbol] = git_tree_files.files_naming(self.base.repo_dir, self.base.commit(), symbol)
        return self._naming[symbol]

    def modules(self, language_name):
        if language_name not in self._modules:
            self._modules[language_name] = import_statements.modules_of(self.base.paths(), language_name)
        return self._modules[language_name]


class ImporterCheck:
    def __init__(self, plan_path, reader):
        self.plan_path = plan_path
        self.reader = reader
        self.not_read = []

    def defining_files(self, file_entry, symbols):
        """{symbol: [paths of the entry's files that declare it]}."""
        tree_paths = plan_file_entries.entry_tree_paths(file_entry, self.reader.base.paths())
        readable = [path for path in tree_paths if import_statements.language_of_path(path)]
        defined = {}
        for path, text in self.reader.texts(readable).items():
            for symbol in symbols:
                if declares(text, pathlib.PurePosixPath(path).suffix, symbol):
                    defined.setdefault(symbol, []).append(path)
        return defined

    def importer_hit(self, text, path, symbol, defining):
        """(line, defining file) of the first statement of the file that imports the symbol from a defining file."""
        suffix = pathlib.PurePosixPath(path).suffix
        language_name = import_statements.language_of_path(path)
        if language_name == import_statements.RUST and declares(text, suffix, symbol):
            return None
        modules = self.reader.modules(language_name)
        for statement in import_statements.import_statements(text, suffix):
            if symbol not in statement.names:
                continue
            files = import_statements.imported_files(statement, path, modules)
            if len(files) == 1 and files[0] in defining:
                return statement.line, files[0]
        return None

    def importers_of(self, symbol, defining):
        """The Importers of the symbol in the base tree's other files of the defining files' languages."""
        languages = {import_statements.language_of_path(path) for path in defining}
        candidates = [path for path in self.reader.naming(symbol)
                      if path not in defining and import_statements.language_of_path(path) in languages]
        found = []
        for path, text in sorted(self.reader.texts(candidates).items()):
            try:
                hit = self.importer_hit(text, path, symbol, set(defining))
            except import_statements.ImportReadError as error:
                importer_name = path_summary.printable_name(path)
                self.not_read.append(not_read_line(self.plan_path, f"importer `{importer_name}`", error))
                continue
            if hit:
                found.append(Importer(path, *hit))
        return found


def symbol_rows(check, item, defined, listed, base, seen):
    """Yield (plan line, text) for each symbol of the item whose importers the phases through it do not list;
    `seen` holds the (phase, symbol, importer) of the rows given, so the first mention's line wins. A generator, so a
    failed read keeps the rows yielded before it."""
    for symbol in item.symbols:
        defining = defined.get(symbol.name)
        if not defining:
            continue
        for importer in check.importers_of(symbol.name, defining):
            key = (item.number, symbol.name, importer.path)
            if importer.path in listed or key in seen:
                continue
            seen.add(key)
            text = (f"Phase {item.number} changes `{symbol.name}` of `{importer.defining_file}`, and "
                    f"`{importer.path}:{importer.line}` imports it in the base tree ({base.short()}). Name "
                    f"`{importer.path}` in a File entry of Phase {item.number} or of an earlier phase.")
            yield symbol.line, text


def importer_rows(plan_lines, plan, plan_path, base):
    """The CheckRows of the symbols a phase changes whose importers no phase through it lists."""
    work = phase_work(plan_lines, plan)
    if not work:
        return CheckRows([], [])
    failures = []
    seen = set()
    check = None
    try:
        check = ImporterCheck(plan_path, TreeReader(base))
        for item in work:
            listing = plan_file_entries.listing_of(plan_lines, item.sections)
            listed = plan_file_entries.listed_tree_paths(listing, base.paths())
            names = [symbol.name for symbol in item.symbols]
            defined = check.defining_files(item.entry, names)
            for line, text in symbol_rows(check, item, defined, listed, base, seen):
                failures.append(located_row(plan_path, line, text))
    except GitTreeError as error:
        found_not_read = check.not_read if check else []
        return CheckRows(failures, [*found_not_read, *base_not_read(plan_path, error).not_read])
    return CheckRows(failures, check.not_read)
