"""The files a plan's Changes Required entries list, and how a listed path or scope names files of a tree.

Owner of the entry grammar: `**File**:` and `**Files**:` lines, a wrapped continuation line, the top-level bullets under
a `**Files**:` line that names no path, the scopes (every other backticked word with no blank) on those lines, and
the `(new)` marks. A bullet's first path is a path; its other paths, and those on its wrapped lines, are scopes, so
the new checks read them and `file_entry_paths` does not return them.
`plan_format` holds the shared regexes and the phase spans; it never imports this module."""
import fnmatch
import re
from typing import NamedTuple

import plan_format
import script_utils

FILE_ENTRY = re.compile(r"^\s*(?:[-*]\s+)?\*\*Files?\*\*:?")
MARKED_NEW = re.compile(
    plan_format.PATH_IN_BACKTICKS.pattern + r"[ \t]*\(new(?:[),;:]|\s+(?:file|module|script)\b)", re.IGNORECASE)
HOME_OR_ROOT = ("/", "~")
LINE_SUFFIX = re.compile(script_utils.line_suffix() + "$")


class FileEntry(NamedTuple):
    """One block of entry lines: its 0-based line range (end exclusive), its paths and its scopes, in file order."""
    start: int
    end: int
    paths: tuple
    scopes: tuple


class Listing(NamedTuple):
    paths: frozenset
    scopes: frozenset


def line_paths(line):
    return [match.group(1) for match in plan_format.PATH_IN_BACKTICKS.finditer(line)]


def line_scopes(line):
    """The backticked words with no blank that PATH_IN_BACKTICKS does not accept (a folder, a glob, an absolute or home
    path, an extensionless file), with a trailing `:12`, `:12-20` or `:12,20` line suffix cut. A word with no letter or
    digit (`*`, `**`, `?`, `**/*`) is prose, never a scope."""
    scopes = []
    for word in script_utils.backticked_spans(line):
        if any(character.isspace() for character in word):
            continue
        if not any(character.isalnum() for character in word):
            continue
        if plan_format.PATH_IN_BACKTICKS.fullmatch(f"`{word}`"):
            continue
        scopes.append(LINE_SUFFIX.sub("", word))
    return scopes


class _Block:
    def __init__(self, start):
        self.start = start
        self.paths = []
        self.scopes = []
        self.has_entry = False
        self.in_list = False
        self.wrapping = False
        self.bullet_wrapping = False

    def _add(self, paths, scopes):
        self.paths.extend(path for path in paths if path not in self.paths)
        self.scopes.extend(scope for scope in scopes if scope not in self.scopes)

    def reset_state(self):
        self.in_list = False
        self.wrapping = False
        self.bullet_wrapping = False

    def feed(self, line):
        paths = line_paths(line)
        scopes = line_scopes(line)
        if FILE_ENTRY.match(line):
            self.has_entry = True
            self._add(paths, scopes)
            self.in_list = not paths
            self.wrapping = bool(paths or scopes) and line.rstrip().endswith(",")
            self.bullet_wrapping = False
            return
        if self.wrapping and self.bullet_wrapping and line.strip().startswith("`"):
            self._add([], (*scopes, *paths))
            self.wrapping = line.rstrip().endswith(",")
            self.bullet_wrapping = self.wrapping
            return
        if self.wrapping and line.strip().startswith("`"):
            self._add(paths, scopes)
            self.in_list = self.in_list and not paths
            self.wrapping = line.rstrip().endswith(",")
            return
        self.wrapping = False
        self.bullet_wrapping = False
        self.in_list = self._feed_list(line, paths, scopes)

    def _feed_list(self, line, paths, scopes):
        if not self.in_list:
            return False
        if plan_format.TOP_LEVEL_BULLET.match(line):
            self._add(paths[:1], (*scopes, *paths[1:]))
            self.wrapping = bool(paths or scopes) and line.rstrip().endswith(",")
            self.bullet_wrapping = self.wrapping
            return True
        ends_list = line.strip() and not line[:1].isspace()
        return not ends_list

    def entry(self, end):
        return FileEntry(self.start, end, tuple(self.paths), tuple(self.scopes))


def file_entries(plan_lines, section):
    """The entry blocks of a section: the lines between two headings of any level that hold a File line outside a
    fence. [] for a None section."""
    if section is None:
        return []

    fenced = script_utils.fenced_line_indexes(plan_lines)
    entries = []
    block = _Block(section["start"])
    for index in range(section["start"], section["end"]):
        if index in fenced:
            block.reset_state()
            continue
        line = plan_lines[index]
        if script_utils.MARKDOWN_HEADING.match(line):
            if block.has_entry:
                entries.append(block.entry(index))
            block = _Block(index + 1)
            continue
        block.feed(line)
    if block.has_entry:
        entries.append(block.entry(section["end"]))
    return entries


