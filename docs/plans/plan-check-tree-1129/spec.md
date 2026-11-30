# Plan check reads the tree: ban greps, marked-new paths, broken importers

> Ticket: ./00-ticket.md
> Research: ./02-research.md (goal-blind, produced before design began)
> Decisions: ./03-decisions.md (the design-resolution ledger)
> Date: 2026-11-29

<!-- Source precedence: on anything concrete, THIS file wins over the ledger (which records why, not what). -->

## Summary

`plan_check.py check` reads the plan's base tree and fails on three things: a `! rg` ban that hits a file no phase lists, a path marked new that the tree already holds, and an importer left outside the phase's file list. Input it cannot read gives one printed line and changes no exit code.

## Phase Status

<!-- /code updates per phase. Source of truth for "which phase is next". Do not delete. -->

- [x] Phase 0: Contracts — frozen at plan approval — atomic: one entry reader, with every caller repointed, and the base tree (risk: high)
- [x] Phase 1: Walking skeleton — a ban grep that hits an unlisted file fails the plan (risk: low)
- [x] Phase 2: A path marked new that exists fails the plan (risk: low)
- [x] Phase 3: An importer outside the file list fails the plan — atomic: the moved tables and the import reader have no caller without the check (risk: low)
- [x] Phase 4: Close pass — /close-branch parallel review, one fix, fix-diff gate, recap (risk: high)

## Decisions

1. Base tree — the parent of the commit that first added the plan file; `HEAD` when the plan is not committed. The check names the commit in its message. When the commit or its tree cannot be read, it prints one line that says so and does not fail.
2. Items check 1 runs — only an item written as a literal `! rg ...`, in open phases that are not closing phases.
3. How `rg` runs — by argument list, no shell, empty standard input, with a timeout, in a temporary copy of the base tree. Output is the file names only. Never run: `--pre`, `--pre-glob`, `--hostname-bin`, `-z`/`--search-zip`, any shell operator, any expansion, a path outside the tree. `--no-config` is passed.
4. Hits that fail check 1 — a hit in a file that no phase's `**File**:`/`**Files**:` entries name. A file any phase names is left alone.
5. Path check — a backticked path with `(new` directly after it, then `)`, `,`, `;`, `:` or the word file, module or script, that exists in the base tree fails. The absent-path half of the Done when and its test on row 10 are cut.
6. Importer check — symbols come from a Changes Required entry's text: backticked identifiers right after a delete, remove, drop, rename, re-sign or change-signature verb, with only articles and nouns (helper, type, function, ...) between; and `` `name(args)` `` followed by becomes, gains, loses or now takes. A list followed by `where`, `if`, `import` or `from` is left out. Also left out: a symbol in a negated clause (negation words, the clause ends at `.`, `;` or `:`, abbreviations such as `e.g.` do not end it; decision 23; both forms). The rest differs by form. List form: a symbol followed by a possessive, or by a use noun (call site, caller, import, test, ...), or by a parameter, argument, prop, field or row noun. Re-sign form: a symbol followed by a use noun, with or without a possessive between; a use noun before it; a verb followed by no, nothing, none or neither. A possessive alone and a parameter noun after the symbol leave a re-sign symbol in. The symbol must be defined in one of that entry's files in the base tree. An importer is an import statement in another base file that names the symbol and resolves to the defining file's module path (decision 15): Python, TypeScript/JavaScript (import and export-from) and Rust `use`. `docs/` is left out. Only open phases.
7. Files an earlier phase lists — an importer in a file that phase or an earlier phase lists does not fail; a later phase that lists it does not excuse it.
8. Input a check cannot read — one printed line that starts with the plan's path and says what was not read and why; exit code unchanged.
9. Entry reader — `FILE_ENTRY`, `file_entry_paths`, `_collect_entry_paths` and `required_structure` move from `plan_format` to a new `lib/plan_file_entries.py` with one per-entry reader (phase, lines, paths, marks, text); `file_entry_paths` derives from it and its callers are repointed. A wrapped `**Files**:` line counts to the end of the entry's list. In the new checks only, an entry that is a folder (`dir/`) or a glob lists the files below it.
10. Base tree reads — `lib/git_tree_files.py`: list with `ls-tree -z`, read with `cat-file --batch`. The copy holds regular files only (no symlink, no submodule, no unsafe name). Built only when an open phase has an item to run. Checks 2 and 3 read git objects and make no copy.
11. `rg` options — the word walk and option table move from `gates/rg_path_gate.py` to `lib/rg_arguments.py`, used by both. Check 1 runs an item only when each option is on an allowlist; any other option, a dangling value or an absolute path prints not run.
12. Ignore files and config — an empty `.git` folder in the root of the copy, no `--no-require-git`, and `--no-config`.
13. Names and imports — `declared_names` and its tables move from `code/stale_prose.py` to `lib/declared_names.py`; import statements get `lib/import_statements.py`. A file is read only when `git grep -lzwF <symbol> <commit>` lists it.
14. Damage-path answers — an `rg` error or timeout prints not run and passes; no size cap on the copy; grammar failures skip the new checks; any phase's listing excuses a ban hit; a path marked new that an earlier phase names is not flagged.
15. Plan review round 1 — importers match by resolved module path, an ambiguous tail is not flagged; a relative listed path never names a shorter tree path; a word `PATH_IN_BACKTICKS` accepts is a path, also with brackets; every new module is on the gated lint list; sweeps run from each plan's own repo.
16. Plan review round 2 — an absolute or `~` word on a File line is a scope, read by the new checks only; a one-segment folder names the root folder only; a `@name/...` import gives no statement; a not-read line keeps the reason's first line.

Details this spec settles past the ledger:

- Decision 4, "name": a File entry names a tree path when equal, when absolute or `~`, or when shortened; the rules are in Phase 0 §1. A tree path that is only the tail of a relative listed path is not named.
- Decision 6, "module stem": replaced by the resolved module path of Phase 3 §2. A same-stem module in another folder is no importer.
- Decision 6, "followed by" in the re-sign form: at most 40 characters between, no backtick and no `.`; `takes a new` is not a form.
- Decision 3: a quoted `\|`, `\(` or `\;` raises in `shell_command`, so that ban prints not run. No second parser.

## Approaches Considered and Not Taken

Three, from the ledger and the architect:

- Run every worded search ban of a plan: 149 of 153 items are worded, and most hits were false.
- Run the checks on the work tree: landed phases make new files exist and deleted symbols vanish.
- Use `git worktree add` for the base tree: writes repo metadata and runs filters.

## Constraints

- Python 3.10, standard library, existing `lib/` modules. Complexity at most 10. Each test file reads its script path from one env var that defaults to the tree's script.
- A check that fails a sound plan is worse than a miss.
- `plan_format.py` gains nothing and never imports `plan_file_entries`.
- No plan-reviewer edit, no CLAUDE.md edit, no ticket or criterion id in code.
- `docs/` stays in the tree that checks 1 and 2 read. Check 3 leaves it out.
- A diff over twice a phase's estimate stops before review.