def listing_of(plan_lines, sections):
    """Every path and scope the entries of the given sections list."""
    paths = set()
    scopes = set()
    for section in sections:
        for entry in file_entries(plan_lines, section):
            paths.update(entry.paths)
            scopes.update(entry.scopes)
    return Listing(frozenset(paths), frozenset(scopes))


def file_entry_paths(plan_lines, section):
    """The paths a section's Changes Required entries name: every backticked path on a File line or a wrapped line,
    and the first one of each top-level bullet in a list under a File line that names none (a bullet's other paths are
    scopes, so they are never returned here). A repo-root `name.ext`
    counts. Never a scope. An empty frozenset for a None section."""
    return listing_of(plan_lines, [section]).paths


def required_structure(plan_lines):
    """What the plan requires a refactor to keep: {"files": every path its phases' Changes Required entries name,
    sorted, "deviations": the non-blank lines of its `## Plan Deviations` section, in file order}."""
    spans, _ = plan_format.phase_spans(plan_lines)
    sections = [section for _, section in spans]
    files = listing_of(plan_lines, sections).paths
    deviation_indexes = script_utils.heading_section_indexes(plan_lines, plan_format.DEVIATIONS_HEADING)
    deviations = [plan_lines[index] for index in deviation_indexes if plan_lines[index].strip()]
    return {"files": sorted(files), "deviations": deviations}


def marked_new_paths(plan_lines, section):
    """(line index, path) for each backticked path in the section outside fences marked `(new` directly followed by
    `)`, `,`, `;`, `:` or the word file, module or script (any letter case), in file order. [] for a None section."""
    if section is None:
        return []

    fenced = script_utils.fenced_line_indexes(plan_lines)
    marked = []
    for index in range(section["start"], section["end"]):
        if index in fenced:
            continue
        marked.extend((index, match.group(1)) for match in MARKED_NEW.finditer(plan_lines[index]))
    return marked


def _anchored_names(word, names):
    """The names `word` equals; for an absolute or home word, the longest name it ends with at a `/`; for a relative
    word with a `/` that equals none, every name that ends with `/` plus the word. Returns (names, shortened)."""
    if word in names:
        return {word}, False
    if word.startswith(HOME_OR_ROOT):
        fits = [name for name in names if word.endswith("/" + name)]
        if not fits:
            return set(), False
        longest = max(fits, key=len)
        return {longest}, False
    if "/" in word:
        return {name for name in names if name.endswith("/" + word)}, True
    return set(), False


def _glob_patterns(scope):
    escaped = scope.replace("[", "[[]")
    first, *rest = escaped.split("**/")
    patterns = {first}
    for part in rest:
        patterns = {prefix + joiner + part for prefix in patterns for joiner in ("**/", "")}
    return patterns


def _word_tree_paths(word, tree_paths, folders, only_one_shortened):
    """The tree paths one listed word names. A path word: the equal one and nothing else; for an absolute or home word
    the longest tree path it ends with at a `/`; for a relative path with a `/` that equals none, every tree path that
    ends with `/` plus it. A folder (`dir/`): every path below the folders those steps find in `folders`. A glob: the
    literal path or every path the glob (as written and with each `**/` cut) matches, `*` crossing `/`; a glob folder
    (`pkg/*/`) matches as the glob with `*` appended. With
    `only_one_shortened`, a shortened word counts only when exactly one name fits."""
    word = word.removeprefix("./")
    is_folder = word.endswith("/")
    if "*" in word or "?" in word:
        if word in tree_paths:
            return {word}
        patterns = _glob_patterns(word + "*" if is_folder else word)
        return {path for path in tree_paths if any(fnmatch.fnmatchcase(path, pattern) for pattern in patterns)}

    if is_folder:
        names, shortened = _anchored_names(word[:-1], folders)
    else:
        names, shortened = _anchored_names(word, tree_paths)
    if only_one_shortened and shortened and len(names) != 1:
        return set()
    if not is_folder:
        return names
    return {path for path in tree_paths if any(path.startswith(folder + "/") for folder in names)}


def _words_tree_paths(paths, scopes, tree_paths, only_one_shortened):
    folders = script_utils.folders_of(tree_paths)
    found = set()
    for word in (*paths, *scopes):
        found |= _word_tree_paths(word, tree_paths, folders, only_one_shortened)
    return found


def listed_tree_paths(listing, tree_paths):
    """The tree paths a Listing's paths and scopes name, as a frozenset. A shortened word names every tree path that
    fits."""
    return frozenset(_words_tree_paths(listing.paths, listing.scopes, tree_paths, only_one_shortened=False))


def entry_tree_paths(entry, tree_paths):
    """The tree paths a FileEntry's paths and scopes name, sorted. A shortened word, a folder included, counts only
    when exactly one tree path or folder fits."""
    return sorted(_words_tree_paths(entry.paths, entry.scopes, tree_paths, only_one_shortened=True))