## External Contracts

| Contract | Tag |
|---|---|
| ripgrep 15.2.0: no path and stdin closed searches the cwd; exit 0 hit, 1 none, 2 error (hits still printed) | exercised |
| `--files-with-matches` alone prints names; it overrides `-c`, `-o` and `-l` placed before it; `--files` and `--json` override it, and it inverts `--files-without-match` | exercised |
| `--null` ends each name with NUL; `--files-with-matches` works with `-U`, `-P` and `-o` | exercised |
| An empty `.git` in the copy's root applies the root `.gitignore` and not the parent's | exercised |
| `--no-config` ignores `RIPGREP_CONFIG_PATH` | declared-only |
| git 2.56.1: `log --diff-filter=A --format=%H -- <path>`, last line is the oldest add; in a depth-1 clone it prints the tip | exercised |
| `rev-parse --verify --quiet <sha>^` exits 1 for a root commit and at a shallow boundary | exercised |
| `ls-tree -r -z --full-tree`: `<mode> <type> <oid>\t<path>\0` | exercised |
| `cat-file --batch`: `<oid> blob <size>\n<bytes>\n` | exercised |
| `grep -lzwF -I -e <word> <commit> -- . ':(exclude)docs/'` run at the root prints `<commit>:<path>\0`; exit 1 for none | exercised |
| `GIT_NO_LAZY_FETCH=1` stops a partial clone from fetching | declared-only |

A `declared-only` row breaks this way: without `--no-config`, a config file adds options (a test pins it in Phase 1); without `GIT_NO_LAZY_FETCH`, a partial clone fetches over the network (the 60 s timeout ends it).

## Approach

Each check is a pure read that returns `CheckRows`. Phase 1 §3 sets the print order. One lazy base object serves all three. The public boundary is the output and exit code of `plan_check.py check [--final] <plan>`; no argument changes.

| Form | Text | Exit effect |
|---|---|---|
| Ban hit | ``<plan>:<line>: `<command>` matches `<f1>`, `<f2>` in the base tree (<sha12>), and no phase's File entries name them. List each file in the phase that removes the match, or narrow the command.`` (first 5 files, then `and N more`) | fails |
| Marked new | ``<plan>:<line>: `<path>` is marked (new) and exists in the base tree (<sha12>). Remove the mark, or name the new file.`` | fails |
| Importer | ``<plan>:<line>: Phase <id> changes `<symbol>` of `<defining file>`, and `<importer>:<n>` imports it in the base tree (<sha12>). Name `<importer>` in a File entry of Phase <id> or of an earlier phase.`` | fails |
| Item not run | ``<plan>:<line>: ban not run on the base tree: `<command>`: <reason>`` | none |
| Tree or file not read | `<plan>: base tree not read: <what>: <reason>` | none |

## Dependencies

No package to install.

Reuse:

| Need | Existing owner |
|---|---|
| Phases, sections, path regex, Automated items | `claude/.claude/scripts/lib/plan_format.py` `parse_plan_with_closing_phases`, `PATH_IN_BACKTICKS`, `TOP_LEVEL_BULLET`, `automated_verification_rows` |
| Backticked spans, fences, git text, subprocess | `claude/.claude/scripts/lib/script_utils.py` `backticked_spans`, `fenced_line_indexes`, `git_output`, `run_or_raise` (`as_bytes`) |
| Shell parse, comment cut and expansion tests | `claude/.claude/scripts/lib/shell_command.py` `split_command_steps`, `parse_simple_commands`, `parse_raw_simple_commands`; `shell_statements.shell_code`; `shell_command_words.joined_raw_words`; `shell_expansion` `has_substitution_or_tilde`, `unquoted_expanding_word` |
| Declarations in a line | `declared_names`, moved out of `claude/.claude/scripts/code/stale_prose.py` |
| Option table and word walk | `claude/.claude/scripts/gates/rg_path_gate.py`, moved |
| Test paths and plan check harness | `tests/scripts/toolkit_paths.py`, `PlanCheckVerdictTest` in `tests/scripts/test_plan_check.py` |

Not reusable: `full_check.existed_at_base` (suffix match), `coder_packet` (runs on import), `code_text.imported_names` (reads one line).

New units:

- `lib/plan_file_entries.py`: `plan_format.py` is over 1000 lines, and the grammar needs one owner.
- `lib/git_tree_files.py`: no module lists or reads a commit's files as objects.
- `lib/rg_arguments.py`: the gate and check 1 share one option table.
- `lib/declared_names.py`: a plan check must not import a review script.
- `lib/import_statements.py`: no module lists the names an import statement brings in.
- `code/plan_base.py`: no module finds a plan's base commit.
- `code/plan_ban_check.py`, `code/plan_named_path_check.py`, `code/plan_importer_check.py`: one module per check.

Deviations from existing patterns:

- `git_tree_files` uses `run_or_raise`, not `git_output`: blob bytes and NUL output must not be stripped or decoded.

## Implementation Plan

### Current State Analysis

- `claude/.claude/scripts/code/plan_check.py` `check_plan` reads the plan text, never the tree.
- `claude/.claude/scripts/lib/plan_format.py` (1851 lines) holds the entry grammar. It reads no second line of a wrapped **Files** entry, no folder and no glob.
- `PlanCheckVerdictTest` asserts empty output in a repo with no commit, so the base is resolved only when an open phase has something to check.

### Desired End State

- `plan_check.py check` exits 1 with rows of the form `<plan path>:<line>: ...` for the three cases, and prints not-read lines that start with the plan's path.
- The output for a plan with none of the three is unchanged.

### What We're NOT Doing

- The absent-path half of the second item (cut in 03-decisions.md, decision 5).
- Worded bans, plan-reviewer edits and CLAUDE.md edits.
- Importers in Go, Java, Kotlin, Ruby, Vue and Svelte files.
- A File-line word that is neither a path, a folder nor a `*`/`?` glob (`src/{a,b}.ts`, `src/a.ts#L3`): it names no file (decision 29).
- A list bullet's paths after its first, and its wrapped lines: only a bullet's first path is read, so a sound plan can fail, and an importer of a symbol that only an unread file declares is not reported. How many real plans do so was not measured (decision 34).

### Acceptance Criteria

- **Criteria file**: `acceptance-criteria.md` beside the plan

## Phase 0: Contracts

Estimate: source 310 lines (60 moved), tests 360.

### Overview

The entry reader moves and reads wrapped lines, and the base tree can be resolved, listed and read. `plan_check` output does not change.

### Changes Required:

#### 1. Entry reader

**Files**: `claude/.claude/scripts/lib/plan_file_entries.py` (new), `claude/.claude/scripts/lib/plan_format.py`
**Changes**: move `FILE_ENTRY`, `file_entry_paths`, `_collect_entry_paths` and `required_structure` out of `plan_format` into the new module. It imports `PATH_IN_BACKTICKS`, `TOP_LEVEL_BULLET`, `phase_spans` and `DEVIATIONS_HEADING` from `plan_format`. No re-export stays behind.

```python
class FileEntry(NamedTuple):
    start: int      # 0-based first line of the block
    end: int        # exclusive
    paths: tuple    # paths, as file_entry_paths reads them
    scopes: tuple   # every other backticked word on the same lines with no blank, line suffix cut, and a letter or digit left

class Listing(NamedTuple):
    paths: frozenset
    scopes: frozenset

def file_entries(plan_lines, section): ...       # list of FileEntry
def file_entry_paths(plan_lines, section): ...   # set: the union of the entries' paths; set() for None
def required_structure(plan_lines): ...          # unchanged contract
def listing_of(plan_lines, sections): ...            # Listing over several sections
def listed_tree_paths(listing, tree_paths): ...      # frozenset of the tree paths the listing names
def entry_tree_paths(entry, tree_paths): ...         # sorted; as listed_tree_paths, less ambiguous shortened paths
def marked_new_paths(plan_lines, section): ...       # (line index, path) pairs in file order
```

- Block: the lines between two headings of any level that hold at least one `FILE_ENTRY` line outside a fence. Path and list-state rules stay as they are.
- Wrapped line: after a File line that named a path, a scope or a lone `*`, a next line is part of it when the line before ended with `,` and this one, stripped, starts with a backtick. It repeats. Every path on it counts.
- Scope: a backticked word with no blank that `PATH_IN_BACKTICKS` does not accept (a folder, a glob, an absolute or `~` path, an extensionless file such as `zsh/.zshrc`), with a `:12` or `:12-20` suffix cut, and at least one letter or digit left. A File line that holds only a word with none (`*`) still wraps. A word with no trailing `/` and no `*` or `?` is matched as a path by the steps below. Read only on File, wrapped and list lines. A word `PATH_IN_BACKTICKS` accepts (`app/[id]/page.tsx`) is a path and never a scope. `file_entry_paths` never returns a scope.
- `listed_tree_paths` replaces a per-path test, because "shortened" depends on the tree. A listed path, leading `./` cut, names:
  1. the equal tree path, and then nothing else;
  2. when it starts with `/` or `~`: the longest tree path it ends with at a `/`, and nothing else;
  3. when it is relative, holds `/` and equals no tree path (shortened): every tree path that ends with `/` plus it.
  A relative listed path never names a tree path that is its own tail. A bare `name.ext` names the repo-root file only.
- A folder scope names the files below it, by the same three steps on the folder with its trailing `/` cut, so a one-segment `components/` names the root folder only. A glob scope is the literal path when the tree holds it, else it is matched by `fnmatch.fnmatchcase` with each `[` escaped, as written and with each `**/` cut; `*` crosses `/`. A glob that ends in `/` (`packages/*/`) matches as the glob with `*` appended.
- `entry_tree_paths` uses the same steps, and in step 3 takes the path only when exactly one tree path fits.
- `marked_new_paths`: outside fences, `PATH_IN_BACKTICKS` then, case-insensitive, `[ \t]*\(new(?:[),;:]|\s+(?:file|module|script)\b)`.

#### 2. Callers

**Files**: `claude/.claude/scripts/lib/expected_red.py`, `claude/.claude/scripts/tools/plan_review_shards.py`, `claude/.claude/skills/refactor/scripts/refactor_flow.py`
**Changes**: call `plan_file_entries.file_entry_paths` and `plan_file_entries.required_structure`; add the import. Update the docstring that names `plan_format.file_entry_paths`.

#### 3. Git objects

**File**: `claude/.claude/scripts/lib/git_tree_files.py` (new)
**Changes**:

```python
class GitTreeError(Exception): ...
class TreeFile(NamedTuple):
    mode: str
    oid: str
    path: str

def list_files(root, commit): ...            # every ls-tree entry, blobs, symlinks and submodules
def read_blobs(root, oids): ...              # {oid: bytes}; a `missing` answer or a bad frame raises
def write_copy(root, files, folder): ...     # regular files under folder
def files_naming(root, commit, word): ...    # paths from `git grep`, docs/ left out
```

Every call uses `run_or_raise` with `GitTreeError`, `as_bytes=True`, a 60 s timeout and an env of `os.environ` plus `GIT_NO_LAZY_FETCH=1`. Paths use `os.fsdecode`. `files_naming` accepts exit 1 as none. `write_copy` writes modes 100644 and 100755 only, and skips a path with an empty, `.`, `..` or case-folded `.git` part, or an absolute one. It makes an empty `.git` folder in the root. `OSError` becomes `GitTreeError`. Empty `oids` runs no git.

#### 4. Base commit

**File**: `claude/.claude/scripts/code/plan_base.py` (new)
**Changes**:

```python
class CheckRows(NamedTuple):
    failures: list
    not_read: list

class PlanBase:
    repo_dir: pathlib.Path   # attribute, realpath
    def __init__(self, repo_dir, plan_path): ...
    def commit(self): ...    # full commit id; raises GitTreeError
    def short(self): ...     # first 12 characters of commit()
    def files(self): ...     # list of TreeFile: list_files(repo_dir, commit())
    def paths(self): ...     # frozenset of the TreeFile paths

def not_read_line(plan_path, what, reason): ...   # first line of the reason only
def base_not_read(plan_path, error): ...     # CheckRows([], [one line])
```

Each result and the `GitTreeError` are kept, so git is asked once. `commit()` runs these steps in order, each through `run_or_raise(..., GitTreeError, cwd=repo_dir, check=True, timeout=60)`, so a missing git, a timeout or any other exit raises with its own text:

1. `git rev-parse --verify --quiet HEAD^{commit}`, exits 0 and 1 accepted. Exit 1 raises `the repo has no commit`. Exit 0 is the full HEAD id.
2. The plan's realpath is not below `repo_dir`: return the HEAD id.
3. `git log --no-follow --root --diff-filter=A --format=%H -- :(literal)<relative path>`. Empty output: return the HEAD id. Else the last line is the adding commit.
4. `git rev-parse --verify --quiet <add>^^{commit}`, exits 0 and 1 accepted. Exit 1 raises `<sha12> has no readable parent (first commit or shallow clone)`. Exit 0 is the result.

#### 5. Tests and gates

**Files**: `tests/scripts/test_plan_file_entries.py` (new), `tests/scripts/test_git_tree_files.py` (new), `tests/scripts/test_plan_base.py` (new), `tests/scripts/test_plan_format.py`, `tests/scripts/toolkit_paths.py`, `tests/lint.sh`
**Changes**: env vars `PLAN_FILE_ENTRIES_SCRIPT`, `GIT_TREE_FILES_SCRIPT`, `PLAN_BASE_SCRIPT`. One test moves out of `test_plan_format.py`: `test_a_file_entry_on_a_dollar_path_names_that_path`. The `PATH_IN_BACKTICKS` test beside it stays. Cases:
- Entries: the wrapped shapes of `docs/plans/tests-gate-state/plan.md:21` and `docs/plans/toolkit-batch-3/plan.md:49`, copied in; a comma line followed by prose is not read; a folder, a glob, an absolute and a `~` path are in `scopes` only, and each names its tree path through `file_entries` and `listed_tree_paths`; `app/[id]/page.tsx` is in `paths` only; two entries in one section keep their own blocks; a fence ends a list; File text in Success Criteria stays out of an earlier block.
- `required_structure`: files sorted and the deviation lines in order.
- `listed_tree_paths`, named: equal, `./`, absolute, `~`, shortened, ambiguous shortened (all matches), bare root file, folder, shortened folder, glob, `**/` glob, bracket path, glob under a bracket folder.
- `listed_tree_paths`, not named: listed `docs/README.md` and tree `README.md`; listed `packages/a/src/x.ts` and tree `src/x.ts`; listed `src/index.ts` that exists, and tree `packages/a/src/index.ts`; listed `~/repo/docs/README.md` and tree `README.md` when `docs/README.md` is in the tree; bare `index.ts` and tree `src/index.ts`; listed `xa.ts` or `lib/xa.ts` and tree `lib/a.ts`; folder `src/` and tree `srcs/a.ts`.
- `entry_tree_paths`: an ambiguous shortened path gives none.
- Marks: each accepted form, and each looser form unread (dash then new, `(create`, `(new` then a backticked symbol, `(new copy`).
- Git: real temp repo with a symlink, a submodule entry, a non-ASCII name and an executable; a missing object raises; a copy into a folder path that is a file raises; the copy holds no link and has `.git`.
- Base: committed plan gives the parent; a later edit of the plan gives the same commit; uncommitted gives the HEAD id; a plan outside the repo gives the HEAD id; each result is a full id; root commit, depth-1 clone (`file://`), no commit, and no git on PATH each raise with their own reason.

Add `lib/plan_file_entries.py`, `lib/git_tree_files.py` and `code/plan_base.py` to `codeFlowFiles`. Add `plan_file_entries.py` to `CODER_GATE_LIB_MODULES` in `tests/scripts/toolkit_paths.py`: `expected_red` imports it.

#### 6. Change note

**Files**: `docs/changes/notes/2026-11-29-a-wrapped-files-entry-in-a-plan-lists-every-path.md` (new), `docs/changes/`
**Changes**: one `fix` note made with `build_changes.py new`, plus the generated pages.

### Success Criteria

#### Automated Verification:

- [ ] **Test-verified**: the new modules — `python3 tests/parallel_tests.py test_plan_file_entries.py test_git_tree_files.py test_plan_base.py`
- [ ] **Test-verified**: the repointed callers — `python3 tests/parallel_tests.py test_plan_format.py test_expected_red.py test_plan_review_shards.py test_refactor_flow.py test_plan_check.py test_lint_script.py`
- [ ] **Lint-verified**: lint and complexity — `bash tests/lint.sh claude/.claude/scripts/lib/plan_file_entries.py claude/.claude/scripts/lib/plan_format.py claude/.claude/scripts/lib/git_tree_files.py claude/.claude/scripts/code/plan_base.py claude/.claude/scripts/lib/expected_red.py claude/.claude/scripts/tools/plan_review_shards.py claude/.claude/skills/refactor/scripts/refactor_flow.py tests/scripts/test_plan_file_entries.py tests/scripts/test_git_tree_files.py tests/scripts/test_plan_base.py tests/scripts/test_plan_format.py`
- [ ] **Agent-run**: a corpus diff of old and new `file_entry_paths` over every plan under `~/dev/*/docs/plans/` and this repo's `docs/plans/`; every added path comes from a wrapped line and no path is lost; report parsed N of M.

#### Manual Verification:

- [ ] N/A: no output changes; the tests use real git repos.

---

## Phase 1: Walking skeleton

Estimate: source 250 lines (55 moved), tests 350.

### Overview

A literal `! rg` Automated item in an open, non-closing phase runs on a copy of the base tree.

### Changes Required:

#### 1. Option table

**Files**: `claude/.claude/scripts/lib/rg_arguments.py` (new), `claude/.claude/scripts/gates/rg_path_gate.py`
**Changes**: move `VALUE_SHORT_OPTIONS`, `VALUE_LONG_OPTIONS`, `PATTERN_SHORT_OPTIONS`, `PATTERN_LONG_OPTIONS`, `NO_SEARCH_OPTIONS`, `is_rg` and `positional_count_and_flags` into the new module. The gate imports them and behaves the same. Add the walk both use:

```python
class RgWords(NamedTuple):
    options: list        # (name, value or None) in order; a cluster is split into single letters
    option_words: list   # option words as written, without values given as a separate word
    positionals: list
    dangling: bool       # the last option lacks its value

def read_rg_words(arguments): ...
```

`read_rg_words` cuts one leading `=` from an attached short value (`-g=!docs` gives `-g`, `!docs`), as `rg` does. `positional_count_and_flags(arguments)` keeps its return and derives from `read_rg_words`; it compares `NO_SEARCH_OPTIONS` with the part of each `option_words` item before `=`, so the gate's answers do not change. The allowlist stays in the check.

#### 2. Ban check

**File**: `claude/.claude/scripts/code/plan_ban_check.py` (new)
**Changes**: `ban_rows(plan_lines, plan, plan_path, base) -> CheckRows`.

- Items: `automated_verification_rows` over the sections of open, non-closing phases, with line numbers offset to the plan. An item marked N/A or none is skipped; a tag (Agent-run, CI-verified, human-only) does not skip one. The first `script_utils.backticked_spans` span that matches `^!\s+rg\s`. No item means no base access.
- The command is `shell_statements.shell_code(<span without the "!">)`, stripped: comments are cut before any parse.
- Not run, with these reasons:
  - `a shell operator, redirection, expansion or backslash-escaped operator character`: not one step, not one simple command, any redirection, `parse_*` ValueError, unpaired raw words, or an expanding raw word. A quoted `\|` or `\(` also raises in the shell parser and lands here.
  - ``option `<name>` is not on the allowlist`` or `an option lacks its value`.
  - `no pattern`.
  - ``path `<p>` is absolute, leaves the tree or names a symlink``: a `..` part, `~`, or a path that is, or passes through, a mode-120000 entry.
- Allowlist: `-q --quiet -n --line-number -N --no-line-number -i --ignore-case -s --case-sensitive -S --smart-case -w --word-regexp -x --line-regexp -F --fixed-strings -U --multiline --multiline-dotall -P --pcre2 -l --files-with-matches -c --count -o --only-matching -H --with-filename -I --no-filename --no-heading --hidden -. -e --regexp -g --glob --iglob -t --type -T --type-not`. A no-value option given `=value` is not on it.
- Paths: positionals after the pattern (all of them with `-e`). A path that is no file and no folder of the base tree is left out. All left out means no hit. None given means `.`.
- Run through `script_utils.run_or_raise` with empty stdin bytes. An empty path word is not run; a NUL in the command is not run. Argument list: `rg`, `--no-config`, the `options` pairs with `-q`/`--quiet` cut (a long value as `--name=value`, a short one as two words), `--files-with-matches --null --color never`, `-e <pattern>` for a positional pattern, `--`, the paths. No shell, cwd the copy, 10 s timeout.
- Exit 1 no hits; 0 hits; any other exit is not run, with the first stderr line. `OSError` from `rg` and a timeout are not run. `GitTreeError` and any `OSError` while the copy is made or removed give `base_not_read`; the rows already found are kept.
- Fails on each hit (leading `./` cut) that is not in `listed_tree_paths(listing_of(all sections), base.paths())`, open or done phases alike.
- One `tempfile.TemporaryDirectory` per check call, made after the first item is found runnable.

#### 3. Wiring

**File**: `claude/.claude/scripts/code/plan_check.py`
**Changes**: `tree_check_failed(plan_lines, plan, plan_path, repo_dir) -> bool` builds one `PlanBase` and calls each check in `TREE_CHECKS`. It prints the failures of all checks, then the not-read lines, with repeats removed (`dict.fromkeys`). `check_plan` calls it last, after the AC rows and the `--final` criteria message, and its result joins the returned bool. A plan with `plan["failures"]` skips it. Extend the module docstring.

#### 4. Tests and gates

**Files**: `tests/scripts/test_rg_arguments.py` (new), `tests/scripts/test_plan_ban_check.py` (new), `tests/scripts/test_rg_path_gate.py`, `tests/scripts/test_plan_check.py`, `tests/lint.sh`
**Changes**: env vars `RG_ARGUMENTS_SCRIPT`, `PLAN_BAN_CHECK_SCRIPT`. Real git repos, real `rg`, through `plan_check.py` for verdicts. Cases:
- A ban on a re-exported name whose export line survives in an unlisted file exits 1 and names the file; the same plan with the file listed by another phase exits 0; listed by a done phase, a folder, a glob or a wrapped line exits 0.
- A hit in `README.md` with only `docs/README.md` listed exits 1. A hit in `app/[id]/page.tsx`, listed, exits 0.
- A worded search ban with the same hit prints nothing.
- Each not-run form above, including `--pre`, `--pre-glob`, `--hostname-bin`, `-z`, `-f`, `--files`, `--json`, a pipe, `$(...)`, `$HOME`, an absolute path, `..`, a symlink; a marker file proves no program ran. Exit 0.
- An `rg` that cannot start, and a bad regex: one line, exit 0. With `rg` missing from PATH the older Automated Verification row fails an untagged item (measured exit 1); the new check adds only its one line.
- Base not readable, each one line and exit 0: no HEAD; a plan added in the root commit; a depth-1 clone; a copy that fails because a base blob's object file is deleted.
- `-qn`, `-c`, `-e a -e b`, `--`, no path, and a trailing `# note` all find the hit. `-g=!docs` and `-g '!docs'` leave the same hit out, and `-g='*.py'` keeps a hit. A path the plan creates gives no row.
- Root `.gitignore` applies; a `.gitignore` above the temp folder does not; a config file naming `--pre` is not read.
- After a run no temporary copy is left and `git status` of the repo is clean.
- Done and closing phases are skipped. A repo with no item runs no git and prints nothing.
- `test_rg_arguments.py`: clusters, attached short values with and without `=`, `--name=value`, `--`, a dangling value.
- `test_plan_check.py`: one wiring test that a ban failure and its rows reach stdout, after the present rows.

Add `lib/rg_arguments.py` and `code/plan_ban_check.py` to `codeFlowFiles`.

#### 5. Change note

**Files**: `docs/changes/notes/2026-11-29-plan-check-fails-a-ban-grep-that-hits-a-file-no.md` (new), `docs/changes/`
**Changes**: one note, plus the generated pages.

#### 6. Shared helpers

**Files**: `claude/.claude/scripts/lib/path_summary.py`, `claude/.claude/scripts/lib/plan_file_entries.py`, `claude/.claude/scripts/lib/script_utils.py`, `claude/.claude/scripts/lib/shell_command_words.py`, `claude/.claude/scripts/lib/shell_quoting.py`, `claude/.claude/scripts/lib/git_raw_diff.py`, `claude/.claude/scripts/lib/reviewed_tree.py`, `claude/.claude/scripts/code/plan_base.py`, `tests/scripts/test_path_summary.py`, `tests/scripts/test_plan_file_entries.py`, `tests/scripts/test_script_utils.py`, `tests/scripts/test_shell_command_words.py`, `tests/scripts/test_shell_quoting.py`
**Changes**: facts the ban check shares with other code live with their owner, each with a direct test: `limited_entries`, `named_files_text` and `printable_name` (`path_summary`), `escapes_expansion_in_double_quotes` (`shell_quoting`), `parent_folders` and `folders_of` (`script_utils`), `first_line` (`script_utils`, used by `plan_base`), `plain_simple_command` (`shell_command_words`, used by `rg_path_gate`), `SYMLINK_MODE` (`git_raw_diff`, used by `reviewed_tree`). No caller's answer changes.

### Success Criteria

#### Automated Verification:

- [ ] **Test-verified**: the ban check and the gate — `python3 tests/parallel_tests.py test_plan_ban_check.py test_rg_arguments.py test_rg_path_gate.py test_hook_input.py test_hook_if_filters.py test_lint_script.py`
- [ ] **Test-verified**: the shared helpers and their callers — `python3 tests/parallel_tests.py test_path_summary.py test_plan_file_entries.py test_script_utils.py test_shell_command_words.py test_shell_quoting.py test_plan_base.py test_reviewed_tree.py`
- [ ] **Test-verified**: every caller of check — `python3 tests/parallel_tests.py test_plan_check.py test_spec_ac_check.py test_plan_finalization_checks.py test_verify_prep_shared_rules.py`
- [ ] **Lint-verified**: lint and complexity — `bash tests/lint.sh claude/.claude/scripts/lib/rg_arguments.py claude/.claude/scripts/gates/rg_path_gate.py claude/.claude/scripts/code/plan_ban_check.py claude/.claude/scripts/code/plan_check.py tests/scripts/test_rg_arguments.py tests/scripts/test_plan_ban_check.py tests/scripts/test_rg_path_gate.py tests/scripts/test_plan_check.py`
- [ ] **Agent-run**: the check over every real plan, each run from the plan's own repo; pass only with zero false failure rows; report parsed N of M, each failure row with its ruling, each not-run line by reason.

#### Manual Verification:

- [ ] N/A: the tests run the command against real repos.

---

## Phase 2: A path marked new that exists

Estimate: source 45 lines, tests 120.

### Overview

`marked_new_paths` of each open, non-closing phase is compared with the base tree.

### Changes Required:

#### 1. Check and wiring

**Files**: `claude/.claude/scripts/code/plan_named_path_check.py` (new), `claude/.claude/scripts/code/plan_check.py`, `claude/.claude/scripts/code/plan_base.py`, `claude/.claude/scripts/code/plan_ban_check.py`
**Changes**: `named_path_rows(plan_lines, plan, plan_path, base) -> CheckRows`. For each open, non-closing phase, a marked path, leading `./` cut, that equals a path in `base.paths()` is a failure, unless it is in the `listed_tree_paths` of the phases earlier in Phase Status order, open or done: an uncommitted plan is compared with HEAD, which holds what earlier phases landed. Exact match only. No mark means no base access. `GitTreeError` gives `base_not_read`. Add it to `TREE_CHECKS`.

#### 2. Tests and gates

**Files**: `tests/scripts/test_plan_named_path_check.py` (new), `tests/scripts/test_plan_check.py`, `tests/lint.sh`
**Changes**: env var `PLAN_NAMED_PATH_CHECK_SCRIPT`. Through `plan_check.py`: an existing component marked new exits 1 with its row; absent exits 0; each looser mark on an existing file exits 0; a symbol mark in an existing file exits 0; same basename elsewhere exits 0; a mark in a fence, a done phase or outside a phase exits 0; the file lands after the plan's commit and the plan still exits 0; a plan not committed is compared with HEAD; a mark on a path an earlier phase names exits 0; root-commit plan prints one line and exits 0; a plan with a ban and a mark prints the unreadable line once. One wiring test in `test_plan_check.py`. Add `code/plan_named_path_check.py` to `codeFlowFiles`.

#### 3. Change note

**Files**: `docs/changes/notes/2026-11-29-plan-check-fails-a-path-marked-new-that-the-base.md` (new), `docs/changes/`
**Changes**: one note, plus the generated pages.

### Success Criteria

#### Automated Verification:

- [ ] **Test-verified**: the marked-new check and the lint list — `python3 tests/parallel_tests.py test_plan_named_path_check.py test_plan_check.py test_lint_script.py`
- [ ] **Lint-verified**: lint and complexity — `bash tests/lint.sh claude/.claude/scripts/code/plan_named_path_check.py claude/.claude/scripts/code/plan_check.py tests/scripts/test_plan_named_path_check.py tests/scripts/test_plan_check.py`
- [ ] **Agent-run**: the check over every real plan, each run from the plan's own repo; pass only with zero false failure rows; report parsed N of M and each failure row with its ruling.

#### Manual Verification:

- [ ] N/A: the tests run the command against real repos.

---

## Phase 3: An importer outside the file list

Estimate: source 420 lines (75 moved), tests 520.

### Overview

A symbol an open, non-closing phase deletes, renames or re-signs is looked up in the base tree's import statements.

### Changes Required:

#### 1. Declared names

**Files**: `claude/.claude/scripts/lib/declared_names.py` (new), `claude/.claude/scripts/code/stale_prose.py`, `tests/scripts/test_stale_prose.py`, `tests/scripts/test_declared_names.py` (new)
**Changes**: move `KEYWORDS`, the modifier constants, `JAVA_TYPE`, `JS_DECLARATIONS`, `DECLARATIONS_OF_SUFFIX`, `DECLARATION_PATTERNS` and `declared_names` unchanged; `stale_prose` imports them. Move the direct `declared_names` test into the new test file (env var `DECLARED_NAMES_SCRIPT`).

#### 2. Import statements

**File**: `claude/.claude/scripts/lib/import_statements.py` (new)
**Changes**:

```python
class ImportReadError(Exception): ...

TAIL, RELATIVE, CRATE = "tail", "relative", "crate"

class ImportStatement(NamedTuple):
    line: int            # 1-based
    names: frozenset     # names as the source module calls them
    anchor: str          # TAIL, RELATIVE or CRATE
    ups: int             # folders up from the importer's module folder; RELATIVE only
    segments: tuple      # module path after the anchor

def language(suffix): ...                  # "python", "js", "rust" or None
def import_statements(text, suffix): ...
def module_path(path): ...                 # suffix cut; a last part index (JS), __init__ (Python) or mod (Rust) cut
def modules_of(paths, language_name): ...  # {module_path: [files]} of that language
def imported_files(statement, importer_path, modules): ...   # every file the statement can mean, sorted
```

Reading:
- Python (`.py`): `ast.parse` with warnings silenced; `ImportFrom` aliases except `*`. `level` 0 is TAIL; level n is RELATIVE with `ups` n-1. A `module` of None gives no segments. `SyntaxError` or `ValueError` raises `ImportReadError`.
- JS family (`.ts .tsx .js .jsx .mjs .cjs`): a scan anchored at line start. Forms: `import <clause> from '<spec>'`, `export {...} from '<spec>'`, `export type {...} from '<spec>'`, `const|let|var {...} = require('<spec>')`. A clause holds no quote, `;` or `(`, so a statement ends at its own spec, and a side-effect `import '<spec>'` matches nothing and never runs into the next statement. `type` is cut; `a as b` and `a: b` give `a`; the default name counts; `*` gives none. A spec that starts with `./` or `../`, or is `.` or `..`, is RELATIVE, with each leading `..` one `ups`. Any other spec is TAIL; a first segment of `@` plus more characters is a scoped package and gives no statement; a first segment that is `@`, or starts with `~` or `#`, is cut. A one-segment TAIL stays only when the cut segment was exactly `@`, `~` or `#`: a bare package name gives no statement. A known JS suffix and a last `index` are cut.
- Rust (`.rs`): line-start `[pub[(...)]] use ...;`, multi-line, braces expanded. `crate::` is CRATE; `self::` is RELATIVE with `ups` 0, each `super::` adds one; any other is TAIL. Leaf identifiers are names, the rest segments. `as` aliases, `*` and a leaf `self` are no names.

`imported_files`:
- RELATIVE: the importer's module folder (its folder for Python and JS; for Rust its `module_path`, with a last `lib` or `main` also cut), `ups` folders up, plus the segments, `.` and `..` parts resolved. Exact `module_path` only (a Python `__init__`, JS `index` or Rust `mod` file is that path, as `module_path` cuts it). For Rust, the files of a module also include a crate-root file (`lib` or `main`) in that folder (`_module_files`; decision 22). Above the root gives none.
- CRATE: the importer's path through its last `src` part, plus the segments. Exact only. No `src` part gives none. For Rust, the files of a module also include a crate-root file (`lib` or `main`) in that folder (`_module_files`; decision 22).
- TAIL: each `module_path` that equals the segments joined by `/` or ends with `/` plus them. For Rust, `src` parts are cut from the `module_path` and each `-` is read as `_` before the compare, and a last `lib` or `main` is cut (`_comparable_key`, so a crate-root file matches its folder; decision 22). No segments gives none.
- Strings: JS and Rust text is read with comments and multi-line string bodies (JS template literals, Rust strings and raw strings) blanked, newlines kept (decision 26). Blanking is a character scan, not a parse: a stray backtick, quote or `//` (regex, JSX text, comment in `${...}`), a nested or continued string, a nested block comment or a Rust C string can hide later imports or expose string text as imports. A sound plan can fail; recorded limit (decision 32).

#### 3. Importer check

**Files**: `claude/.claude/scripts/code/plan_importer_check.py` (new), `claude/.claude/scripts/code/plan_check.py`
**Changes**: `importer_rows(plan_lines, plan, plan_path, base) -> CheckRows`, added to `TREE_CHECKS`.

- Symbols come from each non-fenced line of a `FileEntry` block, line by line, case-insensitive. A symbol span is a backticked identifier (`[A-Za-z_]\w*`) with an optional `(...)`.
  - List form. Verbs, each form written out: `delete`, `deletes`, `deleted`, `deleting`; `remove`, `removes`, `removed`, `removing`; `drop`, `drops`, `dropped`, `dropping`; `rename`, `renames`, `renamed`, `renaming`; `re-sign`, `re-signs`, `re-signed`, `re-signing`, each also with no hyphen; `change`, `changes`, `changed`, `changing`, then optional `the`, then `signature of`. Then zero or more of: `the both all its their two three old unused now-unused dead exported export(s) helper(s) function(s) type(s) class(es) const(s) constant(s) hook(s) component(s)`. Then one symbol span, and more joined by `,`, `and`, `, and`, `+` or `/`, with an optional `the`. A list followed by `where`, `if`, `import`, `imports` or `from` is left out whole.
  - Left out in both forms: a symbol in a negated clause (`NEGATOR` words; the clause runs back to the last `CLAUSE_END` mark, and an `ABBREVIATION` such as `e.g.` is no end; decision 23).
  - Left out in the list form only (`LEFT_OUT_AFTER`): a symbol followed by a possessive; a symbol followed by a use noun (call site, caller, consumer, usage, import, re-export, reference, mock, test); a symbol followed by a parameter, argument, prop, field or row noun. A use noun before a list symbol needs no rule: the list form starts at the verb and its fillers, so such a span never matches.
  - Left out in the re-sign form only: a symbol followed by a use noun, with or without a possessive between (`USE_OF_SYMBOL_AFTER`); a use noun before it, joined by `of`, `for` or `to` (`USE_NOUN_BEFORE`); a verb followed by no, nothing, none or neither. A possessive alone and a parameter noun do not leave a re-sign symbol out.
  - Re-sign form: a span with parentheses, at most 40 characters with no backtick and no `.`, then `becomes`, `gains`, `loses` or `now takes`.
- Defining files: `entry_tree_paths(entry, base.paths())` with a known `language`, whose blob (`read_blobs(base.repo_dir, oids)`, oids from `base.files()`) has a line where `declared_names` holds the symbol. None means the symbol is left out.
- Candidates: the paths of `files_naming(base.repo_dir, base.commit(), symbol)` that are regular files of the same language and not defining files.
- A candidate is an importer when a statement's `names` hold the symbol and `imported_files` over `modules_of(base.paths(), language)` gives exactly one file, and that file is a defining file. Two or more files are ambiguous and not flagged. A Rust candidate that declares the symbol itself is not an importer: `super::` in an inline module means its own file.
- Fails unless the importer is in `listed_tree_paths` of this section and each section earlier in Phase Status order, open or done. One row per (phase, symbol, importer), at the plan line of the symbol.
- Text decodes as UTF-8 with `errors="replace"`. `ImportReadError` gives a not-read line naming the file. `GitTreeError` gives `base_not_read`. No symbol means no base access. `read_blobs`, `files_naming` and `modules_of` results are kept per check call.

Accepted misses: a wildcard import, `module.attr`, a Rust path call with no `use`, dynamic `import()`, an import through a re-export (the re-exporting file itself is an importer), a one-segment JS import with no lone alias sign, a scoped package name or an alias of `@` plus a word, any ambiguous tail, a Rust crate whose folder is not its crate name.

Accepted false hit: a one-segment Python or Rust import of an outside package whose name is also one lone local file that declares the same symbol (467 one-segment imports under `~/dev` and this repo, 0 such).

#### 4. Tests and gates

**Files**: `tests/scripts/test_import_statements.py` (new), `tests/scripts/test_plan_importer_check.py` (new), `tests/scripts/test_plan_check.py`, `tests/lint.sh`
**Changes**: env vars `IMPORT_STATEMENTS_SCRIPT`, `PLAN_IMPORTER_CHECK_SCRIPT`. Through `plan_check.py`:
- Deleted helpers and types still imported by an unlisted file exit 1, and exit 0 once the importer joins the list: once with a relative import, once with an unambiguous alias import (`@/lib/<file>`).
- A hook written as `useThing(id)` then `gains` with an unlisted caller exits 1, and listed exits 0: once relative, once by alias.
- Importer listed by an earlier phase exits 0; listed only by a later phase exits 1. An earlier done phase counts.
- Each verb form above finds its symbol (unit test on the reader).
- TS import, multi-line import, `import type`, export-from, require, default import and `index` folder; Python package import, one-segment import, level-1 and level-2 imports, and `from . import x` of an `__init__` symbol; Rust `crate::`, `super::`, crate-name path, braces and `mod.rs`. Each exits 1.
- Exit 0, module match: the same stem and symbol in two folders, with the import of the other one, relative and by package path (`chat.views` against `bookmarks/views.py`); an ambiguous tail; a one-segment Python import with two files of that name; `foo.ts` and `foo/index.ts` both present; a bare npm package with the stem of a local file; a scoped package (`@mui/material/Button`) against a local `material/Button.tsx`; `use std::fs::File` against `src/fs.rs`; a relative spec above the root; `use super::x` in an inline module of a file that declares `x`.
- One exit-0 regression per false-hit class: a noun phrase before the symbol; `drop the import` of the symbol; a list followed by `from`, `if`, `import` and `where`; a local copy of the same name; a same-named import from another module; a symbol not defined in the entry's files; a rename's new name; a wrapped **Files** line; a folder and a glob entry; an importer under `docs/`; a done phase; a fenced line.
- Accepted misses exit 0: wildcard import, `module.attr`, Rust path call, dynamic `import()`.
- `test_import_statements.py`: a side-effect import before a named one gives one statement with the second line's number; a file with no semicolons; a syntax error raises.
- Not-read: an importer that does not parse, a missing blob, an unreadable base; each one line, exit 0.
- A phase with no symbol runs no git. One wiring test in `test_plan_check.py`.

Add `lib/declared_names.py`, `lib/import_statements.py` and `code/plan_importer_check.py` to `codeFlowFiles`.

#### 5. Change note

**Files**: `docs/changes/notes/2026-11-29-plan-check-fails-an-importer-outside-a-phase-s.md` (new), `docs/changes/`
**Changes**: one note, plus the generated pages.

#### 6. Shared edits from the review

**Files**: `claude/.claude/scripts/code/plan_base.py`, `claude/.claude/scripts/code/plan_ban_check.py`, `claude/.claude/scripts/code/plan_named_path_check.py`, `claude/.claude/scripts/lib/code_text.py`, `claude/.claude/scripts/lib/git_tree_files.py`, `tests/scripts/test_code_text.py`
**Changes**: `open_phases` in `plan_base.py` (used by the ban and named-path checks), `blank_slash_comments` in `code_text.py`, `REGULAR_MODES` in `git_tree_files.py`.

### Success Criteria

#### Automated Verification:

- [ ] **Test-verified**: the importer check — `python3 tests/parallel_tests.py test_plan_importer_check.py test_import_statements.py test_declared_names.py test_plan_check.py`
- [ ] **Test-verified**: the moved tables — `python3 tests/parallel_tests.py test_stale_prose.py`
- [ ] **Test-verified**: every caller of check and the 3.10 rule — `python3 tests/parallel_tests.py test_spec_ac_check.py test_plan_finalization_checks.py test_verify_prep_shared_rules.py test_toml_file.py test_lint_script.py`
- [ ] **Lint-verified**: lint and complexity — `bash tests/lint.sh claude/.claude/scripts/lib/declared_names.py claude/.claude/scripts/lib/import_statements.py claude/.claude/scripts/code/stale_prose.py claude/.claude/scripts/code/plan_importer_check.py claude/.claude/scripts/code/plan_check.py tests/scripts/test_declared_names.py tests/scripts/test_import_statements.py tests/scripts/test_plan_importer_check.py tests/scripts/test_stale_prose.py tests/scripts/test_plan_check.py`
- [ ] **Agent-run**: the check over every real plan, each run from the plan's own repo; pass only with zero false failure rows; report parsed N of M, symbols found, defined and hit, and each failure row with its ruling.

#### Manual Verification:

- [ ] N/A: the tests run the command against real repos.

---

## Phase 4: Close pass

### Overview

`/close-branch` runs as `~/.claude/skills/_shared/closing-phases.md` states.

### Changes Required:

#### 1. Whole branch

**Files**: `docs/plans/plan-check-tree-1129/spec.md`
**Changes**: the skill's one fix pass, and one line of evidence under each open item.

### Success Criteria

#### Automated Verification:

- [x] **CI-verified**: the GitHub script-tests run on the pushed hash is green. No full suite runs on this machine.
  - run 46342609224 on `f5ec928cb`: success. Later commits of this close pass change only this plan folder.
- [x] **Agent-run**: every reviewer finding is fixed, shown wrong, or (an ask that changes a ticket AC) put to the user.
  - branch review on `87006111c`: PASS, no finding; the fix-diff gate's two low findings are the scope comment (fixed) and the redundant assertion, kept on the user's ruling (decision 37).
- [x] **Agent-run**: the fix-diff gate passed.
  - PASS WITH WARNINGS, 0 critical, high or medium findings, 385 targeted tests, 0 failed; scope in decision 36.
- [x] **Agent-run**: every acceptance criterion is mapped to a test or explicitly retired.
  - plan-verifier at `87006111c`: AC1, AC4 to AC7 and AC12 in `test_plan_ban_check.py`; AC2 and AC8 in `test_plan_named_path_check.py`; AC3, AC10 and AC11 in `test_plan_importer_check.py`; AC9 in the last two; AC13 in `test_plan_base.py`; AC14 in the exact-row assertions of all three; AC15 in `test_plan_file_entries.py`, narrowed by decision 34; AC16 and AC17 are manual only.
- [x] **Agent-run**: concentration counts are stated.
  - largest module `claude/.claude/scripts/lib` 1026 added lines (trigger 100), branch 1734 (trigger 300), concentrated; docs 28%, tests 43%, code 29% of 5889 added lines, counted before the close pass fixes.
- [x] **Agent-run**: the recap and smoke-test checklist are delivered.
  - `recap.md` in this folder; the checklist runs are the user's.

#### Manual Verification:

- [ ] N/A: the close pass adds no behavior.

## Edge Cases

Cases not already stated in a phase:

- The same file hit by two bans: one row per item.
- A plan with grammar failures: the tree checks are skipped, and the present rows print.
- A plan whose folder was moved: the base is the parent of the move.
- A case-insensitive disk that cannot hold two tree paths: the copy fails or overwrites; a failure is a not-read line.
- An empty repo tree: no hit, no row.
- An uncommitted plan in a running build is compared with HEAD. Done phases' marks and symbols are not read. An open phase's marked-new path that HEAD holds fails only when no earlier phase's File entries name it.
- No-op: nothing to check returns `CheckRows([], [])`, with no git call.

## Testing Strategy

Verdicts are asserted at `plan_check.py check` by subprocess on real temp repos, with no mocks. Case tables live in each module's own test file; `test_plan_check.py` holds one wiring test per check. Parser modules have direct unit tests. Each new test fails without its change.

## Plan Deviations

- Ticket #2: ruling by agent-evals-c3-owner, 2026-11-29 (criteria owner `session`): build only the marked-new half; the absent-path half and its row 10 test are cut. See decision 5.
- Ticket #3: ruling by agent-evals-c3-owner, 2026-11-29: an importer listed by that phase or an earlier one does not fail; a later phase does not excuse it. See decision 7.
- Phase 0: ruled by this session (criteria owner `session`), 2026-11-29: `tests/scripts/toolkit_paths.py` joins the file list, because the copied coder gate imports `expected_red`.
- Phase 0: ruled by this session (criteria owner `session`), 2026-11-29: a scope is every other backticked word with no blank, a File line that names only a scope wraps, a glob folder names its files, and the change note keeps the name `build_changes.py new` gave it. Two notes that name moved code (2026-11-02, 2026-11-25) follow the move. See decision 17.
- Phase 1: ruled by this session (criteria owner `session`), 2026-11-29: the review moved shared facts to their owners; those modules and their four test files join the file list. See decision 18.
- Phase 2: ruled by this session (criteria owner `session`), 2026-11-29: `plan_base.py` and `plan_ban_check.py` join the file list for the shared row helper. See decision 21.
- Phase 3: ruled by the lane session (criteria owner `session`), 2026-11-29: the review loop's fix passes edited shared modules, which join the file list: `code/plan_base.py` (`open_phases`), `code/plan_ban_check.py` and `code/plan_named_path_check.py` (use it), `lib/code_text.py` (`blank_slash_comments`), `lib/git_tree_files.py` (`REGULAR_MODES`), `tests/scripts/test_code_text.py`. See decision 22.
- Phase 0: ruled by the lane session (criteria owner `session`), 2026-11-29: `git_tree_files._git` is renamed `run_tree_git` (decisions 25 and 31), and `plan_base.py` reads git through it. See decision 25.
- AC15: recorded narrowing by agent-evals-c3-owner, 2026-11-29 (criteria owner `session`, a session ruling, not the user's): AC15 covers wrapped File lines, as Phase 0 builds it, and not a wrapped list bullet. Its row is overridden, not passed in full. See decision 34.
- Phase 0: ruled by agent-evals-c3-owner, 2026-11-29 (criteria owner `session`): a word with no letter or digit is never a scope. See decisions 33 and 34.

## References

- `docs/plans/plan-check-tree-1129/00-ticket.md`, `docs/plans/plan-check-tree-1129/02-research.md`, `docs/plans/plan-check-tree-1129/03-decisions.md`
